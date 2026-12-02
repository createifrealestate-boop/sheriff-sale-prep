# County ARV backtest (2026-11-30 county data)

503 flip resales since 2025-01-01; size exponent fit b = 0.74; parcel coordinates for 99% of them.

| run | coverage | n | median miss | within 10% | within 20% | median bias |
|---|---|---|---|---|---|---|
| v1 | 97% | 488 | 12.2% | 43% | 70% | -2.8% |
| v1 no flips | 97% | 488 | 11.3% | 46% | 72% | -2.8% |
| v2 | 97% | 486 | 12.6% | 42% | 71% | -4.5% |
| v2 no flips | 96% | 485 | 12.3% | 43% | 71% | -6.1% |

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
| path: fallback | 107 | 12.6% | 70% | -2.3% |
| path: flips | 379 | 12.7% | 71% | -5.0% |
| conf: high | 176 | 9.2% | 76% | -5.2% |
| conf: low | 107 | 12.6% | 70% | -2.3% |
| conf: medium | 203 | 14.6% | 66% | -4.9% |
| size: 1,200-1,599 | 168 | 13.0% | 70% | -2.7% |
| size: 1,600-1,999 | 101 | 13.2% | 73% | -7.3% |
| size: 2,000+ | 68 | 15.1% | 62% | +0.4% |
| size: <1,200 | 149 | 12.0% | 74% | -7.0% |
| price: $100-199k | 150 | 13.5% | 66% | +1.9% |
| price: $200-299k | 186 | 11.1% | 77% | -5.1% |
| price: $300k+ | 137 | 13.1% | 71% | -10.0% |
| price: <$100k | 13 | 32.9% | 38% | +32.9% |
| radius: 0.5 mi | 98 | 11.9% | 76% | -5.7% |
| radius: 1 mi | 252 | 13.4% | 68% | -4.2% |
| radius: 1.5 mi | 76 | 12.5% | 75% | -5.9% |
| radius: 2 mi | 54 | 14.5% | 68% | -5.1% |
| radius: n/a | 6 | 7.8% | 83% | +7.8% |
| part_size_adjusted_or_ppsf alone | 486 | 16.4% | 57% | -2.1% |
| part_price_to_assessed alone | 486 | 13.8% | 62% | -5.9% |

## v2 no flips

| group | n | median miss | within 20% | median bias |
|---|---|---|---|---|
| path: fallback | 485 | 12.3% | 71% | -6.1% |
| conf: low | 485 | 12.3% | 71% | -6.1% |
| size: 1,200-1,599 | 168 | 11.3% | 74% | -5.0% |
| size: 1,600-1,999 | 101 | 15.3% | 64% | -9.0% |
| size: 2,000+ | 67 | 12.0% | 67% | +2.7% |
| size: <1,200 | 149 | 12.3% | 74% | -9.2% |
| price: $100-199k | 150 | 13.8% | 67% | -2.9% |
| price: $200-299k | 186 | 11.5% | 73% | -8.1% |
| price: $300k+ | 136 | 10.9% | 76% | -7.0% |
| price: <$100k | 13 | 24.3% | 46% | +24.3% |
| radius: 0.5 mi | 412 | 12.2% | 72% | -6.6% |
| radius: 1 mi | 67 | 13.2% | 64% | -4.8% |
| radius: n/a | 6 | 7.8% | 83% | +7.8% |
| part_size_adjusted_or_ppsf alone | 485 | 15.0% | 63% | -4.5% |
| part_price_to_assessed alone | 485 | 14.4% | 62% | -7.9% |

## v2 tuning sweep (in-sample)

| setting | n | median miss | within 20% | median bias |
|---|---|---|---|---|
| size_exp 0.4 | 486 | 12.4% | 71% | -5.1% |
| size_exp 0.5 | 486 | 12.5% | 71% | -5.3% |
| size_exp 0.6 | 486 | 12.5% | 71% | -5.0% |
| size_exp 0.7 | 486 | 12.7% | 71% | -4.5% |
| size_exp 0.8 | 486 | 12.8% | 70% | -4.3% |
| size_exp 1.0 | 486 | 12.8% | 70% | -3.6% |
| weight_size 0.0 | 486 | 13.8% | 62% | -5.9% |
| weight_size 0.3 | 486 | 12.3% | 68% | -5.1% |
| weight_size 0.5 | 486 | 12.6% | 71% | -4.5% |
| weight_size 0.7 | 486 | 13.3% | 66% | -3.2% |
| weight_size 1.0 | 486 | 16.4% | 57% | -2.1% |
| fallback_pct 0.4 (no flips) | 485 | 23.3% | 41% | -21.8% |
| fallback_pct 0.5 (no flips) | 485 | 18.4% | 55% | -15.8% |
| fallback_pct 0.6 (no flips) | 485 | 14.8% | 65% | -10.6% |
| fallback_pct 0.7 (no flips) | 485 | 12.3% | 71% | -6.1% |

## Current On Market listings (1436)

ARV / list price (median, listings $40k+):

| size | v1 | v2 |
|---|---|---|
| 1,200-1,599 | 1.27 (n 440) | 1.31 (n 447) |
| 1,600-1,999 | 1.4 (n 194) | 1.39 (n 200) |
| 2,000+ | 1.46 (n 95) | 1.5 (n 95) |
| <1,200 | 1.16 (n 483) | 1.2 (n 485) |

Paths v1: {'none': 139, 'fallback': 1018, 'flips': 279}; v2: {'none': 124, 'flips': 1090, 'fallback': 222}
Confidence v1: {'high': 505, 'medium': 0, 'low': 792, None: 139}; v2: {'high': 327, 'medium': 763, 'low': 222, None: 124}
v2 'check' flags (ARV over arv.check_multiple x list, $40k+ listings): 76

Spot checks:

- 938 Greenfield Ave: list $179,900; v1 $390,800 (high); v2 $390,600 (high). $430,388 by size-adjusted price, $350,741 by price/assessed (4 flip resales within 1 mi, 24 months, median 0.6 mi away); high confidence
- 2040 Laketon Rd: list $20,000; v1 $208,700 (high); v2 $186,700 (high). $208,262 by size-adjusted price, $165,112 by price/assessed (4 flip resales within 0.5 mi, 18 months, median 0.4 mi away); high confidence
