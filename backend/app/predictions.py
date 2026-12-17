"""Business-scoped training and inference; only server-generated model bytes are deserialized."""
from collections import OrderedDict
from datetime import date, datetime, timedelta, timezone
import io, math
from threading import Lock
import joblib
import numpy as np
from fastapi import APIRouter, HTTPException
from sqlalchemy import ForeignKey, LargeBinary, JSON, String, DateTime, select
from sqlalchemy.orm import Mapped, mapped_column, defer
from .shared import Base, D, U, Business
from .finance import access, rows, Party, Invoice, Entry
from .ml_core import prepare, train, infer, explain, FEATURES, SCHEMA, InsufficientData, versions, fingerprint
from .features_v2 import SCHEMA_V2_MONETARY, apply_preprocessor, compute_point_in_time_features
from .collection import remaining_profile, profile_dates

SUPPORTED_SCHEMAS = (SCHEMA, SCHEMA_V2_MONETARY)
_MODEL_CACHE: OrderedDict[tuple[int, str], dict] = OrderedDict()
_MODEL_CACHE_LOCK = Lock()
_MAX_CACHED_MODELS = 32
router = APIRouter(prefix='/api/v1/business/{business_id}/ml')
class ModelVersion(Base):
    __tablename__='model_versions'
    id:Mapped[int]=mapped_column(primary_key=True)
    business_id:Mapped[int]=mapped_column(ForeignKey('businesses.id'),index=True)
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True))
    schema_version:Mapped[str]=mapped_column(String(40))
    metrics:Mapped[dict]=mapped_column(JSON)
    artifact:Mapped[bytes]=mapped_column(LargeBinary)

class ActiveModel(Base):
    __tablename__='active_models'
    business_id:Mapped[int]=mapped_column(ForeignKey('businesses.id',ondelete='CASCADE'),primary_key=True)
    model_id:Mapped[int|None]=mapped_column(ForeignKey('model_versions.id'),nullable=True)

def compatible(m, b):
    if m is None or m.business_id != b.id:
        return False
    cur = m.metrics.get('currency', b.currency)
    if cur != b.currency or cur == 'UNKNOWN':
        return False
    return m.schema_version in SUPPORTED_SCHEMAS and m.metrics.get('versions') == versions()


def latest(session, bid):
    b = session.get(Business, bid)
    if not b:
        return None
    pointer = session.get(ActiveModel, bid)
    if pointer:
        if pointer.model_id is None:
            return None
        m = session.scalar(select(ModelVersion).options(defer(ModelVersion.artifact)).where(ModelVersion.id == pointer.model_id))
        return m if compatible(m, b) else None
    # Legacy businesses keep their newest compatible local model; staged external or experimental challengers are never implicitly activated.
    for m in session.scalars(select(ModelVersion).options(defer(ModelVersion.artifact)).where(ModelVersion.business_id == bid).order_by(ModelVersion.id.desc())):
        if not m.metrics.get('external_dataset') and m.metrics.get('role') != 'challenger' and compatible(m, b):
            return m
    return None


def activate_version(session, b, m):
    if not compatible(m, b):
        raise HTTPException(409, 'Model currency, schema or dependencies are incompatible.')
    if m.metrics.get('external_dataset') and not m.metrics.get('validation_gate', {}).get('passed'):
        raise HTTPException(409, 'External candidate did not pass the development baseline gate.')
    pointer = session.get(ActiveModel, b.id)
    if pointer:
        pointer.model_id = m.id
    else:
        session.add(ActiveModel(business_id=b.id, model_id=m.id))


def persist_model(session, b, bundle, meta, activate=False):
    if bundle.get('external_currency', b.currency) != b.currency or meta.get('external_dataset', {}).get('currency', b.currency) != b.currency:
        raise ValueError('External candidate currency mismatch')
    schema_v = bundle.get('schema', SCHEMA)
    meta = {**meta, 'currency': b.currency}
    artifact = io.BytesIO()
    joblib.dump(bundle, artifact, compress=3)
    m = ModelVersion(business_id=b.id, created_at=datetime.now(timezone.utc), schema_version=schema_v, metrics=meta, artifact=artifact.getvalue())
    session.add(m)
    session.flush()
    if activate:
        activate_version(session, b, m)
    session.commit()
    return m


def _eligibility(m, b):
    comp = compatible(m, b)
    gate_ok = True
    if m.metrics.get('external_dataset'):
        gate_ok = bool(m.metrics.get('validation_gate', {}).get('passed'))
    return {'eligible': bool(comp and gate_ok), 'compatible': comp, 'gate_passed': gate_ok}


