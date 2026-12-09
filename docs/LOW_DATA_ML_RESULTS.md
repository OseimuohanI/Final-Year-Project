# Low-Data Nigerian Sentiment & Business Forecasting Results

**Experiment date:** 8 December 2026  
**Topic:** Design and Implementation of a Sentiment Analysis System to Predict the Performance of an Online Business in Nigeria

This report documents the reproducible low-data machine learning pipeline built to resolve the two primary data-scarcity bottlenecks in Pulseboard:

1. **Low-resource Nigerian multilingual sentiment modelling** (small per-language training sets across English, Nigerian Pidgin, Yoruba, Igbo, and Hausa, plus zero-shot domain transfer to Jumia Nigeria e-commerce reviews).
2. **Small-sample business performance forecasting** (short single-firm and single-product weekly histories where isolated per-entity models overfit).

All hyperparameters, regularization strengths, and calibration temperatures were selected strictly on validation splits or expanding past-only origins. Held-out test splits were evaluated once.

---

## 1. Low-Data Nigerian Sentiment Modelling

**Code:** `NLP_Service/low_data_sentiment.py`, `NLP_Service/scripts/train_nigerian_sentiment.py`  
**Trained artifact:** `NLP_Service/models/nigerian_sentiment_v1/` (pure JSON + NumPy `.npz`, zero pickle, CPU inference < 2 ms)  
**Metrics JSON:** `outputs/nigeria_ml_experiments_2026-12-08/sentiment_benchmark.json`

### Dataset & Low-Data Techniques

- **Primary supervised dataset:** NollySenti 5-language Nigerian reviews (`outputs/nigeria_public_2026-11-19/sentiment/`: 3,249 train, 485 validation, 2,411 held-out test across `eng`, `pcm`, `yor`, `ibo`, `hau`). Low-resource languages (`pcm`, `hau`, `ibo`) contain only 388–396 training examples each.
- **Privacy placeholder handling:** `[REDACTED]` tokens (~10% of tokens in the privacy-screened release) are stripped prior to feature extraction so classifiers cannot learn spurious correlations.
- **Methods addressing insufficient data:**
  1. **Joint word (1–2) + diacritic-folded word + character word-boundary (`char_wb` 3–5) sublinear TF-IDF** to handle Yoruba/Igbo/Hausa morphology and inconsistent Nigerian Pidgin orthography.
  2. **Cross-lingual pooling with smooth inverse-frequency language weighting (`power = 0.75`)** so English does not drown out smaller Nigerian languages.
  3. **Training-split-only Nigerian augmentation** (3,249 → 8,270 weighted examples): diacritic-stripped variants, Nigerian Pidgin orthographic pair swaps, and 12% token dropout (building invariance to short/noisy reviews).
  4. **Domain-adaptive hybrid variant (`hybrid_lexicon_augmented_subword_logreg`)**: combines the augmented subword features with bounded positive/negative prior features from the curated English/Pidgin lexicons (`preprocessing.py`) plus intercept regularization (`intercept_reg = 50.0`) so short out-of-domain e-commerce reviews and factual business sentences do not collapse to a negative film-review intercept.
  5. **Post-hoc validation temperature scaling & neutral abstention band (`|p_pos - 0.5| < 0.12 → neutral`)** to map calibrated binary probabilities cleanly onto Pulseboard's 3-class API (`positive`, `neutral`, `negative`).

### Held-Out NollySenti Test Results (`N = 2,411`)

