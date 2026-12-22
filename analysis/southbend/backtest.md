# South Bend ARV backtest (2026-12-22)

size exponent 0.378; 1126 flips since 2023

**all county**: 681 flip resales since 2025, 666 valued. As scored: median miss 14.9%, median bias -8.4%, over by 10%+ on 19%, over by 20%+ on 11%
- by_conf: high n 354 miss 11% bias -6%; low n 30 miss 12% bias -5%; medium n 282 miss 18% bias -6%
- by_path: fallback n 30 miss 12% bias -5%; flips n 636 miss 14% bias -6%
- by_price: $100-199k n 325 miss 13% bias -5%; $200-299k n 212 miss 13% bias -10%; $300k+ n 84 miss 15% bias -12%; <$100k n 45 miss 62% bias +62%
- by_size: 1,200-1,599 n 180 miss 13% bias -6%; 1,600-1,999 n 83 miss 11% bias -2%; 2,000+ n 78 miss 15% bias +2%; <1,200 n 325 miss 14% bias -8%
- by_radius: 0.5 mi n 343 miss 14% bias -6%; 1 mi n 248 miss 13% bias -6%; 1.5 mi n 40 miss 13% bias -1%; 2 mi n 35 miss 15% bias -2%
- parts (raw): size-adjusted {'n': 666, 'median_miss': 0.146, 'within_10': 0.374, 'within_20': 0.635, 'median_bias': -0.051, 'mean_bias': 0.012}; price/assessed {'n': 666, 'median_miss': 0.181, 'within_10': 0.281, 'within_20': 0.556, 'median_bias': -0.073, 'mean_bias': -0.028}
**South Bend city**: 359 flip resales since 2025, 357 valued. As scored: median miss 14.8%, median bias -8.1%, over by 10%+ on 20%, over by 20%+ on 12%
- by_conf: high n 188 miss 11% bias -6%; low n 4 miss 33% bias -10%; medium n 165 miss 19% bias -4%
- by_path: fallback n 4 miss 33% bias -10%; flips n 353 miss 14% bias -6%
- by_price: $100-199k n 218 miss 13% bias -6%; $200-299k n 75 miss 11% bias -9%; $300k+ n 27 miss 26% bias -26%; <$100k n 37 miss 56% bias +56%
- by_size: 1,200-1,599 n 92 miss 13% bias -7%; 1,600-1,999 n 39 miss 12% bias -0%; 2,000+ n 34 miss 19% bias -2%; <1,200 n 192 miss 15% bias -7%
- by_radius: 0.5 mi n 217 miss 15% bias -5%; 1 mi n 127 miss 12% bias -7%; 1.5 mi n 9 miss 16% bias -0%; 2 mi n 4 miss 31% bias +31%
- parts (raw): size-adjusted {'n': 357, 'median_miss': 0.157, 'within_10': 0.361, 'within_20': 0.602, 'median_bias': -0.038, 'mean_bias': 0.031}; price/assessed {'n': 357, 'median_miss': 0.186, 'within_10': 0.275, 'within_20': 0.546, 'median_bias': -0.075, 'mean_bias': -0.024}

**Listings**: 64 active, 60 matched to a parcel, 59 scored; ARV confidence Counter({'medium': 35, 'high': 24, None: 5}); CHECK flags 2
Zillow size / county size: median 1.00, within 10% on 44 of 60
Rehab level Counter({'Cosmetic': 29, 'Medium': 26, 'Heavy': 4}); refi passes 0; HUD rent on 0; Coldwell Banker page on 36
Max offer (flip $30k or $0-left BRRRR) as share of asking: 90%+: 1, 80%+: 2, 70%+: 3, 60%+: 4

