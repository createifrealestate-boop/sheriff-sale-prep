# County ARV backtest (2026-12-21 county data)

501 flip resales since 2025-01-01; size exponent fit b = 0.74; parcel coordinates for 99% of them.

| run | coverage | n | median miss | within 10% | within 20% | median bias |
|---|---|---|---|---|---|---|
| v1 | 97% | 487 | 12.0% | 43% | 70% | -2.8% |
| v1 no flips | 97% | 487 | 11.3% | 46% | 73% | -2.8% |
| v2 | 97% | 485 | 12.5% | 42% | 71% | -4.5% |
| v2 no flips | 97% | 484 | 12.2% | 43% | 72% | -6.0% |

## v1

| group | n | median miss | within 20% | median bias |
|---|---|---|---|---|
| path: fallback | 304 | 11.9% | 68% | -1.6% |
| path: flips | 183 | 12.2% | 73% | -6.1% |
| conf: high | 293 | 11.2% | 76% | -3.1% |
| conf: low | 194 | 15.0% | 61% | -0.8% |
| size: 1,200-1,599 | 169 | 11.4% | 70% | -0.6% |
| size: 1,600-1,999 | 98 | 11.4% | 69% | -2.8% |
| size: 2,000+ | 69 | 14.9% | 62% | +11.3% |
| size: <1,200 | 151 | 12.3% | 73% | -8.6% |
| price: $100-199k | 151 | 15.4% | 61% | -0.7% |
| price: $200-299k | 188 | 11.7% | 76% | -4.2% |
| price: $300k+ | 134 | 10.6% | 75% | -6.5% |
| price: <$100k | 14 | 40.2% | 43% | +40.2% |
| radius: n/a | 487 | 12.0% | 70% | -2.8% |
| part_size_adjusted_or_ppsf alone | 484 | 15.9% | 60% | +0.8% |
| part_price_to_assessed alone | 484 | 14.9% | 63% | -5.6% |

## v1 no flips

| group | n | median miss | within 20% | median bias |
|---|---|---|---|---|
| path: fallback | 487 | 11.3% | 73% | -2.8% |
| conf: high | 309 | 9.7% | 79% | -3.1% |
| conf: low | 178 | 14.8% | 61% | -0.6% |
| size: 1,200-1,599 | 169 | 9.9% | 75% | -1.7% |
| size: 1,600-1,999 | 98 | 11.2% | 74% | -3.2% |
| size: 2,000+ | 69 | 14.9% | 62% | +11.3% |
| size: <1,200 | 151 | 11.5% | 74% | -8.5% |
| price: $100-199k | 151 | 13.9% | 64% | -0.2% |
| price: $200-299k | 188 | 10.5% | 79% | -3.7% |
| price: $300k+ | 134 | 9.8% | 78% | -5.3% |
| price: <$100k | 14 | 40.2% | 43% | +40.2% |
| radius: n/a | 487 | 11.3% | 73% | -2.8% |
| part_size_adjusted_or_ppsf alone | 484 | 14.4% | 64% | +1.3% |
| part_price_to_assessed alone | 484 | 13.9% | 66% | -7.0% |

## v2

| group | n | median miss | within 20% | median bias |
|---|---|---|---|---|
| path: fallback | 107 | 12.6% | 70% | -2.3% |
| path: flips | 378 | 12.5% | 71% | -4.9% |
| conf: high | 176 | 9.2% | 77% | -5.2% |
| conf: low | 107 | 12.6% | 70% | -2.3% |
| conf: medium | 202 | 14.6% | 67% | -4.9% |
| size: 1,200-1,599 | 168 | 13.0% | 70% | -2.7% |
| size: 1,600-1,999 | 100 | 12.9% | 74% | -7.1% |
| size: 2,000+ | 68 | 15.1% | 62% | +0.4% |
| size: <1,200 | 149 | 11.9% | 75% | -6.9% |
| price: $100-199k | 151 | 13.4% | 66% | +1.9% |
| price: $200-299k | 185 | 11.0% | 77% | -5.1% |
| price: $300k+ | 136 | 13.0% | 71% | -9.5% |
| price: <$100k | 13 | 32.9% | 38% | +32.9% |
| radius: 0.5 mi | 99 | 11.8% | 76% | -5.8% |
| radius: 1 mi | 250 | 13.2% | 68% | -4.2% |
| radius: 1.5 mi | 76 | 12.5% | 75% | -5.9% |
| radius: 2 mi | 54 | 14.5% | 68% | -5.1% |
| radius: n/a | 6 | 7.8% | 83% | +7.8% |
| part_size_adjusted_or_ppsf alone | 485 | 16.2% | 57% | -2.0% |
| part_price_to_assessed alone | 485 | 13.7% | 62% | -5.8% |

