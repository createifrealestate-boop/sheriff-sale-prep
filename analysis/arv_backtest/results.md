# County ARV backtest (2026-11-30 county data)

503 flip resales since 2025-01-01; size exponent fit b = 0.74; parcel coordinates for 99% of them.

| run | coverage | n | median miss | within 10% | within 20% | median bias |
|---|---|---|---|---|---|---|
| v1 | 97% | 488 | 12.2% | 43% | 70% | -2.8% |
| v1 no flips | 97% | 488 | 11.3% | 46% | 72% | -2.8% |
| v2 | 97% | 486 | 13.1% | 39% | 71% | -5.4% |
| v2 no flips | 96% | 485 | 14.8% | 34% | 65% | -10.6% |

## v1

| group | n | median miss | within 20% | median bias |
|---|---|---|---|---|
| path: fallback | 306 | 11.9% | 67% | -1.8% |
| path: flips | 182 | 12.2% | 73% | -6.0% |
| conf: high | 293 | 11.3% | 75% | -3.1% |
| conf: low | 195 | 15.2% | 60% | -0.8% |
| size: 1,200-1,599 | 169 | 11.4% | 70% | -0.6% |
| size: 1,600-1,999 | 99 | 11.4% | 69% | -2.9% |
| size: 2,000+ | 69 | 14.9% | 62% | +11.3% |
| size: <1,200 | 151 | 12.3% | 72% | -8.7% |
| price: $100-199k | 150 | 15.4% | 61% | -0.7% |
| price: $200-299k | 189 | 11.7% | 75% | -4.2% |
| price: $300k+ | 135 | 10.6% | 74% | -6.5% |
| price: <$100k | 14 | 40.2% | 43% | +40.2% |
| radius: n/a | 488 | 12.2% | 70% | -2.8% |
| part_size_adjusted_or_ppsf alone | 485 | 16.0% | 60% | +0.7% |
| part_price_to_assessed alone | 485 | 14.9% | 62% | -5.8% |

## v1 no flips

| group | n | median miss | within 20% | median bias |
|---|---|---|---|---|
| path: fallback | 488 | 11.3% | 72% | -2.8% |
| conf: high | 310 | 9.7% | 79% | -3.1% |
| conf: low | 178 | 14.8% | 61% | -0.6% |
| size: 1,200-1,599 | 169 | 9.9% | 75% | -1.7% |
| size: 1,600-1,999 | 99 | 11.3% | 73% | -3.3% |
| size: 2,000+ | 69 | 14.9% | 62% | +11.3% |
| size: <1,200 | 151 | 11.5% | 74% | -8.5% |
| price: $100-199k | 150 | 13.8% | 63% | -0.2% |
| price: $200-299k | 189 | 10.5% | 78% | -3.7% |
| price: $300k+ | 135 | 9.8% | 77% | -5.5% |
| price: <$100k | 14 | 40.2% | 43% | +40.2% |
| radius: n/a | 488 | 11.3% | 72% | -2.8% |
| part_size_adjusted_or_ppsf alone | 485 | 14.7% | 63% | +1.3% |
| part_price_to_assessed alone | 485 | 14.0% | 66% | -7.0% |

## v2

| group | n | median miss | within 20% | median bias |
|---|---|---|---|---|
| path: fallback | 107 | 14.1% | 72% | -7.7% |
| path: flips | 379 | 12.7% | 71% | -5.0% |
| conf: high | 176 | 9.2% | 76% | -5.2% |
| conf: low | 107 | 14.1% | 72% | -7.7% |
| conf: medium | 203 | 14.6% | 66% | -4.9% |
| size: 1,200-1,599 | 168 | 13.0% | 71% | -3.2% |
| size: 1,600-1,999 | 101 | 13.2% | 73% | -7.9% |
| size: 2,000+ | 68 | 13.6% | 66% | -3.3% |
| size: <1,200 | 149 | 13.2% | 72% | -8.8% |
| price: $100-199k | 150 | 14.1% | 65% | +1.5% |
| price: $200-299k | 186 | 11.5% | 77% | -5.3% |
| price: $300k+ | 137 | 13.0% | 72% | -11.4% |
| price: <$100k | 13 | 23.9% | 46% | +23.9% |
| radius: 0.5 mi | 98 | 13.0% | 76% | -8.2% |
| radius: 1 mi | 252 | 13.9% | 69% | -4.9% |
| radius: 1.5 mi | 76 | 12.5% | 75% | -5.9% |
| radius: 2 mi | 54 | 14.5% | 68% | -5.1% |
| radius: n/a | 6 | 6.9% | 83% | +5.4% |
| part_size_adjusted_or_ppsf alone | 486 | 16.7% | 57% | -3.4% |
| part_price_to_assessed alone | 486 | 14.2% | 61% | -6.8% |

