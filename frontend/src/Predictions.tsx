import React, { useEffect, useState } from 'react';
import type { RequestFn } from './api';
import { IconPredictions, IconSearch } from './components/Icons';
import {
  Badge,
  Banner,
  Card,
  EmptyState,
  HelpBox,
  MetricCard,
  PageHeader,
  Pagination,
  TermTooltip,
} from './components/ui';
import type { AppMode } from './types';
import ExperimentsWorkbench from './ExperimentsWorkbench';
import ModelRegistry from './ModelRegistry';
import {
  formatLabel,
  formatMoney,
  formatNumber,
  formatPercent,
} from './utils/format';

type Metrics = {
  accuracy: number;
  precision: number;
  recall: number;
  f1: number;
  roc_auc: number;
  brier: number;
  confusion_matrix: number[][];
};

type Regression = {
  mae: number;
  rmse: number;
  median_ae: number;
};

type Model = {
  training_protocol?: string;
  decision_threshold?: number;
  version: number;
  dataset_label: string;
  trained_at: string;
  selected_classifier: string;
  selected_regressor: string;
  selected_calibrated_test: Metrics;
  selected_regression_test: Regression;
  classification: Record<string, { validation: Metrics; test: Metrics }>;
  regression: Record<string, { validation: Regression; test: Regression }>;
  split: {
    validation_start: string;
    test_start: string;
    as_of: string;
    cohort_counts: number[];
    settled_counts: number[];
    excluded_counts: number[];
  };
  interval_coverage: number;
  global_shap: {
    scale: string;
    sample_count: number;
    features: { feature: string; mean_abs_shap: number }[];
  };
  calibration_bins: {
    count: number;
    mean_probability: number;
    observed_fraction: number;
  }[];
  baselines: {
    due_date_regression: Regression;
    always_majority_class: Metrics;
  };
};

type Prediction = {
  risk_flag?: boolean;
  decision_threshold?: number;
  invoice_id: number;
  reference: string;
  customer: string;
  outstanding: number;
  due_date: string;
  issue_time_probability: number;
  late_probability: number;
  observed_overdue: boolean;
  predicted_delay_days: number;
  expected_date: string | null;
  window_start: string | null;
  window_end: string | null;
  collection_method: string;
  recovery_90d: number | null;
  landmark_sample: number | null;
  date_clamped: boolean;
  prior_settled: number;
  priority_score: number;
};

type Result = {
  model_version: number;
  as_of: string;
  generated_at: string;
  data_changed: boolean;
  external_model?: boolean;
  predictions: Prediction[];
};

type Explanation = {
  model_version: number;
  invoice_id: number;
  scale: string;
  base_value: number;
  features: { feature: string; value: number; shap: number }[];
};

type Props = {
  business: { id: number; currency: string };
  mode?: AppMode;
  request: RequestFn;
};

function riskLabel(p: Prediction): { label: string; tone: 'danger' | 'warning' | 'positive' } {
  if (p.observed_overdue || p.late_probability >= 0.65) return { label: 'High risk', tone: 'danger' };
  if (p.late_probability >= 0.35) return { label: 'Medium risk', tone: 'warning' };
  return { label: 'Low risk', tone: 'positive' };
}

function plainExplanation(p: Prediction): string {
  if (p.observed_overdue) return 'Invoice is already past its due date.';
  if (p.prior_settled === 0) return 'New or limited prior settled history; estimate uses invoice terms and baseline risk.';
  if (p.late_probability >= 0.65 || p.predicted_delay_days > 2) {
    return 'This customer has frequently paid previous invoices late.';
  }
  if (p.late_probability >= 0.35) {
    return 'Mixed past payment history indicates moderate delay risk.';
  }
  return 'Customer history indicates mostly on-time or early payments.';
}

