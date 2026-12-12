# CashPilot AI — Review 2 Readiness Documentation

## 1. Assessment Criterion Mapping

### Data Science (25 Marks)

| Criterion | Implemented Module(s) | Computed Evidence (Observed on `datasets/dataset_project.csv`) | UI Section |
| --- | --- | --- | --- |
| 1. Exploratory Data Analysis (EDA) | `backend/app/data_science_core.py`, `backend/app/data_science.py`, `frontend/src/DataScience.tsx` | Descriptive stats (`count`, `mean`, `median`, `std`, `Q1`, `Q3`, `IQR`, `skewness`), univariate & monthly distributions, sampled scatter plots, 9×9 Pearson correlation matrix, currency comparison, and IQR + Isolation Forest outlier screening (`USD`: 44,884 usable; 2,080 IQR amount outliers). | **Data Science → Exploratory Data Analysis** |
| 2. Data Cleansing and Imputation | `backend/app/data_science_core.py`, `frontend/src/DataScience.tsx` | 50,000 raw rows → 1,161 exact duplicates removed → 137 invalid (`due_date < issue_date`) excluded → 48,702 usable rows; empty `area_business` column dropped (`50,000` missing); `9,654` missing `clear_date` entries preserved as censored outcomes (never zero-imputed); isolated educational Mean/Median/Mode imputation demo. | **Data Science → Data Cleaning** |
| 3. Feature Transformation and Scaling | `backend/app/data_science_core.py`, `backend/app/ml_core.py`, `frontend/src/DataScience.tsx` | Train-fit `StandardScaler`, `MinMaxScaler`, `OneHotEncoder`, cyclical `(sin, cos)` month encoding (`Dec ↔ Jan = Jan ↔ Feb = 0.5176`), and `log1p` monetary transform reducing USD train amount skewness from `2.7567` to `-0.9640` (CAD: `2.1440` → `-0.9841`). | **Data Science → Feature Transformation** |
| 4. Feature Selection & Dimensionality Reduction | `backend/app/data_science_core.py`, `backend/app/validation.py`, `frontend/src/DataScience.tsx` | Train-split ANOVA F-test, Mutual Information (`prior_mean_delay_days` top USD MI `0.1248`, ANOVA F `1828.126`), Pearson `r`, Spearman `ρ`, stored SHAP & `relationship_days` ablation, interactive read-only subset probe, and train-fit `StandardScaler` + `PCA` (`USD`: 5 PCs for 80%, 7 PCs for 90% & 95%; `CAD`: 5/6/7 PCs). | **Data Science → Feature Selection / Dimensionality Reduction** |

### Artificial Intelligence (20 Marks)

| Criterion | Implemented Module(s) | Computed Evidence | UI Section |
| --- | --- | --- | --- |
| 1. Implementation of AI Algorithms & Techniques | `ml_core.py`, `validation.py`, `advanced_core.py`, `forecast_core.py`, `optimization_core.py` | Logistic Regression, Random Forest (Clf/Reg), XGBoost (Clf/Reg), Ridge/Linear Regression, K-Means, Isolation Forest, SHAP (`LinearExplainer`/`TreeExplainer`), Time-Series Forecasting (`Seasonal naive`, `Moving average`, `ARIMA(1,0,1)`, `XGBoost`), Heuristics (`FIFO`, `Greedy`), and `OR-Tools CBC MILP`. | **AI Predictions**, **Forecasting**, **Optimization**, **Advanced**, **Review 2** |
| 2. Knowledge Representation and Reasoning | `backend/app/knowledge_core.py`, `backend/app/review.py`, `frontend/src/Review2.tsx`, `frontend/src/Maintenance.tsx` | Explicit 12-entity / 12-relation financial knowledge graph + 8 deterministic symbolic forward-chaining rules (`R1`–`R8`) with input facts, conditions, execution traces, conclusions, and preventive recommendations separated from ML probabilities. | **Review 2 → Knowledge & Reasoning** / **Maintenance** |
| 3. Integration of AI Components & System Development | `main.py`, `predictions.py`, `forecasting.py`, `optimization.py`, `twin.py`, `maintenance.py`, `review.py` | 11-stage pipeline spanning analytical CSV isolation, PostgreSQL operational ledger, currency-matched model registry (`USD`, `CAD`, `INR`), forecasting, optimization, Digital Twin, and symbolic risk reasoning. | **Review 2 → System Integration** |
| 4. Progress Demonstration & Initial Performance Evaluation | `datasets/*-results.json`, `experiments/*`, `frontend/src/Review2.tsx` | Dynamically loaded persisted benchmarks: USD AUC `0.7693` (MAE `3.514d`), CAD AUC `0.9257` (MAE `4.266d`), Phase 9 synthetic AUC `0.7624` (MAE `11.965d`), plus explicit baseline comparisons and limitations. | **Review 2 → Consolidated Evaluations** |

---

## 2. Dataset Information & Preprocessing Results