@router.get('/versions')
def model_versions(business_id: int, user: U, session: D):
    b = access(session, user, business_id)
    active = latest(session, business_id)
    active_id = active.id if active else None
    out = []
    for m in session.scalars(select(ModelVersion).options(defer(ModelVersion.artifact)).where(ModelVersion.business_id == business_id).order_by(ModelVersion.id.desc())):
        elig = _eligibility(m, b)
        role = 'champion' if m.id == active_id else ('challenger' if (m.metrics.get('role') == 'challenger' or m.metrics.get('external_dataset')) else 'legacy')
        out.append({
            'version': m.id,
            'compatible': elig['compatible'],
            'role': role,
            'feature_schema': m.schema_version,
            'training_date': m.created_at.isoformat(),
            'activation_eligibility': elig,
            'rollback_available': bool(active_id is not None and m.id != active_id and elig['eligible']),
            **m.metrics,
        })
    return {'active_version': active_id, 'currency': b.currency, 'versions': out}

@router.post('/versions/{version}/activate')
def select_version(business_id:int,version:int,user:U,session:D):
    b=access(session,user,business_id,True);m=session.scalar(select(ModelVersion).where(ModelVersion.id==version,ModelVersion.business_id==business_id))
    if m is None:raise HTTPException(404,'Model version not found')
    activate_version(session,b,m);session.commit();return view(m)

@router.post('/versions/active/deactivate',status_code=204)
def deactivate_model(business_id:int,user:U,session:D):
    b=access(session,user,business_id,True);pointer=session.get(ActiveModel,b.id)
    if pointer:pointer.model_id=None
    else:session.add(ActiveModel(business_id=b.id,model_id=None))
    session.commit()


def snapshot(session,bid):
    try:return prepare(rows(session,Party,bid),rows(session,Invoice,bid),rows(session,Entry,bid),date.today())
    except ValueError as e:raise HTTPException(422,str(e))
def view(m):return {'version':m.id,**m.metrics}
def load(m):
    if m is None:
        raise HTTPException(409, 'Train a model for this business first.')
    if m.schema_version not in SUPPORTED_SCHEMAS or m.metrics.get('versions') != versions():
        raise HTTPException(409, 'Model dependencies changed; retrain the model.')
    cache_key = (int(m.id), m.created_at.isoformat() if m.created_at else '')
    with _MODEL_CACHE_LOCK:
        cached = _MODEL_CACHE.get(cache_key)
        if cached is not None:
            _MODEL_CACHE.move_to_end(cache_key)
            return cached
    # Database is trusted server storage; no upload endpoint, no user-supplied pickle.
    bundle = joblib.load(io.BytesIO(m.artifact))
    with _MODEL_CACHE_LOCK:
        _MODEL_CACHE[cache_key] = bundle
        _MODEL_CACHE.move_to_end(cache_key)
        while len(_MODEL_CACHE) > _MAX_CACHED_MODELS:
            _MODEL_CACHE.popitem(last=False)
    return bundle


def _business_v2_features(parties, invoices, entries, as_of, currency):
    cust_ids = {p.id for p in parties if p.kind == 'customer'}
    sums: dict[int, int] = {}
    max_day: dict[int, date] = {}
    for e in entries:
        if e.invoice_id is not None and e.direction == 'inflow' and e.day <= as_of:
            sums[e.invoice_id] = sums.get(e.invoice_id, 0) + e.amount
            if e.invoice_id not in max_day or e.day > max_day[e.invoice_id]:
                max_day[e.invoice_id] = e.day
    harmonized = []
    for i in invoices:
        if i.party_id not in cust_ids or i.issue_date > as_of:
            continue
        tot_paid = sums.get(i.id, 0)
        s_date = max_day[i.id] if tot_paid == i.amount and i.id in max_day else None
        delay = (s_date - i.due_date).days if s_date is not None else None
        harmonized.append({
            'dataset_source': 'business_live',
            'source_invoice_id': str(i.id),
            'source_customer_id': str(i.party_id),
            'namespaced_customer_id': f'business_live:{i.party_id}',
            'namespaced_invoice_id': f'business_live:{i.id}',
            'invoice_amount': float(i.amount) / 100.0,
            'currency': currency,
            'currency_known': True,
            'issue_date': i.issue_date,
            'due_date': i.due_date,
            'settlement_date': s_date,
            'payment_terms_days': (i.due_date - i.issue_date).days,
            'signed_payment_delay': delay,
            'late_payment_label': (1 if delay > 0 else 0) if delay is not None else None,
            'settlement_observed': s_date is not None,
            'observation_cutoff': as_of,
            'source_record_hash': str(i.id),
            'validation_status': 'valid',
            'provenance_metadata': {},
            'extra_attrs': {},
        })
    return {
        f['source_invoice_id']: f
        for f in compute_point_in_time_features(harmonized, schema=SCHEMA_V2_MONETARY, as_of=as_of)
    }