| Model | Accuracy | Macro-F1 | ROC-AUC | ECE | ENG F1 | PCM F1 | YOR F1 | IBO F1 | HAU F1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Lexicon fallback baseline | 55.58% | 0.4488 | 0.6220 | 0.0197 | 0.5619 | 0.5941 | 0.3365 | 0.3365 | 0.3489 |
| Word Multinomial Naive Bayes | 79.76% | 0.7950 | 0.8580 | 0.1945 | 0.8321 | 0.8595 | 0.7847 | 0.7648 | 0.7311 |
| Word TF-IDF Logistic Regression | 81.00% | 0.8085 | 0.9088 | 0.0764 | 0.8006 | 0.8238 | 0.8209 | 0.8200 | 0.7760 |
| Regularised PyTorch Low-Data MLP | 83.12% | 0.8309 | 0.9034 | 0.0550 | 0.8481 | 0.8536 | 0.8609 | 0.8288 | 0.7600 |
| Pooled Subword LogReg (unaugmented) | 84.57% | 0.8454 | 0.9275 | 0.0640 | 0.8718 | 0.8742 | 0.8301 | 0.8678 | 0.7820 |
| Monolingual Subword LogReg (isolated) | 85.03% | 0.8500 | 0.9310 | 0.0579 | 0.8564 | 0.8701 | 0.8587 | 0.8679 | 0.7957 |
| **Pooled + Augmented Subword LogReg** | **85.77%** | **0.8576** | **0.9293** | 0.0671 | **0.8825** | **0.8762** | **0.8629** | 0.8659 | **0.7995** |
| **Hybrid Lexicon + Augmented Subword (deployed)** | **83.70%** | **0.8365** | **0.9192** | **0.0561** | 0.8652 | 0.8555 | 0.8547 | 0.8302 | 0.7760 |

### Insufficient-Data Stress Test (Learning Curve, 3 Seeds)

| Training Fraction | Mean Train Rows | Word NB Macro-F1 | Monolingual Subword F1 | Pooled + Augmented Subword F1 | Low-Resource (`pcm`/`hau`/`ibo`) Gain vs NB |
| --- | ---: | ---: | ---: | ---: | ---: |
| **10%** (~39 rows/low-res lang) | 325 | 0.6807 | 0.7018 | **0.7527** | **+7.57 F1 pts** (0.7381 vs 0.6624) |
| **25%** | 811 | 0.7376 | 0.7688 | **0.8047** | **+5.81 F1 pts** (0.7905 vs 0.7324) |
| **50%** | 1,625 | 0.7607 | 0.8222 | **0.8330** | **+7.44 F1 pts** (0.8253 vs 0.7509) |
| **75%** | 2,438 | 0.7763 | 0.8313 | **0.8450** | **+7.10 F1 pts** (0.8355 vs 0.7645) |
| **100%** | 3,249 | 0.7922 | 0.8429 | **0.8574** | **+6.29 F1 pts** (0.8511 vs 0.7882) |

At just **25% of training data**, the pooled + augmented subword model (`0.8047`) already surpasses full-data 100% Word Naive Bayes (`0.7922`).

### In-Domain Fit vs Cross-Domain E-Commerce Transfer (Zero Jumia Training Labels)

An important empirical trade-off emerged when transferring from Nollywood reviews to real Jumia Nigeria e-commerce reviews (`1,734` scored rows across `itel` and `Nivea` in `Backend/database/research-demo.sqlite`):

- Without domain-invariant lexical priors or intercept regularization, NollySenti's unpenalized negative intercept (`-1.05`) caused short out-of-domain Jumia reviews to collapse toward negative predictions (`47.9%` binary agreement with frozen 278M-parameter XLM-R).
- With **`hybrid_lexicon_augmented_subword_logreg`** (selected automatically by validation score and deployed to `NLP_Service/models/nigerian_sentiment_v1/`):
  - **Jumia Nigeria binary agreement with frozen XLM-R:** **89.18%** overall (**91.82%** on `itel`, **88.82%** on `Nivea`).
  - **Spearman correlation with real 1–5 customer stars:** `0.249` on `itel`, `0.172` combined (compared with `0.195` for frozen XLM-R).
  - **Wikimedia 11-sentence factual business quarantine:** **36.4%** neutral abstention with mean `p(positive) = 0.482` (versus 8/11 false positives from earlier Naive Bayes).
  - **NaijaSenti Pidgin Twitter audit:** Auditing `NLP_Service/evaluation/data/naijasenti_pcm_test_*.json` revealed all 300 rows have `label = 0` (positive only). Positive-class recall is **59.0%** (with 110 neutral abstentions); it is reported strictly as positive recall, never balanced 3-class accuracy.

---

## 2. Small-Sample Nigerian Business Performance Forecasting

**Code:** `NLP_Service/scripts/evaluate_nigeria_forecasting.py`  
**Metrics JSON:** `outputs/nigeria_ml_experiments_2026-12-08/forecasting_benchmark.json`

### Experiment A: Nigerian Telecom Trajectory Panel (MTN Nigeria + Globacom)

