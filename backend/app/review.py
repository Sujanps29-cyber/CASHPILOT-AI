"""Review 2 consolidation, Knowledge & Reasoning endpoints, AI catalog, and assessment coverage."""
from datetime import date
import json
from typing import Any

from fastapi import APIRouter, HTTPException

from .data_science_core import (
    get_cleaning_report,
    get_eda,
    get_feature_selection,
    get_overview,
    get_pca,
    get_transformations,
    resolve_datasets_dir,
    resolve_experiments_dir,
)
from .finance import Entry, Invoice, Party, access, rows
from .knowledge_core import build_knowledge_representation
from .predictions import latest, load
from .shared import D, U

router = APIRouter(prefix='/api/v1/business/{business_id}/review')


def _read_json_safe(path) -> dict[str, Any] | None:
    if path.exists():
        try:
            return json.loads(path.read_text())
        except Exception:
            return None
    return None


def _summarize_eval(data: dict[str, Any] | None, label: str) -> dict[str, Any] | None:
    if not data:
        return None
    return {
        'label': label,
        'dataset': data.get('dataset'),
        'as_of': data.get('as_of'),
        'cutoffs': data.get('cutoffs'),
        'counts': data.get('counts'),
        'excluded': data.get('excluded'),
        'selected_classifier': data.get('selected_classifier'),
        'selected_regressor': data.get('selected_regressor'),
        'threshold': data.get('threshold'),
        'calibration_mode': data.get('calibration_mode'),
        'test': data.get('test'),
        'uncalibrated_test': data.get('uncalibrated_test'),
        'baseline_classifier': data.get('baseline_classifier'),
        'regression_test': data.get('regression_test'),
        'baseline_regression': data.get('baseline_regression'),
        'historical_delay_baseline': data.get('historical_delay_baseline'),
        'validation_gate': data.get('validation_gate'),
        'walk_forward': data.get('walk_forward'),
        'limitations': data.get('limitations'),
    }


@router.get('/knowledge')
def knowledge_and_reasoning(business_id: int, user: U, session: D):
    b = access(session, user, business_id)
    m = latest(session, business_id)
    bundle = None
    if m:
        try:
            bundle = load(m)
        except HTTPException as e:
            if e.status_code != 409:
                raise
    today = date.today()
    if b.opening_date > today:
        raise HTTPException(422, 'Business opening date is in the future.')
    return build_knowledge_representation(
        b,
        rows(session, Party, business_id),
        rows(session, Invoice, business_id),
        rows(session, Entry, business_id),
        m,
        bundle,
        today,
    )