export default function Predictions({ business, mode = 'simple', request }: Props) {
  const base = `/business/${business.id}/ml`;
  const [viewMode, setViewMode] = useState<'inference' | 'experiments' | 'registry'>('inference');
  const [model, setModel] = useState<Model | null>(null);
  const [result, setResult] = useState<Result | null>(null);
  const [explanation, setExplanation] = useState<Explanation | null>(null);
  const [showTech, setShowTech] = useState(false);
  const [showAllShap, setShowAllShap] = useState(false);
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState('');
  const [query, setQuery] = useState('');
  const [page, setPage] = useState(0);

  const money = (v: number) => formatMoney(v, business.currency);

  async function run(fn: () => Promise<void>) {
    setBusy(true);
    setError('');
    try {
      await fn();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Request failed');
    } finally {
      setBusy(false);
    }
  }

  async function getPredictions() {
    setExplanation(null);
    setResult(null);
    setPage(0);
    setResult(await request<Result>(`${base}/predictions`));
  }

  useEffect(() => {
    void run(async () => {
      const m = await request<Model | null>(`${base}/model`);
      setModel(m);
      if (m) {
        try {
          setResult(await request<Result>(`${base}/predictions`));
        } catch {
          // Leave result null if predictions cannot be computed (e.g. no open invoices or incompatible deps)
        }
      }
    });
  }, [base]);

  const filtered =
    result?.predictions.filter((p) =>
      `${p.customer} ${p.reference}`.toLowerCase().includes(query.toLowerCase())
    ) ?? [];

  const maxShap = model
    ? Math.max(...model.global_shap.features.map((x) => x.mean_abs_shap), 1e-12)
    : 1;

  return (
    <section className="card-stack">
      <PageHeader
        eyebrow={mode === 'simple' ? 'Financial Intelligence' : 'Predictive Intelligence · Research Mode'}
        title={mode === 'simple' ? 'Payment Predictions' : 'AI Prediction Center & Models'}
        subtitle={
          mode === 'simple'
            ? 'When are my customers likely to pay? Review expected settlement dates and late-payment risk for unpaid invoices.'
            : 'Train business-specific or research models on settled invoices, inspect SHAP explanations, and run multi-dataset benchmarks.'
        }
        actions={
          <>
            {mode === 'research' && (
              <button
                type="button"
                disabled={busy}
                onClick={() =>
                  void run(async () => {
                    setResult(null);
                    setExplanation(null);
                    setModel(await request<Model>(`${base}/train`, 'POST'));
                  })
                }
              >
                {model ? 'Train Business Model (new version)' : 'Train Business Model'}
              </button>
            )}
            <button
              type="button"
              className={mode === 'simple' ? '' : 'secondary'}
              disabled={busy || !model}
              onClick={() => void run(getPredictions)}
            >
              {mode === 'simple' ? 'Refresh predictions' : 'Generate predictions'}
            </button>
          </>
        }
      />

      <HelpBox>
        This page predicts which customers may pay late and estimates when unpaid invoices will be settled, based on historical customer payment patterns.{' '}
        <TermTooltip
          term="Late-payment probability"
          definition="The model's estimated likelihood that a customer will pay after the due date — not a guarantee."
        />
      </HelpBox>

      {mode === 'research' && (
        <div className="subtab-bar" role="tablist" aria-label="AI Predictions views">
          <button
            type="button"
            role="tab"
            aria-selected={viewMode === 'inference'}
            className={`subtab-btn ${viewMode === 'inference' ? 'active' : ''}`}
            onClick={() => setViewMode('inference')}
          >
            Business Inference & SHAP
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={viewMode === 'experiments'}
            className={`subtab-btn ${viewMode === 'experiments' ? 'active' : ''}`}
            onClick={() => setViewMode('experiments')}
          >
            Multi-Dataset Experiments & Survival
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={viewMode === 'registry'}
            className={`subtab-btn ${viewMode === 'registry' ? 'active' : ''}`}
            onClick={() => setViewMode('registry')}
          >
            Champion–Challenger Registry
          </button>
        </div>
      )}

      {mode === 'research' && viewMode === 'experiments' && (
        <ExperimentsWorkbench business={business} request={request} />
      )}

      {mode === 'research' && viewMode === 'registry' && (
        <ModelRegistry business={business} request={request} />
      )}

      {(mode === 'simple' || viewMode === 'inference') && (
      <>
      <Banner tone="neutral">
        Issue-time models predict eventual settlement relative to due date using historical
        information known at issuance. Unpaid invoices are censored, not labelled on time. For
        invoices already overdue, lateness is observed (100%); expired issue-time dates are
        replaced by conditional historical landmark estimates or explicit conservative policy
        assumptions, not guaranteed receipts. Synthetic performance is not evidence of real-world
        accuracy.
      </Banner>

      {busy && (
        <Banner tone="mint" role="status">
          Working… model training or inference may take longer than a standard request.
        </Banner>
      )}

      {error && (
        <Banner tone="danger" role="alert">
          {error}
        </Banner>
      )}

      {!model && !busy && (
        <EmptyState
          icon={<IconPredictions size={20} />}
          title="No trained model available for this business"
          description={
            mode === 'simple'
              ? 'Switch to Research Mode to train a model on your business history or select the synthetic demo business.'
              : 'Select a synthetic demo business or collect sufficient settled invoices across chronological splits, then train a Business Model above.'
          }
        />
      )}

      {model && mode === 'simple' && (
        <div className="controls-row" style={{ justifyContent: 'space-between' }}>
          <small>
            Predictions are probability estimates, not guarantees. Active model: version {model.version} ({model.selected_classifier}).
          </small>
          <button
            type="button"
            className="secondary sm"
            onClick={() => setShowTech((v) => !v)}
          >
            {showTech ? 'Hide technical details' : 'Show technical details'}
          </button>
        </div>
      )}

      {model && (mode === 'research' || showTech) && (
        <>
          <Card
            title={`Model version ${model.version}`}
            subtitle={`${model.dataset_label} · Trained ${new Date(model.trained_at).toLocaleString()}`}
            actions={
              <div className="controls-row">
                <Badge tone="mint">{model.selected_classifier}</Badge>
                <Badge tone="neutral">{model.selected_regressor}</Badge>
                {model.decision_threshold !== undefined && (
                  <Badge tone="neutral">
                    Threshold {model.decision_threshold.toFixed(3)}
                  </Badge>
                )}
              </div>
            }
          >
            <div className="card-stack">
              <div className="metrics-grid">
                <MetricCard
                  label="Accuracy"
                  value={formatPercent(model.selected_calibrated_test.accuracy)}
                  hint="Percentage of correct classifications"
                />
                <MetricCard
                  label="Precision"
                  value={formatPercent(model.selected_calibrated_test.precision)}
                  hint="Correct late-payment alerts"
                />
                <MetricCard
                  label="Recall"
                  value={formatPercent(model.selected_calibrated_test.recall)}
                  hint="Actual late payments detected"
                />
                <MetricCard
                  label="Test F1"
                  value={formatPercent(model.selected_calibrated_test.f1)}
                  tone="mint"
                />
                <MetricCard
                  label="Test ROC-AUC"
                  value={formatNumber(model.selected_calibrated_test.roc_auc)}
                />
                <MetricCard
                  label="Test MAE"
                  value={`${model.selected_regression_test.mae.toFixed(2)} days`}
                  hint="Average timing error in days"
                />
              </div>

              <small>
                Validation starts {model.split.validation_start}; held-out test starts{' '}
                {model.split.test_start}; data as of {model.split.as_of}.
              </small>

              <div className="table-scroll">
                <table>
                  <thead>
                    <tr>
                      <th>Partition</th>
                      <th className="num">Invoice cohort</th>
                      <th className="num">Eligible settled</th>
                      <th className="num">Excluded (unsettled at cutoff)</th>
                    </tr>
                  </thead>
                  <tbody>
                    {['Train', 'Validation', 'Test'].map((s, i) => (
                      <tr key={s}>
                        <td>{s}</td>
                        <td className="num">{model.split.cohort_counts[i]}</td>
                        <td className="num">{model.split.settled_counts[i]}</td>
                        <td className="num">{model.split.excluded_counts[i]}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </Card>

          <Card
            title="Classification comparison"
            subtitle={
              model.training_protocol === 'phase9-chronological'
                ? 'Candidate metrics use uncalibrated probabilities at threshold 0.5. Selection uses validation ROC-AUC then Brier; selected calibration and threshold are evaluated on the held-out test.'
                : 'Candidate metrics use uncalibrated probabilities. Selection uses validation F1, then Brier score. Selected model calibration is evaluated separately on the held-out test.'
            }
          >
            <div className="card-stack">
              <div className="table-scroll">
                <table>
                  <thead>
                    <tr>
                      <th>Algorithm</th>
                      <th className="num">Val F1</th>
                      <th className="num">Test Acc</th>
                      <th className="num">Test Prec</th>
                      <th className="num">Test Rec</th>
                      <th className="num">Test F1</th>
                      <th className="num">Test AUC</th>
                      <th className="num">Test Brier</th>
                      <th className="num">Confusion (TN, FP, FN, TP)</th>
                    </tr>
                  </thead>
                  <tbody>
                    {Object.entries(model.classification).map(([k, v]) => (
                      <tr key={k}>
                        <td>
                          {k}{' '}
                          {k === model.selected_classifier && (
                            <Badge tone="mint">Selected</Badge>
                          )}
                        </td>
                        <td className="num">{formatPercent(v.validation.f1)}</td>
                        <td className="num">{formatPercent(v.test.accuracy)}</td>
                        <td className="num">{formatPercent(v.test.precision)}</td>
                        <td className="num">{formatPercent(v.test.recall)}</td>
                        <td className="num">{formatPercent(v.test.f1)}</td>
                        <td className="num">{formatNumber(v.test.roc_auc)}</td>
                        <td className="num">{formatNumber(v.test.brier)}</td>
                        <td className="num">{v.test.confusion_matrix.flat().join(', ')}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <small>
                Majority-class baseline test F1:{' '}
                {formatPercent(model.baselines.always_majority_class.f1)}. Calibrated selected
                model: accuracy {formatPercent(model.selected_calibrated_test.accuracy)},
                precision {formatPercent(model.selected_calibrated_test.precision)}, recall{' '}
                {formatPercent(model.selected_calibrated_test.recall)}.
              </small>
            </div>
          </Card>

          <div className="split-grid">
            <Card
              title="Delay regression comparison"
              subtitle={`All errors in days. Due-date baseline MAE: ${formatNumber(model.baselines.due_date_regression.mae)}.`}
            >
              <div className="table-scroll">
                <table>
                  <thead>
                    <tr>
                      <th>Algorithm</th>
                      <th className="num">Val MAE</th>
                      <th className="num">Test MAE</th>
                      <th className="num">Test RMSE</th>
                      <th className="num">Median AE</th>
                    </tr>
                  </thead>
                  <tbody>
                    {Object.entries(model.regression).map(([k, v]) => (
                      <tr key={k}>
                        <td>
                          {k}{' '}
                          {k === model.selected_regressor && (
                            <Badge tone="mint">Selected</Badge>
                          )}
                        </td>
                        <td className="num">{formatNumber(v.validation.mae)}</td>
                        <td className="num">{formatNumber(v.test.mae)}</td>
                        <td className="num">{formatNumber(v.test.rmse)}</td>
                        <td className="num">{formatNumber(v.test.median_ae)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>

            <Card
              title="Calibration reliability"
              subtitle="Held-out test · nonempty probability bins"
            >
              <div className="table-scroll">
                <table>
                  <thead>
                    <tr>
                      <th className="num">Mean predicted</th>
                      <th className="num">Observed late</th>
                      <th className="num">Count</th>
                    </tr>
                  </thead>
                  <tbody>
                    {model.calibration_bins.map((b, i) => (
                      <tr key={i}>
                        <td className="num">{formatPercent(b.mean_probability)}</td>
                        <td className="num">{formatPercent(b.observed_fraction)}</td>
                        <td className="num">{b.count}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>
          </div>

          <Card
            title={
              <TermTooltip
                term="Top influential features (SHAP)"
                definition="SHAP explains which input features contributed most to the model's predictions."
              />
            }
            subtitle={`Showing ${showAllShap ? model.global_shap.features.length : Math.min(3, model.global_shap.features.length)} of ${model.global_shap.features.length} features · ${model.global_shap.scale} · Not causal.`}
            actions={
              model.global_shap.features.length > 3 && (
                <button
                  type="button"
                  className="secondary sm"
                  onClick={() => setShowAllShap((v) => !v)}
                >
                  {showAllShap ? 'Show top 3' : `Show all ${model.global_shap.features.length}`}
                </button>
              )
            }
          >
            <div className="shap-list">
              {(showAllShap ? model.global_shap.features : model.global_shap.features.slice(0, 3)).map((f) => (
                <div key={f.feature} className="shap-row">
                  <span className="shap-label">{formatLabel(f.feature)}</span>
                  <div className="shap-track">
                    <div
                      style={{
                        width: `${(100 * f.mean_abs_shap) / maxShap}%`,
                      }}
                    />
                  </div>
                  <span className="shap-value">{formatNumber(f.mean_abs_shap)}</span>
                </div>
              ))}
            </div>
          </Card>
        </>
      )}

      {result && (
        <Card
          title="Collection priority & payment estimates"
          subtitle={`${result.predictions.length} open customer invoices · Model ${result.model_version} · As of ${result.as_of} · Generated ${new Date(result.generated_at).toLocaleString()}`}
        >
          <div className="card-stack">
            {result.external_model ? (
              <Banner tone="warning">
                External training cohort: local invoices differ from the source dataset. Matching
                currency does not establish transfer accuracy. Review feature drift and actual
                settlement outcomes.
              </Banner>
            ) : (
              result.data_changed && (
                <Banner tone="warning">
                  Financial history has changed since training. Consider training a new version;
                  existing predictions use the saved model.
                </Banner>
              )
            )}

            <small>
              Ordered by outstanding exposure × lateness indicator/probability × overdue urgency.
              This is a review heuristic, not a guarantee of collection.
            </small>

            <div className="filter-bar">
              <label className="search-field">
                Search invoice or customer
                <IconSearch size={15} className="search-icon" />
                <input
                  value={query}
                  onChange={(e) => {
                    setQuery(e.target.value);
                    setPage(0);
                  }}
                  placeholder="Filter predictions…"
                />
              </label>
              <small className="tabular">{filtered.length} open receivables</small>
            </div>

            {filtered.length === 0 ? (
              <EmptyState
                icon={<IconPredictions size={18} />}
                title="No matching open customer invoices"
                description="Try clearing your search filter or add open receivables."
              />
            ) : (
              <>
                <div className="table-scroll">
                  <table>
                    <thead>
                      <tr>
                        <th>Customer</th>
                        <th>Invoice</th>
                        <th className="num">Amount</th>
                        <th>Due date</th>
                        <th>Predicted payment date</th>
                        <th className="num">Est. delay</th>
                        <th>Late-payment risk</th>
                        <th>Explanation</th>
                        {(mode === 'research' || showTech) && <th>SHAP</th>}
                      </tr>
                    </thead>
                    <tbody>
                      {filtered.slice(page * 25, page * 25 + 25).map((p) => {
                        const risk = riskLabel(p);
                        const sourceTag =
                          p.collection_method === 'issue_time_model'
                            ? 'ML estimate'
                            : p.collection_method === 'matured_landmark'
                              ? 'Historical fallback'
                              : 'Contractual fallback';
                        return (
                        <tr key={p.invoice_id}>
                          <td>{p.customer}</td>
                          <td>{p.reference}</td>
                          <td className="num">{money(p.outstanding)}</td>
                          <td>{p.due_date}</td>
                          <td>
                            {p.expected_date ?? 'No observed collection'}
                            <br />
                            <small>{sourceTag}</small>
                          </td>
                          <td className="num">
                            {p.predicted_delay_days > 0
                              ? `+${p.predicted_delay_days.toFixed(1)}d`
                              : `${p.predicted_delay_days.toFixed(1)}d`}
                          </td>
                          <td>
                            <Badge tone={risk.tone}>
                              {risk.label} ({formatPercent(p.late_probability)})
                            </Badge>
                          </td>
                          <td className="wrap-cell">{plainExplanation(p)}</td>
                          {(mode === 'research' || showTech) && (
                          <td>
                            <button
                              type="button"
                              className="secondary sm"
                              disabled={busy}
                              onClick={() =>
                                void run(async () =>
                                  setExplanation(
                                    await request<Explanation>(
                                      `${base}/predictions/${p.invoice_id}/explanation`
                                    )
                                  )
                                )
                              }
                            >
                              Explain
                            </button>
                          </td>
                          )}
                        </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>

                <Pagination
                  page={page}
                  totalItems={filtered.length}
                  onPageChange={setPage}
                />
              </>
            )}
          </div>
        </Card>
      )}

      {explanation && (
        <Card
          title={`Invoice explanation · ${
            result?.predictions.find((p) => p.invoice_id === explanation.invoice_id)
              ?.reference ?? ''
          }`}
          subtitle={`Model ${explanation.model_version} · ${explanation.scale}. Baseline: ${formatNumber(explanation.base_value)}. Positive values increase raw late-payment risk; negative values reduce it.`}
          actions={
            <button
              type="button"
              className="secondary sm"
              onClick={() => setExplanation(null)}
            >
              Close explanation
            </button>
          }
        >
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>Feature</th>
                  <th className="num">Feature value</th>
                  <th className="num">SHAP contribution</th>
                </tr>
              </thead>
              <tbody>
                {explanation.features.map((f) => (
                  <tr key={f.feature}>
                    <td>{formatLabel(f.feature)}</td>
                    <td className="num">{formatNumber(f.value)}</td>
                    <td
                      className="num"
                      style={{
                        color: f.shap > 0 ? 'var(--danger)' : 'var(--positive)',
                        fontWeight: 600,
                      }}
                    >
                      {f.shap >= 0 ? '+' : ''}
                      {formatNumber(f.shap)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}
      </>
      )}
    </section>
  );
}