- **Target:** `weekly_english_wikipedia_user_pageviews_utc` (named public attention proxy; not revenue).
- **Predictors:** Lagged target history (`log1p`), calendar seasonality, **CBN NFEM daily FX** (7-day and 14-day lag sensitivity), **NBS monthly headline CPI**, and **GDELT news tone** (7-day & 28-day rolling averages).
- **Protocol:** Strict expanding-origin evaluation (`target_available_at_utc <= as_of_utc`) with `log1p` variance stabilization, cross-entity panel pooling with entity fixed effects, L2 regularization (`Ridge` & outlier-robust `Huber`), and prequential 90% conformal prediction intervals.

#### 1-Week Horizon (`lead_1_week`, held-out test `n = 41`, CBN FX lag 7d)

| Model | MAE | RMSE | WAPE | sMAPE | 90% PI Coverage |
| --- | ---: | ---: | ---: | ---: | ---: |
| Isolated single-firm Ridge (small-data baseline) | 14.92 | 19.00 | 28.67% | 28.39% | 92.0% |
| Naive persistence (`last_value`) | 14.59 | 20.11 | 28.02% | 30.91% | — |
| 4-week rolling mean | 12.74 | 18.15 | 24.47% | 26.35% | — |
| Pooled panel Ridge (history) | 12.12 | 16.87 | 23.28% | 26.91% | 88.0% |
| Pooled panel Ridge (history + CBN FX + NBS CPI) | 11.61 | 17.14 | 22.31% | 25.57% | 92.0% |
| **Pooled panel Ridge (history + macro + GDELT tone)** | **10.98** | **16.48** | **21.10%** | **23.28%** | **92.0%** |
| Pooled panel Huber (history + macro + GDELT tone) | 10.99 | 16.50 | 21.11% | 23.30% | 92.0% |

#### 4-Week Horizon (`lead_4_week`, held-out test `n = 35`, CBN FX lag 7d)

| Model | MAE | RMSE | WAPE | sMAPE | 90% PI Coverage |
| --- | ---: | ---: | ---: | ---: | ---: |
| Isolated single-firm Ridge (small-data baseline) | 17.08 | 21.30 | 33.91% | 30.27% | 100.0% |
| Naive persistence (`last_value`) | 12.89 | 18.32 | 25.58% | 27.82% | — |
| 4-week rolling mean | 12.38 | 18.21 | 24.57% | 24.72% | — |
| Pooled panel Ridge (history) | 11.22 | 16.55 | 22.28% | 24.99% | 89.5% |
| **Pooled panel Ridge (history + CBN FX + NBS CPI)** | **10.33** | 16.67 | **20.50%** | 22.44% | **89.5%** |
| Pooled panel Ridge (history + macro + GDELT tone) | 10.44 | 16.70 | 20.72% | **22.26%** | 89.5% |

- **Key finding 1 (Pooling solves small-sample overfitting):** Isolated per-firm Ridge overfits badly on 42–47 training rows (worse than naive persistence at both horizons). Cross-entity pooling cuts MAE by **18.8%** at 1 week and **34.3%** (95% bootstrap CI: `[1.88, 10.18]`) at 4 weeks.
- **Key finding 2 (Horizon-dependent feature lift):** Adding **CBN FX + NBS CPI** reduces MAE at both horizons; adding **GDELT news tone** adds a further **5.4% MAE reduction** at 1 week (`11.61 → 10.98`, winning 25/41 weeks; 95% CI `[-0.31, 1.64]`), while at 4 weeks macro controls + pooling dominate (`10.33` vs `10.44`).
- **Key finding 3 (FX-lag sensitivity):** Under a stricter 14-day CBN availability lag (`matched_tone_panel_fxlag14.csv`), results are virtually unchanged (`10.95` MAE at 1 week; `10.47` MAE at 4 weeks).
- **Key finding 4 (Globacom volume vs tone ablation):** On Globacom's 137 matched rows, adding **news article volume** beats tone at 1 week (`14.71` vs `17.28`), while history+macro wins at 4 weeks (`16.20`) — reinforcing that attention volume and polarity should be tested independently.

### Experiment B: Jumia Nigeria Multi-Product Pooling (`Nivea` 235 wks + short-history `itel` 36 wks)

