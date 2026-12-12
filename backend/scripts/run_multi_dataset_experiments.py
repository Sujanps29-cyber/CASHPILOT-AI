"""Execute the full controlled multi-dataset ML experiment suite (E1-E10) and record real metrics."""
from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.dataset_registry import (
    check_cross_dataset_overlaps,
    load_harmonized_dataset,
    resolve_dataset_path,
)
from app.experiments_core import available_algorithms, execute_experiment_spec
from app.features_v2 import SCHEMA_V1, SCHEMA_V2_AGNOSTIC, SCHEMA_V2_MONETARY


SUITE_SPECS: list[dict] = [
    {
        'id_label': 'E1-USD',
        'experiment_code': 'E1',
        'name': 'E1: Original Dataset Baseline (USD, v1 10 features)',
        'datasets': ['dataset_project'],
        'currency': 'USD',
        'feature_schema': SCHEMA_V1,
    },
    {
        'id_label': 'E1-CAD',
        'experiment_code': 'E1',
        'name': 'E1: Original Dataset Baseline (CAD, v1 10 features)',
        'datasets': ['dataset_project'],
        'currency': 'CAD',
        'feature_schema': SCHEMA_V1,
    },
    {
        'id_label': 'E2-IBM',
        'experiment_code': 'E2',
        'name': 'E2: IBM Accounts Receivable Only (Currency-Agnostic, Reconstructed Target)',
        'datasets': ['ibm_accounts_receivable'],
        'currency': 'UNKNOWN',
        'feature_schema': SCHEMA_V2_AGNOSTIC,
    },
    {
        'id_label': 'E3-B2B',
        'experiment_code': 'E3',
        'name': 'E3: B2B Invoice Payment Only (Leakage-Free, Corrected On-Time Labels)',
        'datasets': ['b2b_invoice_payment'],
        'currency': 'UNKNOWN',
        'feature_schema': SCHEMA_V2_AGNOSTIC,
    },
    {
        'id_label': 'E3-B2B-no365',
        'experiment_code': 'E3-sensitivity',
        'name': 'E3 Sensitivity: B2B Excluding Extreme Delays > 365d (Coverage vs MAE Check)',
        'datasets': ['b2b_invoice_payment'],
        'currency': 'UNKNOWN',
        'feature_schema': SCHEMA_V2_AGNOSTIC,
        'exclude_extreme_gt_days': 365,
    },
    {
        'id_label': 'E4-Orig+IBM',
        'experiment_code': 'E4',
        'name': 'E4: Original + IBM Harmonized (Currency-Agnostic)',
        'datasets': ['dataset_project', 'ibm_accounts_receivable'],
        'currency': 'ALL',
        'feature_schema': SCHEMA_V2_AGNOSTIC,
    },
    {
        'id_label': 'E5-Orig+B2B',
        'experiment_code': 'E5',
        'name': 'E5: Original + B2B Harmonized (Currency-Agnostic)',
        'datasets': ['dataset_project', 'b2b_invoice_payment'],
        'currency': 'ALL',
        'feature_schema': SCHEMA_V2_AGNOSTIC,
    },
    {
        'id_label': 'E6-All',
        'experiment_code': 'E6',
        'name': 'E6: All Compatible Datasets (Dataset A + B + C, Currency-Agnostic)',
        'datasets': ['dataset_project', 'ibm_accounts_receivable', 'b2b_invoice_payment'],
        'currency': 'ALL',
        'feature_schema': SCHEMA_V2_AGNOSTIC,
    },
    {
        'id_label': 'E7-LODO-IBM',
        'experiment_code': 'E7',
        'name': 'E7: Leave-One-Dataset-Out (Train A+C -> Cold Test IBM)',
        'datasets': ['dataset_project', 'b2b_invoice_payment', 'ibm_accounts_receivable'],
        'held_out_dataset': 'ibm_accounts_receivable',
        'mode': 'lodo',
        'currency': 'ALL',
        'feature_schema': SCHEMA_V2_AGNOSTIC,
    },
    {
        'id_label': 'E7-LODO-B2B',
        'experiment_code': 'E7',
        'name': 'E7: Leave-One-Dataset-Out (Train A+B -> Cold Test B2B)',
        'datasets': ['dataset_project', 'ibm_accounts_receivable', 'b2b_invoice_payment'],
        'held_out_dataset': 'b2b_invoice_payment',
        'mode': 'lodo',
        'currency': 'ALL',
        'feature_schema': SCHEMA_V2_AGNOSTIC,
    },
    {
        'id_label': 'E7-LODO-Orig',
        'experiment_code': 'E7',
        'name': 'E7: Leave-One-Dataset-Out (Train B+C -> Cold Test Dataset A)',
        'datasets': ['ibm_accounts_receivable', 'b2b_invoice_payment', 'dataset_project'],
        'held_out_dataset': 'dataset_project',
        'mode': 'lodo',
        'currency': 'ALL',
        'feature_schema': SCHEMA_V2_AGNOSTIC,
    },
    {
        'id_label': 'E8-USD-v2',
        'experiment_code': 'E8',
        'name': 'E8: Advanced Model Comparison (USD v2 Monetary, 35 Features)',
        'datasets': ['dataset_project'],
        'currency': 'USD',
        'feature_schema': SCHEMA_V2_MONETARY,
    },
    {
        'id_label': 'E8-CAD-v2',
        'experiment_code': 'E8',
        'name': 'E8: Advanced Model Comparison (CAD v2 Monetary, 35 Features)',
        'datasets': ['dataset_project'],
        'currency': 'CAD',
        'feature_schema': SCHEMA_V2_MONETARY,
    },
    {
        'id_label': 'E9-USD-NoRel',
        'experiment_code': 'E9',
        'name': 'E9: Feature Ablation (USD v2 Monetary without relationship_days)',
        'datasets': ['dataset_project'],
        'currency': 'USD',
        'feature_schema': SCHEMA_V2_MONETARY,
        'drop_features': ['relationship_days'],
    },
    {
        'id_label': 'E9-USD-30d90d',
        'experiment_code': 'E9',
        'name': 'E9: Window Ablation (USD v2 Keeping Only 30d & 90d Windows)',
        'datasets': ['dataset_project'],
        'currency': 'USD',
        'feature_schema': SCHEMA_V2_MONETARY,
        'keep_windows': [30, 90],
    },
    {
        'id_label': 'E10-Survival-USD',
        'experiment_code': 'E10',
        'name': 'E10: Survival Analysis (Dataset A USD Monetary)',
        'datasets': ['dataset_project'],
        'currency': 'USD',
        'mode': 'survival',
        'feature_schema': SCHEMA_V2_MONETARY,
    },
    {
        'id_label': 'E10-Survival-IBM-B2B',
        'experiment_code': 'E10',
        'name': 'E10: Survival Censoring Verification (IBM & B2B)',
        'datasets': ['ibm_accounts_receivable', 'b2b_invoice_payment'],
        'currency': 'UNKNOWN',
        'mode': 'survival',
        'feature_schema': SCHEMA_V2_AGNOSTIC,
    },
    {
        'id_label': 'E10-Survival-CAD',
        'experiment_code': 'E10',
        'name': 'E10: Survival Analysis (Dataset A CAD Monetary)',
        'datasets': ['dataset_project'],
        'currency': 'CAD',
        'mode': 'survival',
        'feature_schema': SCHEMA_V2_MONETARY,
    },
]