- **Source file**: `datasets/dataset_project.csv` (read-only analytical dataset; never committed to Git and never merged into operational ledger tables).
- **SHA-256 checksum**: `3409441a8ecc48438a0fd42421ce3230d95305f7afcefb732bf232a948b6cf88`
- **Raw dimensions**: `50,000` rows × `19` columns (`60,006` missing cells: `50,000` in `area_business`, `10,000` in `clear_date`, `6` in `invoice_id`).
- **Exact duplicates removed**: `1,161` rows (`48,839` rows remaining after deduplication).
- **Invalid records excluded**: `137` rows (`127` USD, `10` CAD) due to `due_date < issue_date`.
- **Usable cleaned dataset**: `48,702` rows × `18` columns (`39,048` settled, `9,654` unsettled/censored, `1,424` unique customers):
  - **USD**: `44,884` usable (`35,932` settled, `8,952` unsettled, `1,248` customers; `2018-12-30` to `2020-05-22`).
  - **CAD**: `3,818` usable (`3,116` settled, `702` unsettled, `176` customers; `2018-12-30` to `2020-05-19`).
- **Remaining missing values**: `9,654` missing cells exclusively in `clear_date` for unsettled/open invoices (retained as censored outcomes; never zero-imputed).
- **Privacy safeguard**: `name_customer` and raw `cust_number` are excluded/masked (`CUST-xxxx`) in all public analytical previews.

---

## 3. Data Science Methodology, Transformations, Selection & PCA

### Descriptive & Outlier Analysis (USD vs CAD Isolated)
- **USD (`n = 44,884`)**: Amount mean `30,344.55`, median `17,032.00`, IQR `40,605.97`, skewness `2.3826` (`2,080` IQR outliers, `4.63%`). Settled delay (`n = 35,932`) median `0.0` days, IQR `5.0` days (`2,498` IQR outliers, `6.95%`). Isolation Forest (`n = 5,000` sample, 5% contamination) flagged `250` multivariate anomalies (`124` overlapping univariate IQR bounds).
- **CAD (`n = 3,818`)**: Amount mean `56,205.72`, median `31,013.09`, IQR `69,845.06`, skewness `1.9913`. Settled delay (`n = 3,116`) median `4.0` days, IQR `7.0` days.

### Feature Engineering & Transformations
- Exact 10 issue-time features from `app/ml_core.py`: `log_amount_major`, `payment_terms_days`, `prior_invoice_count`, `prior_settled_count`, `prior_mean_delay_days`, `prior_late_fraction`, `log_prior_outstanding_major`, `relationship_days`, `issue_month_sin`, `issue_month_cos`.
- All supervised scalers (`StandardScaler`, `MinMaxScaler`), encoders (`OneHotEncoder`), feature selectors, and `PCA` fit **strictly on the chronological training split** to prevent leakage.
- `log1p` transformation reduced training amount skewness: `2.7567 → -0.9640` (USD) and `2.1440 → -0.9841` (CAD).

### Statistical Feature Selection (Chronological Training Split)
- **USD Top 5 by Mutual Information**:
  1. `prior_mean_delay_days`: MI `0.1248`, ANOVA F `1828.126`, Pearson `r = 0.2855`, Spearman `ρ = 0.5219`
  2. `prior_late_fraction`: MI `0.1097`, ANOVA F `2897.862`, Pearson `r = 0.3512`, Spearman `ρ = 0.3422`
  3. `log_prior_outstanding_major`: MI `0.0889`, ANOVA F `55.638`
  4. `prior_settled_count`: MI `0.0694`, ANOVA F `769.216`
  5. `prior_invoice_count`: MI `0.0515`, ANOVA F `815.795`
- **Ablation finding**: External USD validation selected Random Forest (`min_samples_leaf=15`) with `ablation=True` (excluding `relationship_days`, validation AUC `0.7881` vs `0.7815`).

### Principal Component Analysis (PCA)
- Computed on `StandardScaler`-transformed training numeric engineered features (targets, raw IDs, future outcomes, and zero-variance columns excluded).
- **USD**: `PC1` = `29.34%`, `PC2` = `18.78%` (`48.12%` cumulative), `PC3` = `12.89%`; `5` PCs for 80%, `7` PCs for 90% and 95% variance.
- **CAD**: `PC1` = `38.90%`, `PC2` = `15.36%` (`54.27%` cumulative), `PC3` = `12.05%`; `5` PCs for 80%, `6` PCs for 90%, `7` PCs for 95% variance.
- PCA is maintained as an analytical diagnostic rather than replacing the interpretable 10-feature production schema.

---

## 4. Knowledge Representation, Symbolic Reasoning & AI Integration

