# County ARV backtest (2026-12-28 county data)

504 flip resales since 2025-01-01; size exponent fit b = 0.741; parcel coordinates for 99% of them.

| run | coverage | n | median miss | within 10% | within 20% | median bias |
|---|---|---|---|---|---|---|
| v1 | 97% | 490 | 12.0% | 43% | 70% | -2.8% |
| v1 no flips | 97% | 490 | 11.2% | 46% | 73% | -2.8% |
| v2 | 97% | 488 | 12.6% | 42% | 71% | -4.5% |
| v2 no flips | 97% | 487 | 12.3% | 43% | 72% | -5.9% |

## v1

| group | n | median miss | within 20% | median bias |
|---|---|---|---|---|
| path: fallback | 307 | 11.8% | 68% | -1.5% |
| path: flips | 183 | 12.2% | 73% | -6.1% |
| conf: high | 296 | 11.1% | 76% | -3.1% |
| conf: low | 194 | 15.0% | 61% | -0.8% |
| size: 1,200-1,599 | 171 | 11.1% | 71% | -0.6% |
| size: 1,600-1,999 | 98 | 11.4% | 69% | -2.8% |
| size: 2,000+ | 70 | 15.1% | 61% | +11.6% |
| size: <1,200 | 151 | 12.3% | 73% | -8.6% |
| price: $100-199k | 152 | 15.3% | 61% | -0.7% |
| price: $200-299k | 189 | 11.7% | 76% | -4.1% |
| price: $300k+ | 135 | 10.6% | 74% | -6.4% |
| price: <$100k | 14 | 40.2% | 43% | +40.2% |
| radius: n/a | 490 | 12.0% | 70% | -2.8% |
| part_size_adjusted_or_ppsf alone | 487 | 15.8% | 60% | +0.9% |
| part_price_to_assessed alone | 487 | 14.9% | 63% | -5.4% |

## v1 no flips

| group | n | median miss | within 20% | median bias |
|---|---|---|---|---|
| path: fallback | 490 | 11.2% | 73% | -2.8% |
| conf: high | 312 | 9.6% | 79% | -3.1% |
| conf: low | 178 | 14.8% | 61% | -0.6% |
| size: 1,200-1,599 | 171 | 9.8% | 75% | -1.7% |
| size: 1,600-1,999 | 98 | 11.2% | 74% | -3.2% |
| size: 2,000+ | 70 | 14.9% | 61% | +11.6% |
| size: <1,200 | 151 | 11.5% | 74% | -8.5% |
| price: $100-199k | 152 | 13.8% | 64% | -0.5% |
| price: $200-299k | 189 | 10.4% | 79% | -3.7% |
| price: $300k+ | 135 | 9.8% | 77% | -5.1% |
| price: <$100k | 14 | 40.2% | 43% | +40.2% |
| radius: n/a | 490 | 11.2% | 73% | -2.8% |
| part_size_adjusted_or_ppsf alone | 487 | 14.3% | 64% | +1.4% |
| part_price_to_assessed alone | 487 | 14.0% | 66% | -7.0% |

## v2

| group | n | median miss | within 20% | median bias |
|---|---|---|---|---|
| path: fallback | 108 | 12.8% | 69% | -2.1% |
| path: flips | 380 | 12.5% | 71% | -4.9% |
| conf: high | 178 | 9.2% | 76% | -5.2% |
| conf: low | 108 | 12.8% | 69% | -2.1% |
| conf: medium | 202 | 14.6% | 67% | -4.9% |
| size: 1,200-1,599 | 170 | 13.0% | 69% | -2.7% |
| size: 1,600-1,999 | 100 | 12.9% | 74% | -7.1% |
| size: 2,000+ | 69 | 15.4% | 61% | +0.5% |
| size: <1,200 | 149 | 11.9% | 75% | -7.0% |
| price: $100-199k | 152 | 13.5% | 66% | +1.7% |
| price: $200-299k | 186 | 10.9% | 77% | -4.8% |
| price: $300k+ | 137 | 13.1% | 71% | -9.1% |
| price: <$100k | 13 | 32.9% | 38% | +32.9% |
| radius: 0.5 mi | 99 | 11.8% | 76% | -5.8% |
| radius: 1 mi | 251 | 13.3% | 68% | -4.2% |
| radius: 1.5 mi | 77 | 12.5% | 74% | -5.9% |
| radius: 2 mi | 54 | 14.5% | 68% | -5.1% |
| radius: n/a | 7 | 12.9% | 71% | +12.9% |
| part_size_adjusted_or_ppsf alone | 488 | 16.3% | 57% | -2.0% |
| part_price_to_assessed alone | 488 | 13.8% | 62% | -5.7% |