| listing | ask | ARV | conf | flips | rehab | max offer | why ARV |
|---|---|---|---|---|---|---|---|
| 26408 Tyris Ave | 84,900 | 248,200 | high CHECK | 3 | Cosmetic 30,800 | 159% | $237,533 by size-adjusted price, $258,781 by price/assessed (3 flip resales within 2 mi, 24 months, median 1.8 mi away); high confidence; CHECK: ARV is 2.9x the list price |
| 753 Cleveland Ave | 76,500 | 167,600 | high | 11 | Cosmetic 35,000 | 82% | $156,153 by size-adjusted price, $178,977 by price/assessed (11 flip resales within 0.5 mi, 18 months, median 0.3 mi away); high confidence |
| 1414 E Bowman St | 75,000 | 146,800 | high | 7 | Cosmetic 20,900 | 80% | $141,730 by size-adjusted price, $151,873 by price/assessed (7 flip resales within 0.5 mi, 18 months, median 0.2 mi away); high confidence |
| 1733 Caroline St | 110,000 | 189,200 | medium | 8 | Medium 46,800 | 63% | $153,417 by size-adjusted price, $257,995 by price/assessed (8 flip resales within 0.5 mi, 18 months, median 0.3 mi away); medium confidence: the two methods differ by 51% |
| 2506 Bergan St | 119,000 | 211,900 | high | 4 | Medium 67,000 | 57% | $210,124 by size-adjusted price, $213,650 by price/assessed (4 flip resales within 0.5 mi, 18 months, median 0.3 mi away); high confidence |
| 518 E Irvington Ave | 124,900 | 161,900 | high | 8 | Cosmetic 23,000 | 56% | $162,965 by size-adjusted price, $160,826 by price/assessed (8 flip resales within 0.5 mi, 18 months, median 0.2 mi away); high confidence |
| 1344 E Bowman St | 109,900 | 143,700 | high | 7 | Cosmetic 20,400 | 52% | $140,439 by size-adjusted price, $146,995 by price/assessed (7 flip resales within 0.5 mi, 18 months, median 0.2 mi away); high confidence |
| 1309 E Fox St | 59,000 | 124,100 | high | 4 | Medium 32,400 | 49% | $133,508 by size-adjusted price, $114,669 by price/assessed (4 flip resales within 0.5 mi, 18 months, median 0.4 mi away); high confidence |
| 510 S Ironwood Dr | 89,500 | 135,300 | high | 5 | Medium 29,700 | 46% | $147,361 by size-adjusted price, $123,242 by price/assessed (5 flip resales within 0.5 mi, 18 months, median 0.2 mi away); high confidence |
| 3006 Hartzer St | 124,900 | 133,500 | high | 3 | Cosmetic 18,800 | 41% | $122,999 by size-adjusted price, $144,093 by price/assessed (3 flip resales within 0.5 mi, 18 months, median 0.5 mi away); high confidence |
| 2215 S William St | 119,000 | 129,600 | high | 4 | Cosmetic 20,400 | 38% | $133,028 by size-adjusted price, $126,074 by price/assessed (4 flip resales within 0.5 mi, 18 months, median 0.2 mi away); high confidence |
| 713 S Edison Ave | 80,000 | 123,400 | medium | 8 | Medium 31,500 | 37% | $151,919 by size-adjusted price, $116,214 by price/assessed (8 flip resales within 0.5 mi, 18 months, median 0.4 mi away); medium confidence: the two methods differ by 27% |
| 1861 N Olive St | 75,000 | 174,000 | high | 7 | Heavy 76,400 | 36% | $190,949 by size-adjusted price, $156,961 by price/assessed (7 flip resales within 0.5 mi, 18 months, median 0.2 mi away); high confidence |
| 2017 N Brookfield St | 119,900 | 126,200 | medium | 7 | Cosmetic 22,400 | 34% | $172,296 by size-adjusted price, $102,099 by price/assessed (7 flip resales within 0.5 mi, 18 months, median 0.5 mi away); medium confidence: the two methods differ by 51% |
| 2502 Poland St | 100,000 | 190,400 | high | 3 | Medium 83,000 | 34% | $178,935 by size-adjusted price, $201,830 by price/assessed (3 flip resales within 1 mi, 18 months, median 0.9 mi away); high confidence |

Not matched: 2830 Locust Ln 46615; 52758 Lynnwood Ave 46628; 1306 N Johnson St 46628; 817 Adams Rd 46628