def _infer_v2(bundle, parties, invoices, entries, as_of, currency):
    data_v1 = prepare(parties, invoices, entries, as_of)
    active = [r for r in data_v1 if r['outstanding'] > 0]
    if not active:
        return []
    feats_v2 = _business_v2_features(parties, invoices, entries, as_of, currency)
    x_raw = np.asarray([feats_v2[str(r['id'])]['x'] for r in active], dtype=float)
    x_s = apply_preprocessor(bundle['imputer'], bundle['scaler'], x_raw)
    p_base = bundle['classifier'].predict_proba(x_s)[:, 1]
    if bundle.get('calibrator') is not None:
        c = np.clip(p_base, 1e-6, 1.0 - 1e-6)
        p = bundle['calibrator'].predict_proba(np.log(c / (1.0 - c)).reshape(-1, 1))[:, 1]
    else:
        p = p_base
    delays = bundle['regressor'].predict(x_s)
    lo, hi = bundle['residual_bounds']
    out = []
    profile_cache = {}
    for r, prob, d in zip(active, p, delays):
        earliest = max(as_of, r['issue'])
        raw = r['due'] + timedelta(days=int(round(float(np.clip(d, -3650, 3650)))))
        start = max(earliest, r['due'] + timedelta(days=int(math.floor(float(np.clip(d + lo, -3650, 3650))))))
        end = max(start, r['due'] + timedelta(days=int(math.ceil(float(np.clip(d + hi, -3650, 3650))))))
        expected = max(earliest, raw)
        end = max(expected, end)
        start = min(expected, start)
        overdue = r['due'] < as_of
        effective = 1.0 if overdue else float(prob)
        score = r['outstanding'] * effective * (1 + min(90, max(0, (as_of - r['due']).days)) / 30)
        expired = raw <= as_of or end <= as_of
        method = 'issue_time_model'
        recovery = None
        cohort = None
        if expired:
            age = max(0, (as_of - r['issue']).days)
            od = max(0, (as_of - r['due']).days)
            tier = 2 if od >= 90 else 1 if od >= 30 else 0
            key = (age, tier) if r['issue'] <= as_of else (age, tier, r['id'])
            if key not in profile_cache:
                profile_cache[key] = remaining_profile(r, data_v1, as_of)
            profile, method, cohort = profile_cache[key]
            expected_s, start_s, end_s = profile_dates(profile, as_of)
            recovery = sum(profile.values())
        else:
            expected_s, start_s, end_s = map(str, (expected, start, end))
        out.append(dict(
            risk_flag=bool(effective >= bundle.get('decision_threshold', 0.5)),
            decision_threshold=float(bundle.get('decision_threshold', 0.5)),
            collection_method=method,
            recovery_90d=recovery,
            landmark_sample=cohort,
            invoice_id=r['id'],
            reference=r['reference'],
            customer=r['customer'],
            due_date=str(r['due']),
            outstanding=r['outstanding'],
            issue_time_probability=float(prob),
            late_probability=effective,
            observed_overdue=overdue,
            predicted_delay_days=float(d),
            expected_date=expected_s,
            window_start=start_s,
            window_end=end_s,
            date_clamped=False,
            prior_settled=int(r['x'][3]),
            priority_score=float(score),
        ))
    return sorted(out, key=lambda r: (-r['priority_score'], r['invoice_id']))


@router.get('/model')
def model(business_id:int,user:U,session:D):
    access(session,user,business_id);m=latest(session,business_id)
    return view(m) if m else None
@router.post('/train',status_code=201)
def fit(business_id:int,user:U,session:D):
    b=access(session,user,business_id,True);data=snapshot(session,business_id)
    if len(data)>10000:raise HTTPException(422,'MVP training supports up to 10,000 customer invoices per business.')
    try:bundle,meta=train(data,date.today())
    except InsufficientData as e:raise HTTPException(422,str(e))
    meta['dataset_label']='Synthetic demo' if b.industry=='Wholesale (synthetic)' else 'Business-provided history (provenance not independently verified)'
    return view(persist_model(session,b,bundle,meta,activate=True))
