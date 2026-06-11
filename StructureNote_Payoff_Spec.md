# Structure Note — Payoff Specification (Build Spec for Claude Code)
**Product type:** Worst-of basket autocallable note, step-down autocall, daily knock-in (KI), memory coupon.
**Settlement convention:** STANDARD KI — a knock-in breach *arms* the downside but does **not** terminate the note. The note keeps running to the next autocall or to maturity, and any loss is settled on the **final (maturity) price**.
This spec is the single source of truth for the payoff engine. Build the calculation exactly as written here.

---

## 1. Fixed product parameters (constants)

| Constant | Value |
|---|---|
| `NOTIONAL` | 100,000,000 (USD) |
| `TERM_MONTHS` | 6 |
| `UNDERLYINGS` | PEP (A), JNJ (B), GOOGL (C), AMZN (D) |
| `INITIAL_PRICE` | 100 per stock (normalised; all start at 100%) |
| `STRIKE` | 100% of initial |
| `KI_BARRIER` | 60% of initial |
| `KO_LEVELS` (autocall, by month) | M1 100%, M2 95%, M3 90%, M4 85%, M5 80%, M6 65% |
| `COUPON_ANNUAL` | 5.5% |
| `COUPON_MONTHLY` | 5.5% ÷ 12 = **0.4583333%** |
| KI observation | **Daily** |
| KO (autocall) observation | **Monthly** |
| Coupon | Memory = accrued monthly, paid in full at redemption |

> Use `0.055/12` in code. Do **not** hard-code `0.0046` — that rounding drifts on a 100M notional.

Coupon in dollars per month = `0.055/12 × 100,000,000 = 458,333.33`.

| Months alive | Total coupon paid (USD) |
|---|---|
| 1 | 458,333.33 |
| 2 | 916,666.67 |
| 3 | 1,375,000.00 |
| 4 | 1,833,333.33 |
| 5 | 2,291,666.67 |
| 6 | 2,750,000.00 |

---

## 2. Definitions

- `level_i(t)` = price of stock *i* at time *t*, expressed as a **fraction of its initial** (e.g. $55 → 0.55).
- `worst_m` = `min over i of level_i(observation_date_m)` — the worst-performing stock at monthly observation *m*.
- `KI_breached` = true if **any** stock trades **below 60%** of its initial on **any day** of the note's life.

---

## 3. The payoff algorithm (locked)

```
# ---- Daily KI monitoring across entire life ----
KI_breached = false
for each day d in life:
    for each stock i:
        if level_i(d) < 0.60:        # KI_BARRIER
            KI_breached = true       # latch ON; never resets

# ---- Monthly autocall (KO) checks, m = 1..6 ----
for m in 1..6:
    worst_m = min_i( level_i(obs_date[m]) )
    if worst_m >= KO_LEVELS[m]:
        coupon = m * COUPON_MONTHLY * NOTIONAL
        RETURN {
            outcome:  "AUTOCALL",
            month:    m,
            coupon:   coupon,
            cash:     NOTIONAL + coupon          # full principal + accrued coupons
        }

# ---- Reached here => never autocalled; note ran the full 6 months ----
total_coupon = 6 * COUPON_MONTHLY * NOTIONAL
worst_final  = min_i( level_i(obs_date[6]) )
if KI_breached == false:
    # Capital protected (barrier never touched)
    RETURN {
        outcome: "MATURITY_PAR",
        coupon:  total_coupon,
        cash:    NOTIONAL + total_coupon
    }
else:
    # KI breached AND not autocalled => worst_final < 65% < strike => LOSS
    # Physical delivery of the WORST stock, shares struck at INITIAL price.
    worst_stock        = argmin_i( level_i(obs_date[6]) )
    shares             = NOTIONAL / INITIAL_PRICE[worst_stock]   # = 100M / 100 = 1,000,000
    final_price_worst  = price_i(obs_date[6]) of worst_stock     # in dollars
    delivery_value     = shares * final_price_worst
    RETURN {
        outcome:        "MATURITY_LOSS_PHYSICAL",
        coupon:         total_coupon,
        shares:         shares,
        worst_stock:    worst_stock,
        delivery_value: delivery_value,
        total_value:    delivery_value + total_coupon          # coupons still paid
    }
```

