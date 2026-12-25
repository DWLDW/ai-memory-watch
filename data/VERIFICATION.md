# Verification log

Date: 2026-12-25. Method: 18 numeric rows were drawn at random with `random.seed(20261225)` and `random.sample(sorted(ids), 18)` over the 146 numeric rows (`prices_*.csv`, `supply_share.csv`, `company_results.csv`, `china.csv`, `demand.csv`). Each source page was opened again and the sentence holding the number was quoted. PDF sources were downloaded again and the text layer was searched. Result: **18 of 18 match**; no row was changed because of the check, except that the note on DM22 was made more exact (see below).

| # | Row | CSV value | What the re-opened page says | Result |
|---|-----|-----------|------------------------------|--------|
| 1 | PS01 | 40.70 USD, 2026-12-09 | "has dropped by 1.36% from US$40.70 last week (Dec. 9) to US$40.14 this week (Dec.15)" | match |
| 2 | PS02 | 40.14 USD, 2026-12-15 | same sentence | match |
| 3 | PS05 | 9.375 USD, week to 12-14 | "dropped by 6.89% this week (Dec. 14), with average quotations arriving at US$9.375" | match |
| 4 | PS08 | -16 %, early Dec to 12-22 | headline "...DDR5 2Gx8 Prices Slide 16% Since Early December"; body "plunged 16%" | match |
| 5 | CN23 | 3.745 CNY bn (37.45亿元), 3Q26 | "实现归母净利润37.45亿元，同比增长436.60%" | match |
| 6 | CN24 | 6.715 CNY bn (67.15亿元), 2Q26 | "三季度归母净利润仅为二季度67.15亿元净利润的不到六成，跌幅达44.23%" | match |
| 7 | DM18 | -15.8 % QoQ, 3Q26 | "Notebook shipments fell 15.8% QoQ in 3Q26" | match |
| 8 | CO13 | 50 % (lower bound) | "more than 50% of total production capacity for 2027 and 2028" | match |
| 9 | DM30 | 27.5 (25-30) % YoY | "bit supply ... grow by somewhere between 25-30% YoY in 2027" (27.5 is my midpoint) | match |
| 10 | CN21 | 50 % (minimum) | "expected to rise to at least 50% at its new third fab" | match |
| 11 | PC11 | 57.5 (55-60) % QoQ | "NAND Flash contract prices are now expected to rise from 33-38% to 55-60%" | match |
| 12 | DM17 | 900 USD (over) | "surged from a fixed contract price of $450 in the fourth quarter to over $900" | match |
| 13 | CN01 | 150.31 CNY bn | cninfo PDF text layer: 营业收入 150,310,076,758.00 / 15,437,924,611.51 / 873.64 (also net profit 77,605,227,520.00) | match |
| 14 | SH06 | 11.98 USD bn, 4Q25 | "Micron ... revenue of USD 11.98 billion, up 12.4% QoQ"; share 22.4% | match |
| 15 | DM14 | 3x (approx.), 2Q26 | LPDDR4/5 prices "on track to treble relative to Q4 2025 levels" | match |
| 16 | DM02 | -12.6 % YoY, 2027 | "...fall 14.0% in 2026 to 1.09 billion units and another 12.6% in 2027 to 953 million" | match |
| 17 | DM03 | -13.9 % YoY, 2026 | "2026 PC shipments to contract 13.9% to 255 million units" | match |
| 18 | DM22 | 8 TB/s (Blackwell HBM3e) | Only in the alt text of the HBM-bandwidth figure: "from Blackwell HBM3e at 8 TB/s to Rubin HBM4 at up to 22 TB/s"; the body text gives no Blackwell figure | match, with a nuance (note edited) |

## Limits of this check

- The fetch tool returns a model-written extract of each page, not raw HTML. I asked for verbatim quotes each time, and the PDF check (row 13) used the raw text layer, but a page that changes after 2026-12-25 may differ.
- Eighteen of 146 numeric rows is a sample (12%), not a full audit. The 23 claim rows in `events.csv` were read when written but not re-sampled here.
- Row PS07 comes from a live price board; it will differ when opened later (its note says so).
- Rows with a range show the midpoint as `value`; the midpoint is my arithmetic, the bounds are the source's.