def main():
    t0 = time.perf_counter()
    # Audit all 3 datasets first
    dataset_audits = {}
    harmonized_list = []
    for dk in ('dataset_project', 'ibm_accounts_receivable', 'b2b_invoice_payment'):
        p = resolve_dataset_path(dk)
        loaded = load_harmonized_dataset(dk, p)
        harmonized_list.append(loaded)
        dataset_audits[dk] = {
            'filename': loaded['filename'],
            'sha256': loaded['sha256'],
            'schema_mapping': loaded['schema_mapping'],
            'quality': loaded['quality'],
        }
    overlaps = check_cross_dataset_overlaps(harmonized_list)

    experiments_out = []
    for spec in SUITE_SPECS:
        print(f"Running {spec['id_label']}: {spec['name']} ...", flush=True)
        try:
            res = execute_experiment_spec(
                spec['experiment_code'],
                spec,
                progress=lambda msg: print(f"  [{spec['id_label']}] {msg}", flush=True),
            )
            res.pop('challenger_bundle', None)
            experiments_out.append({
                'id_label': spec['id_label'],
                'name': spec['name'],
                'status': 'completed',
                'config': spec,
                **res,
            })
        except Exception as exc:
            print(f"  FAILED {spec['id_label']}: {exc}", flush=True)
            experiments_out.append({
                'id_label': spec['id_label'],
                'experiment_code': spec['experiment_code'],
                'name': spec['name'],
                'status': 'failed',
                'config': spec,
                'error': str(exc),
                'metrics': {},
                'warnings': [str(exc)],
            })

    out_path = Path(__file__).resolve().parents[2] / 'experiments' / 'multi-dataset' / 'results.json'
    out_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        'generated_at': datetime.now(timezone.utc).isoformat(),
        'seed': 42,
        'total_runtime_seconds': round(time.perf_counter() - t0, 2),
        'algorithms': available_algorithms(),
        'dataset_audits': dataset_audits,
        'cross_dataset_overlaps': overlaps,
        'experiments': experiments_out,
    }
    out_path.write_text(json.dumps(payload, indent=2), encoding='utf-8')
    print(f"Saved full multi-dataset benchmark results to {out_path} in {payload['total_runtime_seconds']}s")


if __name__ == '__main__':
    main()