## v2 no flips

| group | n | median miss | within 20% | median bias |
|---|---|---|---|---|
| path: fallback | 485 | 14.8% | 65% | -10.6% |
| conf: low | 485 | 14.8% | 65% | -10.6% |
| size: 1,200-1,599 | 168 | 13.1% | 71% | -9.1% |
| size: 1,600-1,999 | 101 | 16.1% | 60% | -13.0% |
| size: 2,000+ | 67 | 12.7% | 70% | -3.4% |
| size: <1,200 | 149 | 16.2% | 60% | -14.4% |
| price: $100-199k | 150 | 16.1% | 60% | -9.8% |
| price: $200-299k | 186 | 13.8% | 65% | -12.2% |
| price: $300k+ | 136 | 13.0% | 72% | -11.0% |
| price: <$100k | 13 | 19.3% | 62% | +5.1% |
| radius: 0.5 mi | 412 | 14.5% | 65% | -11.2% |
| radius: 1 mi | 67 | 16.7% | 64% | -9.9% |
| radius: n/a | 6 | 6.9% | 83% | +5.4% |
| part_size_adjusted_or_ppsf alone | 485 | 17.0% | 58% | -10.2% |
| part_price_to_assessed alone | 485 | 17.2% | 58% | -13.0% |

## v2 tuning sweep (in-sample)

| setting | n | median miss | within 20% | median bias |
|---|---|---|---|---|
| size_exp 0.4 | 486 | 12.8% | 72% | -6.7% |
| size_exp 0.5 | 486 | 12.8% | 72% | -6.5% |
| size_exp 0.6 | 486 | 13.0% | 72% | -6.2% |
| size_exp 0.7 | 486 | 13.1% | 71% | -5.7% |
| size_exp 0.8 | 486 | 13.2% | 71% | -5.2% |
| size_exp 1.0 | 486 | 13.2% | 70% | -4.7% |
| weight_size 0.0 | 486 | 14.2% | 61% | -6.8% |
| weight_size 0.3 | 486 | 12.7% | 68% | -6.2% |
| weight_size 0.5 | 486 | 13.1% | 71% | -5.4% |
| weight_size 0.7 | 486 | 14.1% | 66% | -4.5% |
| weight_size 1.0 | 486 | 16.7% | 57% | -3.4% |
| fallback_pct 0.4 (no flips) | 485 | 23.3% | 41% | -21.8% |
| fallback_pct 0.5 (no flips) | 485 | 18.4% | 55% | -15.8% |
| fallback_pct 0.6 (no flips) | 485 | 14.8% | 65% | -10.6% |
| fallback_pct 0.7 (no flips) | 485 | 12.3% | 71% | -6.1% |

## Current On Market listings (1404)

ARV / list price (median, listings $40k+):

| size | v1 | v2 |
|---|---|---|
| 1,200-1,599 | 1.27 (n 430) | 1.31 (n 437) |
| 1,600-1,999 | 1.4 (n 192) | 1.36 (n 198) |
| 2,000+ | 1.46 (n 92) | 1.46 (n 92) |
| <1,200 | 1.15 (n 468) | 1.18 (n 470) |

Paths v1: {'none': 138, 'fallback': 992, 'flips': 274}; v2: {'none': 123, 'flips': 1067, 'fallback': 214}
Confidence v1: {'high': 494, 'medium': 0, 'low': 772, None: 138}; v2: {'high': 318, 'medium': 749, 'low': 214, None: 123}
v2 'check' flags (ARV > 1.8x list): 311

Spot checks:

- 938 Greenfield Ave: list $179,900; v1 $390,800 (high); v2 $390,600 (high). $430,388 by size-adjusted price, $350,741 by price/assessed (4 flip resales within 1 mi, 24 months, median 0.6 mi away); high confidence; CHECK: ARV is 2.2x the list price
- 2040 Laketon Rd: list $20,000; v1 $208,700 (high); v2 $186,700 (high). $208,262 by size-adjusted price, $165,112 by price/assessed (4 flip resales within 0.5 mi, 18 months, median 0.4 mi away); high confidence; CHECK: ARV is 9.3x the list price