## v2 no flips

| group | n | median miss | within 20% | median bias |
|---|---|---|---|---|
| path: fallback | 484 | 12.2% | 72% | -6.0% |
| conf: low | 484 | 12.2% | 72% | -6.0% |
| size: 1,200-1,599 | 168 | 11.3% | 74% | -5.0% |
| size: 1,600-1,999 | 100 | 14.9% | 65% | -8.8% |
| size: 2,000+ | 67 | 12.0% | 67% | +2.7% |
| size: <1,200 | 149 | 12.3% | 75% | -9.2% |
| price: $100-199k | 151 | 13.7% | 68% | -2.9% |
| price: $200-299k | 185 | 11.4% | 73% | -7.8% |
| price: $300k+ | 135 | 10.7% | 77% | -6.9% |
| price: <$100k | 13 | 24.3% | 46% | +24.3% |
| radius: 0.5 mi | 411 | 12.1% | 73% | -6.6% |
| radius: 1 mi | 67 | 13.2% | 64% | -4.8% |
| radius: n/a | 6 | 7.8% | 83% | +7.8% |
| part_size_adjusted_or_ppsf alone | 484 | 14.9% | 63% | -4.5% |
| part_price_to_assessed alone | 484 | 14.3% | 63% | -7.8% |

## v2 tuning sweep (in-sample)

| setting | n | median miss | within 20% | median bias |
|---|---|---|---|---|
| size_exp 0.4 | 485 | 12.2% | 71% | -5.1% |
| size_exp 0.5 | 485 | 12.5% | 72% | -5.2% |
| size_exp 0.6 | 485 | 12.4% | 72% | -5.0% |
| size_exp 0.7 | 485 | 12.6% | 72% | -4.5% |
| size_exp 0.8 | 485 | 12.6% | 71% | -4.3% |
| size_exp 1.0 | 485 | 12.8% | 70% | -3.6% |
| weight_size 0.0 | 485 | 13.7% | 62% | -5.8% |
| weight_size 0.3 | 485 | 12.3% | 68% | -5.0% |
| weight_size 0.5 | 485 | 12.5% | 71% | -4.5% |
| weight_size 0.7 | 485 | 13.2% | 66% | -3.2% |
| weight_size 1.0 | 485 | 16.2% | 57% | -2.0% |
| fallback_pct 0.4 (no flips) | 484 | 23.2% | 41% | -21.8% |
| fallback_pct 0.5 (no flips) | 484 | 18.3% | 55% | -15.8% |
| fallback_pct 0.6 (no flips) | 484 | 14.7% | 66% | -10.5% |
| fallback_pct 0.7 (no flips) | 484 | 12.2% | 72% | -6.0% |

## Current On Market listings (1653)

ARV / list price (median, listings $40k+):

| size | v1 | v2 |
|---|---|---|
| 1,200-1,599 | 1.28 (n 508) | 1.32 (n 512) |
| 1,600-1,999 | 1.4 (n 221) | 1.41 (n 226) |
| 2,000+ | 1.48 (n 109) | 1.51 (n 109) |
| <1,200 | 1.16 (n 557) | 1.19 (n 563) |

Paths v1: {'none': 155, 'fallback': 1187, 'flips': 311}; v2: {'none': 141, 'flips': 1260, 'fallback': 252}
Confidence v1: {'high': 596, 'medium': 0, 'low': 902, None: 155}; v2: {'high': 386, 'medium': 874, 'low': 252, None: 141}
v2 'check' flags (ARV over arv.check_multiple x list, $40k+ listings): 95

Spot checks:

- 938 Greenfield Ave: list $179,900; v1 $385,500 (high); v2 $390,600 (high). $430,388 by size-adjusted price, $350,741 by price/assessed (4 flip resales within 1 mi, 24 months, median 0.6 mi away); high confidence
- 2040 Laketon Rd: list $20,000; v1 $164,200 (high); v2 $165,200 (medium). $189,458 by size-adjusted price, $141,031 by price/assessed (3 flip resales within 0.5 mi, 18 months, median 0.3 mi away); medium confidence: the two methods differ by 29%
