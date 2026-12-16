"""Explicit Knowledge Representation and Rule-Based Symbolic Reasoning for CashPilot AI.

Operates deterministically on computed operational facts, forecasts, optimization feasibility,
and drift diagnostics—kept strictly distinct from ML probabilistic predictions.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date
from typing import Any

import numpy as np

from .data_science_core import FEATURES
from .optimization_core import Obligation, compare


def evaluate_rules(facts: dict[str, Any]) -> list[dict[str, Any]]:
    """Evaluate explicit symbolic business-risk rules over deterministic facts."""
    rules: list[dict[str, Any]] = []

    actual_cash = facts['actual_cash']
    reserve = facts['reserve']
    expected_min = facts['expected_min_cash']
    stress_min = facts['stress_min_cash']
    expected_gap = facts['expected_funding_gap']
    stress_gap = facts['stress_funding_gap']
    expected_breach_day = facts['expected_first_breach_day']
    overdue_rec = facts['overdue_receivable']
    overdue_rec_count = facts['overdue_receivable_count']
    overdue_pay = facts['overdue_payable']
    overdue_pay_count = facts['overdue_payable_count']
    active_model_version = facts['active_model_version']
    optimization_infeasible = facts['optimization_infeasible']
    opt_funding_gap = facts['optimization_funding_gap']
    flagged_drift = facts['flagged_drift_features']

    # R1: Current cash reserve shortfall
    r1_hit = actual_cash < reserve
    rules.append(
        {
            'rule_id': 'R1_CURRENT_RESERVE_SHORTFALL',
            'name': 'Current Cash Reserve Threshold Rule',
            'category': 'Liquidity Reserve',
            'severity': 'critical' if r1_hit else 'clear',
            'triggered': r1_hit,
            'input_facts': {
                'actual_cash': actual_cash,
                'reserve_threshold': reserve,
            },
            'condition': 'actual_cash < reserve_threshold',
            'conclusion': (
                f'Current cash falls short of reserve by {reserve - actual_cash} minor units.'
                if r1_hit
                else 'Current ledger cash meets or exceeds configured reserve threshold.'
            ),
            'recommended_action': (
                'Prioritize overdue receivables collection and defer discretionary outflows.'
                if r1_hit
                else 'Maintain regular liquidity monitoring.'
            ),
            'evidence': {
                'actual_cash': actual_cash,
                'reserve_threshold': reserve,
                'shortfall': max(0, reserve - actual_cash),
            },
            'trace': f'actual_cash ({actual_cash}) < reserve ({reserve}) -> {"TRIGGERED" if r1_hit else "CLEAR"}',
        }
    )

    # R2: Projected reserve breach
    r2_hit = expected_min < reserve or stress_min < reserve
    rules.append(
        {
            'rule_id': 'R2_PROJECTED_RESERVE_BREACH',
            'name': 'Forward Forecast Reserve Breach Rule',
            'category': 'Forecast Risk',
            'severity': 'warning' if r2_hit else 'clear',
            'triggered': r2_hit,
            'input_facts': {
                'expected_min_cash': expected_min,
                'stress_min_cash': stress_min,
                'reserve_threshold': reserve,
                'expected_first_breach_day': expected_breach_day,
            },
            'condition': 'expected_min_cash < reserve_threshold OR stress_min_cash < reserve_threshold',
            'conclusion': (
                f'Projected cash breaches reserve (expected min {expected_min}, stress min {stress_min}).'
                if r2_hit
                else 'Projected expected and stress trajectories stay above reserve.'
            ),
            'recommended_action': (
                'Run Digital Twin stress tests and schedule supplier deferrals via Optimization.'
                if r2_hit
                else 'No projected reserve breach within the 30-day window.'
            ),
            'evidence': {
                'expected_reserve_gap': max(0, reserve - expected_min),
                'stress_reserve_gap': max(0, reserve - stress_min),
                'expected_first_breach_day': expected_breach_day,
            },
            'trace': f'min(expected={expected_min}, stress={stress_min}) < reserve ({reserve}) -> {"TRIGGERED" if r2_hit else "CLEAR"}',
        }
    )

    # R3: Negative cash / funding shortage
    r3_hit = expected_gap > 0 or stress_gap > 0
    rules.append(
        {
            'rule_id': 'R3_FUNDING_SHORTAGE',
            'name': 'Negative Projected Cash / Funding Shortage Rule',
            'category': 'Solvency & Funding',
            'severity': 'critical' if r3_hit else 'clear',
            'triggered': r3_hit,
            'input_facts': {
                'expected_funding_gap': expected_gap,
                'stress_funding_gap': stress_gap,
            },
            'condition': 'expected_funding_gap > 0 OR stress_funding_gap > 0',
            'conclusion': (
                'Projected cash becomes negative under forecast assumptions, indicating an acute funding shortage.'
                if r3_hit
                else 'Projected cash remains non-negative across expected and stress horizons.'
            ),
            'recommended_action': (
                'Arrange bridge credit, accelerate receivables, or reschedule obligations immediately.'
                if r3_hit
                else 'No negative-cash funding shortage detected.'
            ),
            'evidence': {
                'expected_funding_gap': expected_gap,
                'stress_funding_gap': stress_gap,
            },
            'trace': f'max(expected_gap={expected_gap}, stress_gap={stress_gap}) > 0 -> {"TRIGGERED" if r3_hit else "CLEAR"}',
        }
    )

    # R4: Overdue customer receivables
    r4_hit = overdue_rec > 0
    rules.append(
        {
            'rule_id': 'R4_OVERDUE_RECEIVABLES_REVIEW',
            'name': 'Overdue Customer Receivables Follow-up Rule',
            'category': 'Receivables',
            'severity': 'warning' if r4_hit else 'clear',
            'triggered': r4_hit,
            'input_facts': {
                'overdue_receivable': overdue_rec,
                'overdue_receivable_count': overdue_rec_count,
            },
            'condition': 'overdue_receivable > 0',
            'conclusion': (
                f'{overdue_rec_count} overdue customer invoice(s) total {overdue_rec} minor units requiring collection review.'
                if r4_hit
                else 'No overdue customer invoices remain open.'
            ),
            'recommended_action': (
                'Inspect AI Predictions priority queue and initiate customer follow-up.'
                if r4_hit
                else 'No collection escalation needed.'
            ),
            'evidence': {
                'overdue_receivable': overdue_rec,
                'overdue_receivable_count': overdue_rec_count,
            },
            'trace': f'overdue_receivable ({overdue_rec}) > 0 -> {"TRIGGERED" if r4_hit else "CLEAR"}',
        }
    )

    # R5: Model availability / contractual fallback
    r5_hit = active_model_version is None
    rules.append(
        {
            'rule_id': 'R5_MODEL_CONTRACTUAL_FALLBACK',
            'name': 'Active Model Compatibility & Fallback Rule',
            'category': 'Model Governance',
            'severity': 'warning' if r5_hit else 'clear',
            'triggered': r5_hit,
            'input_facts': {
                'active_model_version': active_model_version,
                'currency': facts['currency'],
            },
            'condition': 'active_model_version IS NULL (inactive or incompatible)',
            'conclusion': (
                'No compatible active ML model; system enforces contractual due-date fallback assumptions.'
                if r5_hit
                else f'Compatible ML model version {active_model_version} is active for {facts["currency"]}.'
            ),
            'recommended_action': (
                'Train a business model or activate a currency-compatible candidate in Model Registry.'
                if r5_hit
                else 'Continue monitoring model calibration and PSI drift.'
            ),
            'evidence': {
                'active_model_version': active_model_version,
                'fallback_active': r5_hit,
            },
            'trace': f'active_model_version ({active_model_version}) is None -> {"TRIGGERED" if r5_hit else "CLEAR"}',
        }
    )

    # R6: Optimization infeasibility safety guard
    rules.append(
        {
            'rule_id': 'R6_OPTIMIZATION_FEASIBILITY_GUARD',
            'name': 'Optimization Schedule Executability Guardrail',
            'category': 'Prescriptive Safety',
            'severity': 'critical' if optimization_infeasible else 'clear',
            'triggered': optimization_infeasible,
            'input_facts': {
                'optimization_infeasible': optimization_infeasible,
                'optimization_funding_gap': opt_funding_gap,
                'eligible_obligations': facts['eligible_obligations'],
            },
            'condition': 'all_schedulers_infeasible == True (mandatory cash deficit)',
            'conclusion': (
                'Mandatory outflows exceed cash + assumed receipts; system prohibits presenting any schedule as executable.'
                if optimization_infeasible
                else 'At least one feasible non-negative supplier payment schedule exists within horizon.'
            ),
            'recommended_action': (
                'Treat optimization trajectory as diagnostic only and address mandatory funding gap.'
                if optimization_infeasible
                else 'Compare FIFO, Greedy, and CBC MILP schedules in Optimization.'
            ),
            'evidence': {
                'optimization_infeasible': optimization_infeasible,
                'optimization_funding_gap': opt_funding_gap,
            },
            'trace': f'optimization_infeasible ({optimization_infeasible}) == True -> {"TRIGGERED" if optimization_infeasible else "CLEAR"}',
        }
    )

    # R7: Feature drift screening rule
    r7_hit = len(flagged_drift) > 0
    rules.append(
        {
            'rule_id': 'R7_FEATURE_DRIFT_REVIEW',
            'name': 'Population Stability Index (PSI) Drift Rule',
            'category': 'Model Monitoring',
            'severity': 'warning' if r7_hit else 'clear',
            'triggered': r7_hit,
            'input_facts': {
                'psi_threshold': 0.25,
                'flagged_features': flagged_drift,
            },
            'condition': 'MAX(feature_psi) >= 0.25',
            'conclusion': (
                f'Feature drift detected on {len(flagged_drift)} feature(s) exceeding PSI 0.25 threshold.'
                if r7_hit
                else 'No monitored features exceed the 0.25 PSI screening threshold.'
            ),
            'recommended_action': (
                'Inspect recent invoice cohorts and re-run chronological ML benchmark before relying on predictions.'
                if r7_hit
                else 'No drift-triggered retraining indicated.'
            ),
            'evidence': {
                'flagged_features': flagged_drift,
                'threshold': 0.25,
            },
            'trace': f'len(flagged_drift={len(flagged_drift)}) > 0 -> {"TRIGGERED" if r7_hit else "CLEAR"}',
        }
    )

    # R8: Overdue supplier payables
    r8_hit = overdue_pay > 0
    rules.append(
        {
            'rule_id': 'R8_OVERDUE_PAYABLES_OBLIGATION',
            'name': 'Overdue Supplier Payables Prioritization Rule',
            'category': 'Payables',
            'severity': 'warning' if r8_hit else 'clear',
            'triggered': r8_hit,
            'input_facts': {
                'overdue_payable': overdue_pay,
                'overdue_payable_count': overdue_pay_count,
            },
            'condition': 'overdue_payable > 0',
            'conclusion': (
                f'{overdue_pay_count} overdue supplier bill(s) total {overdue_pay} minor units.'
                if r8_hit
                else 'No overdue supplier bills remain open.'
            ),
            'recommended_action': (
                'Schedule overdue supplier settlements in Optimization factoring late penalties and priority.'
                if r8_hit
                else 'Supplier obligations are current.'
            ),
            'evidence': {
                'overdue_payable': overdue_pay,
                'overdue_payable_count': overdue_pay_count,
            },
            'trace': f'overdue_payable ({overdue_pay}) > 0 -> {"TRIGGERED" if r8_hit else "CLEAR"}',
        }
    )

    return rules


def build_knowledge_representation(
    b,
    parties,
    invoices,
    entries,
    model_version,
    bundle,
    as_of: date,
) -> dict[str, Any]:
    """Build explicit entity-relationship graph and run symbolic reasoning on live business data."""
    from .forecast_core import build_forecast
    from .maintenance import health

    paid = defaultdict(int)
    inflow = 0
    outflow = 0
    linked_entries = 0
    for e in entries:
        if e.day > as_of:
            continue
        if e.direction == 'inflow':
            inflow += e.amount
        else:
            outflow += e.amount
        if e.invoice_id is not None:
            paid[e.invoice_id] += e.amount
            linked_entries += 1

    actual_cash = b.opening_balance + inflow - outflow
    party_kind = {p.id: p.kind for p in parties}
    party_name = {p.id: p.name for p in parties}

    customers = [p for p in parties if p.kind == 'customer']
    suppliers = [p for p in parties if p.kind == 'supplier']

    open_rec = 0
    overdue_rec = 0
    overdue_rec_count = 0
    open_pay = 0
    overdue_pay = 0
    overdue_pay_count = 0
    settled_inv = 0
    open_inv = 0
    obligations: list[Obligation] = []

    for i in invoices:
        if i.issue_date > as_of:
            continue
        rem = max(0, i.amount - paid[i.id])
        if rem == 0:
            settled_inv += 1
            continue
        open_inv += 1
        kind = party_kind.get(i.party_id, 'customer')
        if kind == 'customer':
            open_rec += rem
            if i.due_date < as_of:
                overdue_rec += rem
                overdue_rec_count += 1
        else:
            open_pay += rem
            if i.due_date < as_of:
                overdue_pay += rem
                overdue_pay_count += 1
            due_day = (i.due_date - as_of).days
            if due_day <= b.horizon:
                obligations.append(
                    Obligation(
                        i.id,
                        i.reference,
                        party_name.get(i.party_id, ''),
                        rem,
                        due_day,
                        next((p.priority for p in suppliers if p.id == i.party_id), 3),
                        i.late_bps,
                        i.discount_bps,
                        (i.discount_deadline - as_of).days
                        if i.discount_deadline
                        else 0,
                    )
                )

    forecast_res = build_forecast(
        b,
        parties,
        invoices,
        entries,
        as_of,
        min(30, b.horizon),
        bundle,
        model_version.id if (bundle and model_version) else None,
    )
    health_res = health(forecast_res)

    # Check optimization feasibility under baseline expected net cash
    net_series = [
        p['operating_inflow'] + p['invoice_inflow'] - p['operating_outflow']
        for p in forecast_res['scenarios']['expected']['points']
    ]
    opt_results = compare(actual_cash, b.reserve, net_series, obligations)
    opt_infeasible = len(obligations) > 0 and not any(
        r.get('feasible') for r in opt_results
    )
    opt_gap = max((r.get('funding_gap', 0) for r in opt_results), default=0)

    # Drift screening check
    flagged_drift: list[dict[str, Any]] = []
    if bundle and model_version:
        from .ml_core import prepare

        prep = prepare(parties, invoices, entries, as_of)
        if bundle.get('schema') == 'issue-time-v2-monetary':
            from .predictions import _business_v2_features
            from .features_v2 import apply_preprocessor
            open_ids = {str(r['id']) for r in prep if r['outstanding'] > 0}
            feats_v2 = _business_v2_features(parties, invoices, entries, as_of, b.currency)
            current = apply_preprocessor(
                bundle['imputer'],
                bundle['scaler'],
                np.array([feats_v2[oid]['x'] for oid in open_ids if oid in feats_v2], dtype=float),
            ) if open_ids else np.empty((0, len(bundle.get('feature_names', []))))
            feat_names = bundle.get('feature_names', [])
        else:
            current = np.array([r['x'] for r in prep if r['outstanding'] > 0])
            feat_names = FEATURES
        ref = np.asarray(bundle.get('drift_reference', bundle['background']))
        if len(current) >= 10 and len(ref) >= 10 and current.shape[1] == ref.shape[1]:
            for idx, fname in enumerate(feat_names):
                edges = np.unique(np.quantile(ref[:, idx], [0.2, 0.4, 0.6, 0.8]))
                bins = np.r_[-np.inf, edges, np.inf]
                a_hist = np.histogram(ref[:, idx], bins)[0] + 0.5
                c_hist = np.histogram(current[:, idx], bins)[0] + 0.5
                a_hist = a_hist / a_hist.sum()
                c_hist = c_hist / c_hist.sum()
                psi = float(np.sum((c_hist - a_hist) * np.log(c_hist / a_hist)))
                if psi >= 0.25:
                    flagged_drift.append({'feature': fname, 'psi': round(psi, 4)})

    expected_w = next(
        (w for w in health_res['early_warnings'] if w['scenario'] == 'expected' and w['horizon'] == 30),
        health_res['early_warnings'][0],
    )
    stress_w = next(
        (w for w in health_res['early_warnings'] if w['scenario'] == 'stress' and w['horizon'] == 30),
        health_res['early_warnings'][-1],
    )

    facts = {
        'business_id': b.id,
        'business_name': b.name,
        'currency': b.currency,
        'as_of': str(as_of),
        'actual_cash': actual_cash,
        'reserve': b.reserve,
        'expected_min_cash': expected_w['minimum_cash'],
        'stress_min_cash': stress_w['minimum_cash'],
        'expected_funding_gap': expected_w['funding_gap'],
        'stress_funding_gap': stress_w['funding_gap'],
        'expected_first_breach_day': expected_w['first_breach_day'],
        'overdue_receivable': overdue_rec,
        'overdue_receivable_count': overdue_rec_count,
        'overdue_payable': overdue_pay,
        'overdue_payable_count': overdue_pay_count,
        'active_model_version': model_version.id if (bundle and model_version) else None,
        'eligible_obligations': len(obligations),
        'optimization_infeasible': opt_infeasible,
        'optimization_funding_gap': opt_gap,
        'flagged_drift_features': flagged_drift,
    }

    rules = evaluate_rules(facts)
    triggered_rules = [r for r in rules if r['triggered']]

    entities = [
        {
            'id': 'Business',
            'label': b.name,
            'type': 'Core Entity',
            'summary': f'ID #{b.id} · {b.currency} · {b.industry} · {b.horizon}d horizon',
        },
        {
            'id': 'Customer',
            'label': f'{len(customers)} Customers',
            'type': 'Counterparty',
            'summary': f'Open receivables {open_rec} minor units ({overdue_rec_count} overdue)',
        },
        {
            'id': 'Supplier',
            'label': f'{len(suppliers)} Suppliers',
            'type': 'Counterparty',
            'summary': f'Open payables {open_pay} minor units ({overdue_pay_count} overdue)',
        },
        {
            'id': 'Invoice',
            'label': f'{open_inv + settled_inv} Invoices',
            'type': 'Financial Document',
            'summary': f'{open_inv} open · {settled_inv} settled',
        },
        {
            'id': 'Transaction',
            'label': f'{len(entries)} Transactions',
            'type': 'Cash Ledger',
            'summary': f'{linked_entries} invoice settlements · {len(entries) - linked_entries} standalone',
        },
        {
            'id': 'CashBalance',
            'label': f'Cash Balance ({b.currency})',
            'type': 'State Variable',
            'summary': f'Actual {actual_cash} minor units (opening {b.opening_balance})',
        },
        {
            'id': 'ReserveThreshold',
            'label': 'Reserve Threshold',
            'type': 'Policy Constraint',
            'summary': f'Target {b.reserve} minor units',
        },
        {
            'id': 'PaymentObligation',
            'label': f'{len(obligations)} Payment Obligations',
            'type': 'Prescriptive Input',
            'summary': f'Supplier bills due within {b.horizon}d horizon',
        },
        {
            'id': 'ActiveMLModel',
            'label': (
                f'Model v{model_version.id}'
                if (bundle and model_version)
                else 'Contractual Fallback'
            ),
            'type': 'AI Predictor',
            'summary': (
                f'{model_version.metrics.get("selected_classifier")} / {model_version.metrics.get("selected_regressor")}'
                if (bundle and model_version)
                else 'No active compatible model'
            ),
        },
        {
            'id': 'Forecast',
            'label': f'{forecast_res["horizon"]}d Cash Forecast',
            'type': 'Projection',
            'summary': f'Expected min {expected_w["minimum_cash"]} · Stress min {stress_w["minimum_cash"]}',
        },
        {
            'id': 'RiskAssessment',
            'label': f'{len(triggered_rules)} / {len(rules)} Rules Triggered',
            'type': 'Symbolic Reasoning',
            'summary': f'Resilience score {health_res["score"]}/100',
        },
        {
            'id': 'PreventiveRecommendation',
            'label': f'{len(health_res["actions"])} Preventive Actions',
            'type': 'Decision Support',
            'summary': health_res['actions'][0]['message'] if health_res['actions'] else 'None',
        },
    ]

    relationships = [
        {'from': 'Business', 'relation': 'HAS_CUSTOMER', 'to': 'Customer', 'detail': f'{len(customers)} entities'},
        {'from': 'Business', 'relation': 'HAS_SUPPLIER', 'to': 'Supplier', 'detail': f'{len(suppliers)} entities'},
        {'from': 'Customer', 'relation': 'OWNS_INVOICE', 'to': 'Invoice', 'detail': f'{open_rec} open receivables'},
        {'from': 'Supplier', 'relation': 'CREATES', 'to': 'PaymentObligation', 'detail': f'{len(obligations)} due in horizon'},
        {'from': 'Invoice', 'relation': 'SETTLED_BY', 'to': 'Transaction', 'detail': f'{linked_entries} cash settlements'},
        {'from': 'Transaction', 'relation': 'UPDATES', 'to': 'CashBalance', 'detail': f'Net inflows - outflows'},
        {'from': 'CashBalance', 'relation': 'GOVERNED_BY', 'to': 'ReserveThreshold', 'detail': 'Soft liquidity floor'},
        {'from': 'Business', 'relation': 'USES_MODEL', 'to': 'ActiveMLModel', 'detail': 'Currency-isolated selection'},
        {'from': 'ActiveMLModel', 'relation': 'FEEDS', 'to': 'Forecast', 'detail': 'Expected collection weights'},
        {'from': 'Forecast', 'relation': 'EVALUATED_BY', 'to': 'RiskAssessment', 'detail': 'Deterministic rule checks'},
        {'from': 'PaymentObligation', 'relation': 'CONSTRAINS', 'to': 'RiskAssessment', 'detail': 'Non-negative cash guard'},
        {'from': 'RiskAssessment', 'relation': 'DERIVES', 'to': 'PreventiveRecommendation', 'detail': 'Actionable trace'},
    ]

    return {
        'as_of': str(as_of),
        'currency': b.currency,
        'distinction_note': 'Symbolic rule-based reasoning applies deterministic threshold and safety rules to computed facts. It is strictly separate from supervised ML probabilities (which estimate late-payment risk at invoice issuance).',
        'facts': facts,
        'entities': entities,
        'relationships': relationships,
        'rules': rules,
        'triggered_count': len(triggered_rules),
        'total_rules': len(rules),
        'resilience_score': health_res['score'],
    }