## v2 no flips

| group | n | median miss | within 20% | median bias |
|---|---|---|---|---|
| path: fallback | 487 | 12.3% | 72% | -5.9% |
| conf: low | 487 | 12.3% | 72% | -5.9% |
| size: 1,200-1,599 | 170 | 11.3% | 75% | -5.0% |
| size: 1,600-1,999 | 100 | 14.8% | 65% | -8.8% |
| size: 2,000+ | 68 | 12.1% | 66% | +2.7% |
| size: <1,200 | 149 | 12.3% | 75% | -9.2% |
| price: $100-199k | 152 | 13.8% | 68% | -3.6% |
| price: $200-299k | 186 | 11.4% | 73% | -7.8% |
| price: $300k+ | 136 | 10.9% | 76% | -6.8% |
| price: <$100k | 13 | 24.3% | 46% | +24.3% |
| radius: 0.5 mi | 413 | 12.1% | 73% | -6.6% |
| radius: 1 mi | 67 | 13.2% | 64% | -4.8% |
| radius: n/a | 7 | 12.9% | 71% | +12.9% |
| part_size_adjusted_or_ppsf alone | 487 | 14.9% | 63% | -4.4% |
| part_price_to_assessed alone | 487 | 14.4% | 63% | -7.7% |

## v2 tuning sweep (in-sample)

| setting | n | median miss | within 20% | median bias |
|---|---|---|---|---|
| size_exp 0.4 | 488 | 12.3% | 71% | -5.0% |
| size_exp 0.5 | 488 | 12.5% | 71% | -5.1% |
| size_exp 0.6 | 488 | 12.4% | 72% | -4.9% |
| size_exp 0.7 | 488 | 12.6% | 71% | -4.4% |
| size_exp 0.8 | 488 | 12.6% | 70% | -4.3% |
| size_exp 1.0 | 488 | 12.8% | 70% | -3.6% |
| weight_size 0.0 | 488 | 13.8% | 62% | -5.7% |
| weight_size 0.3 | 488 | 12.3% | 68% | -4.9% |
| weight_size 0.5 | 488 | 12.6% | 71% | -4.5% |
| weight_size 0.7 | 488 | 13.3% | 66% | -3.1% |
| weight_size 1.0 | 488 | 16.3% | 57% | -2.0% |
| fallback_pct 0.4 (no flips) | 487 | 23.2% | 41% | -21.8% |
| fallback_pct 0.5 (no flips) | 487 | 18.2% | 55% | -15.8% |
| fallback_pct 0.6 (no flips) | 487 | 14.8% | 66% | -10.5% |
| fallback_pct 0.7 (no flips) | 487 | 12.3% | 72% | -5.9% |

## Current On Market listings (1671)

ARV / list price (median, listings $40k+):

| size | v1 | v2 |
|---|---|---|
| 1,200-1,599 | 1.29 (n 512) | 1.33 (n 516) |
| 1,600-1,999 | 1.41 (n 224) | 1.41 (n 229) |
| 2,000+ | 1.48 (n 113) | 1.55 (n 111) |
| <1,200 | 1.16 (n 563) | 1.19 (n 568) |

Paths v1: {'none': 154, 'fallback': 1206, 'flips': 311}; v2: {'none': 143, 'flips': 1273, 'fallback': 255}
Confidence v1: {'high': 614, 'medium': 0, 'low': 903, None: 154}; v2: {'high': 399, 'medium': 874, 'low': 255, None: 143}
v2 'check' flags (ARV over arv.check_multiple x list, $40k+ listings): 96

Spot checks:

- 938 Greenfield Ave: list $179,900; v1 $385,500 (high); v2 $390,600 (high). $430,508 by size-adjusted price, $350,741 by price/assessed (4 flip resales within 1 mi, 24 months, median 0.6 mi away); high confidence
- 2040 Laketon Rd: list $20,000; v1 $164,200 (high); v2 $165,300 (medium). $189,521 by size-adjusted price, $141,031 by price/assessed (3 flip resales within 0.5 mi, 18 months, median 0.3 mi away); medium confidence: the two methods differ by 29%