Testing whether pooling `Nivea`'s longer Nigerian Jumia history helps stabilize forecasts for the short-history `itel` listing (10 held-out target weeks, scored with our newly trained `nigerian_trained` sentiment artifact):

| Target | Horizon | Last Value | 4-Wk Mean | Isolated itel (+Sent) | Pooled History | Pooled + Nigerian Sentiment |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| **Customer Stars (1–5)** | 1-week | 0.4025 | 0.3649 | 0.3343 | **0.3328** | 0.3423 |
| **Customer Stars (1–5)** | 2-week | 0.5313 | 0.3831 | 0.3887 | **0.3335** | **0.3338** |
| **Customer Stars (1–5)** | 4-week | 0.4612 | 0.3625 | 0.3062 | 0.3233 | **0.2986** |
| **Written Reviews / Wk** | 1-week | **2.6000** | 3.7500 | 3.0138 | 3.0006 | 3.0663 |
| **Written Reviews / Wk** | 2-week | **3.2000** | 4.6250 | 3.8001 | 3.6346 | 3.6995 |
| **Written Reviews / Wk** | 4-week | 5.6000 | 5.8750 | **4.3002** | 4.8301 | 4.8764 |

Pooling `Nivea` + `itel` consistently stabilizes short-history **customer rating forecasts** across all three horizons (best 4-week rating MAE **0.2986**, outperforming frozen XLM-R's `0.3025` and isolated `itel` models). For sparse review counts, persistence remains strongest at 1–2 weeks while sentiment-augmented regression wins at 4 weeks (`4.30` vs `5.60`).

---

## 3. Application Integration & Verification

- `NLP_Service/model.py` and `NLP_Service/schemas.py` now automatically load `NLP_Service/models/nigerian_sentiment_v1/` as `model_used: "nigerian_trained"` (mode `"nigerian_trained"`), replacing the weak 44.9%-F1 lexicon fallback in offline/CPU environments and supporting explicit selection via `SENTIMENT_PREFER_LOCAL_NIGERIAN=1`.
- `Backend/app/Services/SentimentService.php` accepts `"nigerian_trained"` alongside `"general"`, `"pidgin"`, and `"lexicon_fallback"`.
- **Automated verification:**
  - Python & Scraper tests: **144 passed, 2 skipped, 0 failed** (`pytest NLP_Service/tests Scraper/tests -q`).
  - Laravel Backend tests: **73 passed, 516 assertions** (`php artisan test`).

---

## 4. Generated Figures & Reproduction Commands

Figures (300 DPI PNG + vector SVG) in `outputs/nigeria_ml_experiments_2026-12-08/figures/`:

- `fig1_sentiment_model_comparison.png` — Overall & per-language held-out NollySenti comparison.
- `fig2_insufficient_data_learning_curve.png` — 10%→100% insufficient-data stress test & temperature calibration.
- `fig3_nigeria_telecom_forecasting.png` — Nigerian telecom panel pooling, CBN FX/NBS CPI, GDELT tone & 90% PI coverage.
- `fig4_jumia_multiprod_pooling.png` — Jumia Nigeria multi-product pooling (`Nivea` → short-history `itel`).

Reproduce end-to-end from the workspace root:

```bash
.venv/bin/python NLP_Service/scripts/train_nigerian_sentiment.py
.venv/bin/python NLP_Service/scripts/evaluate_nigeria_forecasting.py
.venv/bin/python NLP_Service/scripts/plot_nigeria_ml_results.py
.venv/bin/python -m pytest NLP_Service/tests Scraper/tests -q
```

### Honest Scope & Limitations

- NollySenti provides binary human-labelled Nigerian film reviews rather than native Nigerian e-commerce gold labels; direct in-domain Nigerian business annotation (including neutral and code-mixed examples) remains the next step for production accuracy claims.
- Telecom panel forecasts predict weekly English Wikipedia attention (a public proxy) for two matched firms (MTN Nigeria and Globacom) over 35–41 test entity-weeks, not audited company revenue or survival.
- Paired bootstrap confidence intervals for the 1-week GDELT tone lift include zero (`[-0.31, +1.64]`), so tone lift is reported as promising directional evidence rather than a universal guarantee.