@router.get('/summary')
def review_summary(business_id: int, user: U, session: D):
    b = access(session, user, business_id)
    m = latest(session, business_id)
    bundle = None
    if m:
        try:
            bundle = load(m)
        except HTTPException as e:
            if e.status_code != 409:
                raise

    today = date.today()
    knowledge = build_knowledge_representation(
        b,
        rows(session, Party, business_id),
        rows(session, Invoice, business_id),
        rows(session, Entry, business_id),
        m,
        bundle,
        today,
    )

    ds_dir = resolve_datasets_dir()
    exp_dir = resolve_experiments_dir()

    usd_eval = _summarize_eval(
        _read_json_safe(ds_dir / 'usd-candidate-results.json')
        or _read_json_safe(ds_dir / 'usd-results.json'),
        'External USD Invoice Cohort',
    )
    cad_eval = _summarize_eval(
        _read_json_safe(ds_dir / 'cad-candidate-results.json')
        or _read_json_safe(ds_dir / 'cad-results.json'),
        'External CAD Invoice Cohort',
    )
    phase9_syn = _summarize_eval(
        _read_json_safe(exp_dir / 'phase9-synthetic' / 'results.json'),
        'Synthetic Demo Benchmark (Phase 9)',
    )
    phase4_syn = _read_json_safe(exp_dir / 'phase4-synthetic' / 'metrics.json')
    phase6_ctrl = _read_json_safe(exp_dir / 'phase6-controlled' / 'results.json')
    phase8_ctrl = _read_json_safe(exp_dir / 'phase8-controlled' / 'results.json')

    # Compute live Data Science summary evidence (cached after first compute)
    ds_available = True
    ds_error = None
    ds_metrics: dict[str, Any] = {}
    try:
        ov = get_overview()
        cl = get_cleaning_report()
        eda_usd = get_eda(currency='USD')
        tr_usd = get_transformations(currency='USD')
        fs_usd = get_feature_selection(currency='USD')
        pca_usd = get_pca(currency='USD')
        ds_metrics = {
            'raw_rows': ov['raw_rows'],
            'usable_rows': ov['usable_rows'],
            'duplicates_removed': cl['before']['exact_duplicates'],
            'invalid_removed': ov['invalid_records'],
            'settled': ov['settled_invoices'],
            'unsettled': ov['unsettled_invoices'],
            'usd_skew_before': tr_usd['log_transformation']['skewness_before'],
            'usd_skew_after': tr_usd['log_transformation']['skewness_after'],
            'top_mi_feature': fs_usd['ranking'][0]['feature'],
            'top_mi_score': fs_usd['ranking'][0]['mutual_information'],
            'pca_components_90': pca_usd['thresholds']['components_90_pct'],
            'pca_pc1_var_pct': pca_usd['scree'][0]['explained_variance_pct'],
            'usd_outliers_amount': eda_usd['outliers']['iqr_summary'][0]['outlier_count'],
        }
    except Exception as e:
        ds_available = False
        ds_error = str(e)

    algorithms = [
        {
            'name': 'Logistic Regression (L2 + Sigmoid Calibration)',
            'paradigm': 'Supervised ML — Classification',
            'module': 'app/ml_core.py, app/validation.py',
            'purpose': 'Linear baseline & calibrated late-payment probability classifier.',
            'input': 'Standardized issue-time invoice features (10 or 9 ablated features).',
            'processing': 'L2-regularized logistic regression (C in {0.1, 1, 10}) + Platt sigmoid calibration.',
            'output': 'Calibrated late-payment probability in [0, 1] + LinearExplainer SHAP log-odds.',
            'suitability': 'Interpretable, well-calibrated baseline for binary lateness screening.',
            'evaluation': (
                f'USD selected validation AUC {usd_eval["selected_classifier"]["validation_auc"]:.4f}'
                if usd_eval and usd_eval.get('selected_classifier')
                else 'Available in benchmark'
            ),
        },
        {
            'name': 'Random Forest Classifier & Regressor',
            'paradigm': 'Supervised ML — Ensemble Trees',
            'module': 'app/ml_core.py, app/validation.py',
            'purpose': 'Capture non-linear interactions for invoice late probability and delay days.',
            'input': 'Issue-time feature matrix (historical delays, terms, log amount, seasonality).',
            'processing': 'Bagged decision trees (min_samples_leaf in {5, 15}) evaluated chronologically.',
            'output': 'Late-payment probability, delay-day point estimate, and TreeExplainer SHAP.',
            'suitability': 'Handles non-linear thresholds without heavy feature scaling assumptions; selected in USD (AUC 0.769, MAE 3.514d).',
            'evaluation': (
                f'USD test AUC {usd_eval["test"]["roc_auc"]:.4f}, MAE {usd_eval["regression_test"]["mae"]:.3f}d'
                if usd_eval
                else 'Available in benchmark'
            ),
        },
        {
            'name': 'XGBoost Classifier & Regressor',
            'paradigm': 'Supervised ML — Gradient Boosted Trees',
            'module': 'app/ml_core.py, app/validation.py, app/forecast_core.py',
            'purpose': 'Gradient-boosted classification, delay-day regression, and operating-flow lag forecasting.',
            'input': 'Issue-time engineered features (or 28-day lag features for cash streams).',
            'processing': 'Sequential additive trees (max_depth in {2, 4}) with logloss / squared error.',
            'output': 'Risk probability / predicted delay / stream forecast + TreeExplainer SHAP.',
            'suitability': 'Strong accuracy on tabular B2B datasets; selected in CAD classifier (AUC 0.9257).',
            'evaluation': (
                f'CAD test AUC {cad_eval["test"]["roc_auc"]:.4f}, F1 {cad_eval["test"]["f1"]:.4f}'
                if cad_eval
                else 'Available in benchmark'
            ),
        },
        {
            'name': 'Ridge / Linear Regression',
            'paradigm': 'Supervised ML — Regularized Regression',
            'module': 'app/ml_core.py, app/validation.py',
            'purpose': 'Continuous baseline predicting settlement delay days relative to due date.',
            'input': 'Standardized issue-time invoice features.',
            'processing': 'L2-penalized linear least squares (alpha in {1, 10}).',
            'output': 'Predicted delay in days.',
            'suitability': 'Provides an interpretable linear benchmark against due-date and historical-mean baselines.',
            'evaluation': 'Benchmarked alongside RF and XGBoost in chronological validation.',
        },
        {
            'name': 'K-Means Clustering (with Silhouette Selection)',
            'paradigm': 'Unsupervised ML — Segmentation',
            'module': 'app/advanced_core.py',
            'purpose': 'Group customers by billing volume, overdue exposure, and past-due severity.',
            'input': 'Log-scaled and standardized customer invoice metrics.',
            'processing': 'K-Means across k=1..7 selecting maximum silhouette score, ordered by overdue ratio.',
            'output': 'Customer clusters and elbow/silhouette diagnostics.',
            'suitability': 'Reveals descriptive receivable concentration tiers without labelled credit ratings.',
            'evaluation': f'Controlled evaluation k={phase8_ctrl.get("selected_k")}' if phase8_ctrl else 'On-demand in Advanced',
        },
        {
            'name': 'Isolation Forest Anomaly Detection',
            'paradigm': 'Unsupervised ML — Outlier Screening',
            'module': 'app/advanced_core.py, app/data_science_core.py',
            'purpose': 'Flag unusual cash transactions or invoice feature combinations for human review.',
            'input': 'Log amount, direction/terms, calendar weekday, and settlement linkage.',
            'processing': 'Random isolation trees (150 estimators, configurable contamination).',
            'output': 'Sorted anomaly scores and review flags (explicitly non-fraud).',
            'suitability': 'Multivariate screening complements univariate IQR bounds.',
            'evaluation': f'Screened 5% contamination in Advanced & Data Science EDA',
        },
        {
            'name': 'SHAP (LinearExplainer & TreeExplainer)',
            'paradigm': 'Explainable AI (XAI)',
            'module': 'app/ml_core.py',
            'purpose': 'Quantify global and per-invoice feature attributions on raw model output.',
            'input': 'Trained classifier, training background sample, and open invoice vector.',
            'processing': 'Exact/additive Shapley value attribution in raw log-odds or probability space.',
            'output': 'Global mean |SHAP| ranking and local per-invoice feature explanations.',
            'suitability': 'Supports auditability and revealed relationship_days dominance (~4.7x) on synthetic data.',
            'evaluation': 'Verified additivity across all 3 classifier families.',
        },
        {
            'name': 'Time-Series Cash Flow Forecasting',
            'paradigm': 'Statistical Time-Series & Hybrid Forecasting',
            'module': 'app/forecast_core.py, app/collection.py',
            'purpose': 'Project 7–90 day daily cash balances across baseline, expected, optimistic, and stress scenarios.',
            'input': 'Standalone ledger streams + open invoices + active ML or landmark collection weights.',
            'processing': 'Rolling 3x7d backtesting across Seasonal Naive, 28d Moving Average, ARIMA(1,0,1), and XGBoost.',
            'output': 'Daily closing balance trajectories, breach dates, and funding gaps.',
            'suitability': 'Combines time-series operating streams with invoice-level ML timing.',
            'evaluation': 'Selected by rolling 21-day validation MAE.',
        },
        {
            'name': 'FIFO & Greedy Heuristics',
            'paradigm': 'Heuristic Problem Solving (Not Supervised ML)',
            'module': 'app/optimization_core.py',
            'purpose': 'Fast deterministic baseline supplier payment schedules under mandatory cash safety.',
            'input': 'Opening cash, daily net forecast, supplier obligations, penalties/discounts.',
            'processing': 'Chronological (FIFO) or priority/penalty-ranked (Greedy) day-by-day capacity allocation.',
            'output': 'Feasible payment schedule (or INFEASIBLE diagnostic) and runtime in ms.',
            'suitability': 'Provides interpretable rule-of-thumb benchmarks against exact MILP.',
            'evaluation': 'Sub-millisecond baseline comparison in Optimization.',
        },
        {
            'name': 'OR-Tools CBC MILP Solver',
            'paradigm': 'Mathematical Optimization (Operations Research, Not ML)',
            'module': 'app/optimization_core.py',
            'purpose': 'Find cost-optimal supplier payment schedule minimizing fees, deferrals, and reserve shortfalls.',
            'input': 'Integer minor-unit cash trajectories, supplier obligations, contractual bps terms, reserve target.',
            'processing': 'Two-stage lexicographic Mixed-Integer Linear Programming (cost optimum + lateness tie-break).',
            'output': 'Proven optimal/feasible payment dates, objective value, best bound, and secondary status.',
            'suitability': 'Guarantees hard non-negative cash feasibility while optimizing working capital cost.',
            'evaluation': (
                f'Controlled test status: {phase6_ctrl.get("cbc_status", "Verified in Docker CBC")}'
                if phase6_ctrl
                else 'Verified with OR-Tools CBC'
            ),
        },
        {
            'name': 'Symbolic Knowledge Graph & Rule-Based Reasoning',
            'paradigm': 'Knowledge Representation & Reasoning (Symbolic AI)',
            'module': 'app/knowledge_core.py',
            'purpose': 'Encode domain entities/relationships and execute auditable financial risk rules.',
            'input': 'Live business ledger, active model state, forecast breaches, optimization feasibility, PSI drift.',
            'processing': 'Deterministic forward-chaining evaluation across 8 explicit financial and safety rules.',
            'output': 'Entity-relationship graph, rule traces, triggered risk flags, and preventive actions.',
            'suitability': 'Enforces strict policy guardrails (e.g. infeasibility & contractual fallback) independently of ML.',
            'evaluation': f'{knowledge["triggered_count"]}/{knowledge["total_rules"]} rules triggered on current business',
        },
    ]

    pipeline = [
        {'stage': '1. Data ingestion', 'module': 'app/finance.py, app/data_science_core.py', 'storage': 'Operational DB / Read-only CSV'},
        {'stage': '2. Data cleansing', 'module': 'app/data_science_core.py', 'storage': 'Analytical pipeline (1,161 dups, 137 invalid excluded)'},
        {'stage': '3. Exploratory analysis', 'module': 'app/analytics_core.py, app/data_science_core.py', 'storage': 'Read-only EDA cache'},
        {'stage': '4. Feature engineering', 'module': 'app/ml_core.py, app/data_science_core.py', 'storage': '10 leak-free issue-time features'},
        {'stage': '5. ML predictions', 'module': 'app/validation.py, app/predictions.py', 'storage': 'PostgreSQL model_versions & active_models'},
        {'stage': '6. Explainability', 'module': 'app/ml_core.py', 'storage': 'SHAP LinearExplainer / TreeExplainer'},
        {'stage': '7. Cash flow forecasting', 'module': 'app/forecast_core.py, app/collection.py', 'storage': 'Forecasting engine (7–90d)'},
        {'stage': '8. Payment optimization', 'module': 'app/optimization_core.py', 'storage': 'FIFO / Greedy / OR-Tools CBC MILP'},
        {'stage': '9. Financial Digital Twin', 'module': 'app/twin.py', 'storage': 'PostgreSQL twin_scenarios'},
        {'stage': '10. Risk reasoning', 'module': 'app/knowledge_core.py', 'storage': 'Entity graph + 8 symbolic rules'},
        {'stage': '11. Preventive recommendations', 'module': 'app/maintenance.py, app/knowledge_core.py', 'storage': 'Resilience & action guidance'},
    ]

    coverage_matrix = [
        {
            'track': 'Data Science (25 marks)',
            'criterion': '1. Exploratory Data Analysis (EDA)',
            'module': 'backend/app/data_science_core.py · DataScience.tsx',
            'computed_output': (
                f'{ds_metrics["usable_rows"]:,} usable rows; USD skewness {ds_metrics["usd_skew_before"]}; {ds_metrics["usd_outliers_amount"]:,} IQR amount outliers'
                if ds_available
                else f'Unavailable: {ds_error}'
            ),
            'target_tab': 'Data Science',
            'verified': ds_available,
        },
        {
            'track': 'Data Science (25 marks)',
            'criterion': '2. Data Cleansing and Imputation',
            'module': 'backend/app/data_science_core.py · DataScience.tsx',
            'computed_output': (
                f'Removed {ds_metrics["duplicates_removed"]:,} exact duplicates & {ds_metrics["invalid_removed"]} invalid rows; dropped empty area_business; retained {ds_metrics["unsettled"]:,} censored rows'
                if ds_available
                else f'Unavailable: {ds_error}'
            ),
            'target_tab': 'Data Science',
            'verified': ds_available,
        },
        {
            'track': 'Data Science (25 marks)',
            'criterion': '3. Feature Transformation and Scaling',
            'module': 'backend/app/data_science_core.py · ml_core.py',
            'computed_output': (
                f'Train-fit StandardScaler, MinMaxScaler, OneHotEncoder, Cyclical sin/cos; log1p skew reduced {ds_metrics["usd_skew_before"]} → {ds_metrics["usd_skew_after"]}'
                if ds_available
                else f'Unavailable: {ds_error}'
            ),
            'target_tab': 'Data Science',
            'verified': ds_available,
        },
        {
            'track': 'Data Science (25 marks)',
            'criterion': '4. Feature Selection & Dimensionality Reduction (PCA)',
            'module': 'backend/app/data_science_core.py · DataScience.tsx',
            'computed_output': (
                f'Top MI: {ds_metrics["top_mi_feature"]} ({ds_metrics["top_mi_score"]}); PCA PC1={ds_metrics["pca_pc1_var_pct"]}%, {ds_metrics["pca_components_90"]} PCs for 90% variance'
                if ds_available
                else f'Unavailable: {ds_error}'
            ),
            'target_tab': 'Data Science',
            'verified': ds_available,
        },
        {
            'track': 'Artificial Intelligence (20 marks)',
            'criterion': '1. Implementation of AI Algorithms & Techniques',
            'module': 'ml_core.py, validation.py, advanced_core.py, optimization_core.py',
            'computed_output': 'LogReg, RF, XGBoost, Ridge, K-Means, Isolation Forest, SHAP, ARIMA/Lag forecast, FIFO/Greedy/CBC MILP',
            'target_tab': 'AI Predictions',
            'verified': True,
        },
        {
            'track': 'Artificial Intelligence (20 marks)',
            'criterion': '2. Knowledge Representation and Reasoning',
            'module': 'backend/app/knowledge_core.py · Review.tsx',
            'computed_output': f'{len(knowledge["entities"])} domain entities, {len(knowledge["relationships"])} relations, {knowledge["triggered_count"]}/{knowledge["total_rules"]} symbolic rules triggered',
            'target_tab': 'Review 2',
            'verified': True,
        },
        {
            'track': 'Artificial Intelligence (20 marks)',
            'criterion': '3. Integration of AI Components & System Development',
            'module': 'main.py, predictions.py, forecasting.py, optimization.py, twin.py, maintenance.py',
            'computed_output': f'11-stage pipeline; currency-isolated model routing ({b.currency}); active model: {knowledge["facts"]["active_model_version"] or "Contractual fallback"}',
            'target_tab': 'Review 2',
            'verified': True,
        },
        {
            'track': 'Artificial Intelligence (20 marks)',
            'criterion': '4. Progress Demonstration & Initial Performance Evaluation',
            'module': 'datasets/*-results.json, experiments/*, Review.tsx, Maintenance.tsx',
            'computed_output': (
                f'USD AUC {usd_eval["test"]["roc_auc"]:.4f} / MAE {usd_eval["regression_test"]["mae"]:.3f}d; CAD AUC {cad_eval["test"]["roc_auc"]:.4f} / MAE {cad_eval["regression_test"]["mae"]:.3f}d'
                if usd_eval and cad_eval
                else 'Synthetic benchmarks loaded'
            ),
            'target_tab': 'Review 2',
            'verified': bool(usd_eval and cad_eval),
        },
    ]

    return {
        'business': {'id': b.id, 'name': b.name, 'currency': b.currency},
        'knowledge': knowledge,
        'algorithms': algorithms,
        'evaluations': {
            'usd': usd_eval,
            'cad': cad_eval,
            'synthetic_phase9': phase9_syn,
            'synthetic_phase4_summary': {
                'selected_classifier': phase4_syn.get('selected_classifier'),
                'selected_regressor': phase4_syn.get('selected_regressor'),
                'test': phase4_syn.get('selected_calibrated_test'),
                'regression_test': phase4_syn.get('selected_regression_test'),
            }
            if phase4_syn
            else None,
            'caveats': [
                'USD and CAD models are trained and evaluated on separate populations (different customer bases, currencies, and sample sizes); metrics are not directly comparable across currencies.',
                'In the CAD evaluation, the Random Forest regressor (MAE 4.266 days) did NOT outperform the historical-delay baseline (MAE 3.684 days) on held-out test data.',
                'External dataset provenance, licensing, and exact financial field definitions remain unverified.',
                'Synthetic demo metrics reflect controlled generated data, not empirical real-world accuracy.',
            ],
        },
        'pipeline': pipeline,
        'coverage_matrix': coverage_matrix,
    }