- **Domain Knowledge Graph (`app/knowledge_core.py`)**: Represents 12 live entities (`Business`, `Customer`, `Supplier`, `Invoice`, `Transaction`, `CashBalance`, `ReserveThreshold`, `PaymentObligation`, `ActiveMLModel`, `Forecast`, `RiskAssessment`, `PreventiveRecommendation`) and 12 typed relationships (`HAS_CUSTOMER`, `HAS_SUPPLIER`, `OWNS_INVOICE`, `SETTLED_BY`, `UPDATES`, `GOVERNED_BY`, `USES_MODEL`, `FEEDS`, `CREATES`, `EVALUATED_BY`, `CONSTRAINS`, `DERIVES`).
- **Rule-Based Reasoning (`R1`–`R8`)**: Deterministic symbolic rules evaluate reserve shortfalls, negative projected funding gaps, overdue receivables/payables, contractual fallback when no compatible model is active, optimization infeasibility guardrails, and PSI drift (`>= 0.25`)—kept strictly separate from probabilistic ML predictions.
- **11-Stage Architecture**: `Data ingestion → Data cleansing → EDA → Feature engineering → ML predictions → Explainability (SHAP) → Cash flow forecasting → Payment optimization (FIFO/Greedy/CBC MILP) → Financial Digital Twin → Risk reasoning → Preventive recommendations`.

---

## 5. Actual Measured Model Performance & Known Limitations

- **External USD (`datasets/usd-candidate-results.json` / `usd-results.json`, `n_test = 1,621`)**: Random Forest (`ablation=True`), Accuracy `64.96%`, Precision `50.57%`, Recall `77.34%`, F1 `0.6115`, ROC-AUC `0.7693`, Brier `0.1840`, Delay MAE `3.514` days (vs due-date `4.940`d and historical-delay `4.099`d).
- **External CAD (`datasets/cad-candidate-results.json` / `cad-results.json`, `n_test = 149`)**: XGBoost (`max_depth=2`, `ablation=False`), Accuracy `78.52%`, Precision `96.59%`, Recall `74.56%`, F1 `0.8416`, ROC-AUC `0.9257`, Brier `0.1144`, Delay MAE `4.266` days.
- **Known Limitations**:
  - USD and CAD are distinct customer populations and currencies; metrics are not directly comparable and never transfer automatically to INR businesses.
  - On the held-out CAD test set, the Random Forest regressor (`4.266` days MAE) **did not outperform** the historical customer mean delay baseline (`3.684` days MAE).
  - Source, licensing, and exact accounting semantics of `datasets/dataset_project.csv` remain unverified.
  - Synthetic demo experiments reflect controlled generated data, not empirical production accuracy.

---

## 6. Recommended Live Demonstration Sequence

1. **Data Science Studio (`Data Science` in sidebar)**:
   - Dataset Overview → Exploratory Data Analysis (`USD` & `CAD`) → Data Cleaning → Feature Transformation → Feature Selection & Interactive Subset Probe → Dimensionality Reduction (PCA) → Research Findings.
2. **AI & Knowledge Reasoning (`Review 2`, `AI Predictions`, `Forecasting`, `Optimization`, `Digital Twin`, `Maintenance`)**:
   - Review 2 Coverage Matrix → Knowledge Graph & Symbolic Rule Traces → AI Predictions (models + SHAP) → Forecasting → Optimization (FIFO / Greedy / CBC MILP) → Digital Twin stress scenarios.

---

## 7. Verification & Test Results

- **Frontend production build**: `cd frontend && npm run build` (`tsc --noEmit && vite build`) — **passed** (`47 modules transformed`, `dist/assets/index-D0AFOZ8y.css` `21.87 kB`, `dist/assets/index-D-pmpLtX.js` `371.14 kB`).
- **Data Science & Symbolic Reasoning unit suite (local Python 3.13)**: `cd backend && python -m pytest tests/test_data_science_core.py -v` — **4 passed** (preprocessing, duplicates/missingness/privacy masking, EDA currency isolation & descriptive stats, transformations/selection/PCA, and all 8 symbolic reasoning rules).
- **Real CSV verification**: Executed `data_science_core` end-to-end on `datasets/dataset_project.csv` (`2.51s` cold compute for Overview, Cleaning, USD EDA, Transforms, Selection, PCA).
- **Docker full test suite (`docker compose exec api python -m pytest -v`)**: **68 passed, 0 skipped, 0 failed** in `51.44s` inside Python 3.11.18 (`cashpilot-ai-api-1`), covering all 62 existing regression tests plus 6 new tests across `tests/test_data_science_core.py` (4 passed) and `tests/test_review2.py` (2 passed, verifying `ml_core.prepare` feature parity and authenticated `/data-science/*` + `/review/*` endpoints).
- **Live API health & frontend build**: `http://localhost:8000/health` returns `200 OK` (`{"status":"ok","database":"not checked"}`) with PostgreSQL healthy and Alembic at `0006 (head)`; `cd frontend && npm run build` passes cleanly (`47 modules transformed`).
- **Remaining manual step**: Open `http://localhost:5173` at 100% browser zoom to visually walk through the Data Science Studio and Review 2 tabs in the browser.