### Why each branch is correct
- **Autocall**: worst stock ≥ that month's step-down level → redeem early at par + memory coupons.
- **Maturity, no KI**: barrier never touched → principal fully protected, par + 6 coupons. (Covers the 60–65% "gap" — if the worst finishes e.g. 62% but never breached 60%, the investor still gets par.)
- **Maturity, KI breached**: because any worst ≥ 65% would already have autocalled at M6, reaching this branch guarantees `worst_final < 65% < 100%`, so it is always a loss. Delivery shares are struck at the **initial** price (1,000,000 shares), **not** the final price. Loss = `NOTIONAL − delivery_value`.

> **Critical fix vs. the original sheet:** shares = `NOTIONAL ÷ INITIAL` = 1,000,000 — **not** `NOTIONAL ÷ final price`. Dividing by the final price returns full principal and erases the loss, which is wrong.

---

## 4. Re-verified worked examples

All five reproduce correctly under this spec. Levels shown as % of initial; worst in **bold**.

**EX1 — autocall month 1.** M1 levels: A 105, B 103, **C 101**, D 115. worst = 101% ≥ 100% → AUTOCALL M1. Cash = 100M + 458,333.33.

**EX2 — autocall month 2.** M1 worst = 98% < 100% (no call). M2 levels: **A 96**, B 98, C 105, **D 96**. worst = 96% ≥ 95% → AUTOCALL M2. Cash = 100M + 916,666.67.

**EX3 — autocall month 3.** M1 worst 98% (no), M2 worst 93% (no). M3 all 93% ≥ 90% → AUTOCALL M3. Cash = 100M + 1,375,000.

**EX4 — survives to maturity, no KI, par.** Worst falls to 75% by M6 but is ≥ 65% → AUTOCALL M6 at par + 6 coupons = 100M + 2,750,000. (Even though it dropped to 75%, it never breached 60%, and 75% ≥ the M6 level of 65%.)

**EX5 — KI breached month 3, REBUILT under standard rules.** A crashes to 55% in month 3 → `KI_breached = true`. Under standard KI the note does **not** stop; it runs on. Two outcomes depending on months 4–6:
- *Recovery path* — if the worst stock is ≥ 65% at M6 (e.g. A recovers to 70%): → AUTOCALL M6 at **par + 2,750,000 coupons**. The investor gets full principal back despite the month-3 crash. *(This is the headline lesson: touching the barrier ≠ losing money.)*
- *No-recovery path* — if A is still 55% at M6: no autocall, KI latched → physical delivery. shares = 100M / 100 = **1,000,000**; delivery_value = 1,000,000 × $55 = **$55,000,000**; plus 6 coupons = 2,750,000. Total ≈ **$57.75M** vs 100M invested → loss of ~$42.25M on principal.

---

## 5. Data model the app must capture

For each of the 4 stocks the engine needs:
1. **Initial price** (defaults to 100, normalised).
2. **Six monthly observation levels** (M1–M6) → drives autocall and the maturity check.
3. **Lowest level reached during the life** (one value per stock) → drives the daily KI check.

The "lowest level reached" field is how you handle daily KI without a full tick history on a phone:
- **Simple mode (recommended for a phone app):** one numeric input per stock = lowest % it ever touched. KI_breached = true if any of those < 60%.
- **Path mode (optional):** accept/generate a daily series and take the running minimum.

> Note for the UI: KI is daily, autocall is monthly. A stock can breach 60% intraday between two monthly observations, so the monthly levels alone cannot detect KI — that's why the separate "lowest reached" input exists.

---

## 6. Suggested UI flow (mobile)

1. **Inputs screen:** 4 stocks × (M1–M6 levels) grid + a "lowest touched" field per stock. Pre-fill with 100.
2. **Run button** → execute the algorithm in section 3.
3. **Result card:** outcome type, month (if autocalled), cash returned, coupons paid, and — for the loss case — shares delivered, delivery value, and net P&L vs 100M.
4. **Timeline strip:** months 1–6 showing the step-down level, that month's worst stock, and whether each month was a KO miss / KI touch / autocall.
5. Let users load the five worked examples above as presets to sanity-check the engine.

---

## 7. One assumption to confirm before coding

Coupons are modelled as **paid for every month the note is alive, unconditionally** — including the loss scenario (6 coupons in EX5's no-recovery path). This matches every row in your sheet (coupon shown each month regardless of levels). If you instead want coupons forfeited once KI is breached, flip the loss branch to pay coupons only up to the breach month. Everything else stays the same.