@router.get('/predictions')
def predictions(business_id:int,user:U,session:D):
    b=access(session,user,business_id);m=latest(session,business_id);bundle=load(m)
    parties=rows(session,Party,business_id);invoices=rows(session,Invoice,business_id);entries=rows(session,Entry,business_id)
    today=date.today()
    try:data=prepare(parties,invoices,entries,today)
    except ValueError as e:raise HTTPException(422,str(e))
    if bundle.get('schema') == SCHEMA_V2_MONETARY:
        preds = _infer_v2(bundle, parties, invoices, entries, today, b.currency)
    else:
        preds = infer(bundle, data, today)
    return {'model_version':m.id,'as_of':str(today),'generated_at':datetime.now(timezone.utc).isoformat(),'data_changed':fingerprint(data)!=m.metrics.get('data_hash', fingerprint(data)),'dataset_label':m.metrics['dataset_label'],'external_model':bool(m.metrics.get('external_dataset')),'predictions':preds}
@router.get('/predictions/{invoice_id}/explanation')
def explanation(business_id:int,invoice_id:int,user:U,session:D):
    b=access(session,user,business_id);m=latest(session,business_id);bundle=load(m)
    parties=rows(session,Party,business_id);invoices=rows(session,Invoice,business_id);entries=rows(session,Entry,business_id)
    today=date.today()
    try:data=prepare(parties,invoices,entries,today)
    except ValueError as e:raise HTTPException(422,str(e))
    r=next((r for r in data if r['id']==invoice_id and r['outstanding']>0),None)
    if r is None:raise HTTPException(404,'Open customer invoice not found')
    if bundle.get('schema') == SCHEMA_V2_MONETARY:
        import shap as _shap
        from .experiments_core import SoftVotingEnsemble
        feats = _business_v2_features(parties, invoices, entries, today, b.currency)
        x_raw = np.asarray([feats[str(invoice_id)]['x']], dtype=float)
        x_s = apply_preprocessor(bundle['imputer'], bundle['scaler'], x_raw)
        clf = bundle['classifier']; cname = bundle['classification_name']; fnames = bundle['feature_names']

        def _shap_for(model_obj, model_name):
            if 'Logistic' in model_name:
                expl = _shap.LinearExplainer(model_obj, bundle['background']); ev = expl(x_s)
                v = np.asarray(ev.values); bv = np.asarray(ev.base_values)
                return v, bv, 'raw log-odds (standardized)'
            if model_name in ('Random Forest', 'Extra Trees', 'XGBoost', 'LightGBM', 'CatBoost', 'HistGradientBoosting'):
                expl = _shap.TreeExplainer(model_obj); ev = expl(x_s)
                v = np.asarray(ev.values); bv = np.asarray(ev.base_values)
                if v.ndim == 3: v = v[:, :, 1]; bv = bv[:, 1]
                return v, bv, 'tree margin / probability'
            return None

        vals = None; base_v = np.array([0.0]); scale = 'sensitivity estimate'
        try:
            if isinstance(clf, SoftVotingEnsemble):
                member_shaps = []; member_bases = []
                for m_name, m_obj in clf.members:
                    res = _shap_for(m_obj, m_name)
                    if res is not None:
                        member_shaps.append(res[0][0])
                        member_bases.append(float(res[1].reshape(-1)[0]))
                if member_shaps:
                    vals = np.asarray([np.mean(member_shaps, axis=0)])
                    base_v = np.asarray([float(np.mean(member_bases))])
                    scale = 'mean SHAP across ensemble members'
            else:
                res = _shap_for(clf, cname)
                if res is not None:
                    vals, base_v, scale = res
        except Exception:
            vals = None

        if vals is None and clf is not None:
            # Fast single-feature baseline-contrast attribution fallback when tree explainer is unsupported
            bg_mean = np.mean(bundle['background'], axis=0, keepdims=True)
            base_p = float(clf.predict_proba(bg_mean)[0, 1])
            full_p = float(clf.predict_proba(x_s)[0, 1])
            contribs = np.zeros(x_s.shape[1], dtype=float)
            for idx in range(x_s.shape[1]):
                x_alt = x_s.copy(); x_alt[0, idx] = bg_mean[0, idx]
                contribs[idx] = full_p - float(clf.predict_proba(x_alt)[0, 1])
            vals = np.asarray([contribs])
            base_v = np.asarray([base_p])
            scale = 'leave-one-out probability impact'
        return {'model_version': m.id, 'invoice_id': invoice_id, 'scale': scale, 'base_value': float(base_v.reshape(-1)[0]), 'features': sorted([{'feature': k, 'value': float(x), 'shap': float(y)} for k, x, y in zip(fnames, x_raw[0], vals[0])], key=lambda a: -abs(a['shap']))[:15]}
    v,base,scale=explain(bundle,np.array([r['x']]));return {'model_version':m.id,'invoice_id':invoice_id,'scale':scale,'base_value':float(base[0]),'features':sorted([{'feature':k,'value':float(x),'shap':float(y)} for k,x,y in zip(FEATURES,r['x'],v[0])],key=lambda a:-abs(a['shap']))}
