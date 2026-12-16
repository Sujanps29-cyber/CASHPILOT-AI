import React, { useEffect, useState } from 'react';
import type { RequestFn } from './api';
import { Badge, Banner, Card, EmptyState, MetricCard } from './components/ui';
import { formatLabel, formatNumber, formatPercent } from './utils/format';

type Props = {
  business: { id: number; currency: string };
  request: RequestFn;
};

function CurvePlotSVG({
  points,
  xKey,
  yKey,
  xLabel,
  yLabel,
  diagonal = false,
  color = 'var(--primary)',
  bandLowKey,
  bandHighKey,
  maxX = 1,
  maxY = 1,
}: {
  points: Record<string, number>[];
  xKey: string;
  yKey: string;
  xLabel: string;
  yLabel: string;
  diagonal?: boolean;
  color?: string;
  bandLowKey?: string;
  bandHighKey?: string;
  maxX?: number;
  maxY?: number;
}) {
  if (!points?.length) return <p>No curve data available.</p>;
  const w = 360;
  const h = 220;
  const padL = 44;
  const padR = 14;
  const padT = 14;
  const padB = 34;
  const plotW = w - padL - padR;
  const plotH = h - padT - padB;
  const sx = (v: number) => padL + (Math.min(maxX, Math.max(0, v)) / maxX) * plotW;
  const sy = (v: number) => padT + (1 - Math.min(maxY, Math.max(0, v)) / maxY) * plotH;

  const linePoints = points.map((p) => `${sx(p[xKey]).toFixed(1)},${sy(p[yKey]).toFixed(1)}`).join(' ');
  const bandPoints =
    bandLowKey && bandHighKey
      ? [
          ...points.map((p) => `${sx(p[xKey]).toFixed(1)},${sy(p[bandHighKey]).toFixed(1)}`),
          ...[...points].reverse().map((p) => `${sx(p[xKey]).toFixed(1)},${sy(p[bandLowKey]).toFixed(1)}`),
        ].join(' ')
      : '';

  return (
    <svg viewBox={`0 0 ${w} ${h}`} className="chart-svg" role="img" aria-label={`${yLabel} vs ${xLabel}`}>
      {[0, 0.5, 1].map((t) => {
        const y = padT + plotH * (1 - t);
        return (
          <g key={t}>
            <line x1={padL} x2={w - padR} y1={y} y2={y} stroke="var(--border)" strokeWidth="1" />
            <text x={padL - 6} y={y + 4} textAnchor="end" fontSize="9.5" fill="var(--text-muted)" className="tabular">
              {(maxY * t).toFixed(maxY === 1 ? 1 : 0)}
            </text>
          </g>
        );
      })}
      {diagonal && (
        <line
          x1={sx(0)}
          y1={sy(0)}
          x2={sx(maxX)}
          y2={sy(maxY)}
          stroke="var(--border-strong)"
          strokeDasharray="4 4"
        />
      )}
      {bandPoints && <polygon points={bandPoints} fill={color} fillOpacity="0.14" />}
      <polyline fill="none" stroke={color} strokeWidth="2.4" points={linePoints} />
      {points.map((p, idx) => (
        <circle key={idx} cx={sx(p[xKey])} cy={sy(p[yKey])} r="2.8" fill={color}>
          <title>{`${xLabel}: ${p[xKey]}, ${yLabel}: ${p[yKey]}`}</title>
        </circle>
      ))}
      <text x={padL + plotW / 2} y={h - 6} textAnchor="middle" fontSize="10" fill="var(--text-secondary)">
        {xLabel}
      </text>
    </svg>
  );
}

export default function ExperimentsWorkbench({ business, request }: Props) {
  const [catalog, setCatalog] = useState<any>(null);
  const [history, setHistory] = useState<any[]>([]);
  const [savedSuite, setSavedSuite] = useState<any>(null);
  const [selectedExp, setSelectedExp] = useState<any>(null);

  const [presetCode, setPresetCode] = useState('E8');
  const [selectedDatasets, setSelectedDatasets] = useState<string[]>(['dataset_project']);
  const [currency, setCurrency] = useState<string>('USD');
  const [schema, setSchema] = useState<string>('issue-time-v2-monetary');
  const [selectedAlgos, setSelectedAlgos] = useState<string[]>([]);
  const [excludeExtreme, setExcludeExtreme] = useState<string>('');
  const [customName, setCustomName] = useState<string>('E8: Advanced Model Comparison (USD v2 Monetary)');

  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  async function refreshAll() {
    const [cat, list] = await Promise.all([
      request<any>('/experiments/catalog'),
      request<any>(`/experiments?business_id=${business.id}`),
    ]);
    setCatalog(cat);
    setHistory(list.experiments || []);
    setSavedSuite(list.saved_benchmark_suite || cat.saved_benchmark_suite || null);
    if (!selectedExp && list.experiments?.length) {
      setSelectedExp(list.experiments[0]);
    }
  }

  useEffect(() => {
    void refreshAll().catch((e) => setError(e instanceof Error ? e.message : 'Failed to load experiments'));
  }, [business.id]);

  // Poll active running/queued experiment
  const activeExpId =
    history.find((e) => e.status === 'queued' || e.status === 'running')?.id ?? null;

  useEffect(() => {
    if (activeExpId === null) return;
    const timer = window.setInterval(() => {
      void request<any>(`/experiments/${activeExpId}`)
        .then((updated) => {
          setHistory((prev) => prev.map((x) => (x.id === updated.id ? updated : x)));
          setSelectedExp((cur: any) => (cur?.id === updated.id ? updated : cur));
          if (updated.status !== 'queued' && updated.status !== 'running') {
            void refreshAll();
          }
        })
        .catch(() => {});
    }, 1800);
    return () => window.clearInterval(timer);
  }, [activeExpId]);

  function applyPreset(code: string) {
    setPresetCode(code);
    const p = catalog?.presets?.find((item: any) => item.code === code);
    if (!p) return;
    setSelectedDatasets(p.datasets || ['dataset_project']);
    setCurrency(p.currency || 'ALL');
    setSchema(p.feature_schema || 'issue-time-v2-currency-agnostic');
    setCustomName(p.name);
  }

  async function runExperiment() {
    setBusy(true);
    setError('');
    try {
      const preset = catalog?.presets?.find((item: any) => item.code === presetCode);
      const body = {
        experiment_code: presetCode,
        name: customName.trim() || presetCode,
        datasets: selectedDatasets,
        currency: currency === 'ALL' ? null : currency,
        feature_schema: schema,
        algorithms: selectedAlgos.length ? selectedAlgos : null,
        held_out_dataset: preset?.held_out_dataset ?? null,
        mode: preset?.mode ?? (presetCode === 'E10' ? 'survival' : presetCode === 'E7' ? 'lodo' : 'standard'),
        exclude_extreme_gt_days: excludeExtreme ? Number(excludeExtreme) : null,
        drop_features: preset?.drop_features ?? null,
        seed: 42,
      };
      const created = await request<any>('/experiments/run', 'POST', body);
      setHistory((prev) => [created, ...prev]);
      setSelectedExp(created);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to launch experiment');
    } finally {
      setBusy(false);
    }
  }

  async function cancelActive(id: number) {
    try {
      const res = await request<any>(`/experiments/${id}/cancel`, 'POST');
      setHistory((prev) => prev.map((x) => (x.id === res.id ? res : x)));
      if (selectedExp?.id === res.id) setSelectedExp(res);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Cancel failed');
    }
  }

  const runningJob = history.find((e) => e.status === 'queued' || e.status === 'running');
  const activeMetrics = selectedExp?.metrics;
  const hasSupervised = Boolean(activeMetrics?.classification_leaderboard);
  const hasSurvival = Boolean(activeMetrics?.survival_by_dataset);

  return (
    <div className="card-stack">
      <Banner tone="neutral">
        <strong>Controlled Research Workbench:</strong> Run reproducible multi-dataset experiments without modifying financial ledgers or overwriting active champion models (USD v6 / CAD v7). Only one background training job executes at a time.
      </Banner>

      {error && (
        <Banner tone="danger" role="alert">
          {error}
        </Banner>
      )}

      {runningJob && (
        <Banner tone="mint" role="status">
          <div className="controls-row" style={{ justifyContent: 'space-between', width: '100%' }}>
            <span>
              <strong>Running #{runningJob.id} ({runningJob.experiment_code}):</strong> {runningJob.progress_message}
            </span>
            <button type="button" className="secondary sm" onClick={() => void cancelActive(runningJob.id)}>
              Cancel job
            </button>
          </div>
        </Banner>
      )}

      <Card
        title="Configure & run multi-dataset experiment"
        subtitle="Select a benchmark preset (E1–E10) or customize datasets, feature schema, and algorithms."
        actions={
          <button type="button" disabled={busy || Boolean(runningJob) || !selectedDatasets.length} onClick={() => void runExperiment()}>
            {runningJob ? 'Experiment running…' : 'Launch experiment'}
          </button>
        }
      >
        <div className="card-stack">
          <div className="form-grid">
            <label>
              Experiment preset
              <select value={presetCode} onChange={(e) => applyPreset(e.target.value)}>
                {(catalog?.presets || []).map((p: any) => (
                  <option key={p.code} value={p.code}>
                    {p.name}
                  </option>
                ))}
                <option value="custom">Custom experiment</option>
              </select>
            </label>

            <label>
              Experiment title
              <input value={customName} onChange={(e) => setCustomName(e.target.value)} />
            </label>

            <label>
              Feature schema
              <select value={schema} onChange={(e) => setSchema(e.target.value)}>
                <option value="issue-time-v1">issue-time-v1 (10 baseline features)</option>
                <option value="issue-time-v2-monetary">issue-time-v2-monetary (35 features, single known currency)</option>
                <option value="issue-time-v2-currency-agnostic">issue-time-v2-currency-agnostic (34 features, cross-dataset safe)</option>
              </select>
            </label>

            <label>
              Currency cohort
              <select value={currency} onChange={(e) => setCurrency(e.target.value)}>
                <option value="USD">USD (isolated)</option>
                <option value="CAD">CAD (isolated)</option>
                <option value="UNKNOWN">UNKNOWN (IBM / B2B)</option>
                <option value="ALL">ALL (currency-agnostic only)</option>
              </select>
            </label>

            <label>
              Extreme-delay exclusion policy
              <select value={excludeExtreme} onChange={(e) => setExcludeExtreme(e.target.value)}>
                <option value="">Retain all valid delays (default)</option>
                <option value="365">Sensitivity check: exclude &gt; 365d</option>
                <option value="180">Sensitivity check: exclude &gt; 180d</option>
              </select>
            </label>
          </div>

          <div className="split-grid">
            <div>
              <small style={{ fontWeight: 600, display: 'block', marginBottom: 6 }}>Datasets</small>
              <div className="checklist-grid">
                {[
                  { key: 'dataset_project', label: 'Dataset A: dataset_project.csv' },
                  { key: 'ibm_accounts_receivable', label: 'Dataset B: IBM Accounts Receivable' },
                  { key: 'b2b_invoice_payment', label: 'Dataset C: B2B Invoice Payment' },
                ].map((d) => {
                  const checked = selectedDatasets.includes(d.key);
                  return (
                    <label key={d.key} className="inline-check">
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={(e) => {
                          if (e.target.checked) setSelectedDatasets((prev) => [...prev, d.key]);
                          else setSelectedDatasets((prev) => prev.filter((x) => x !== d.key));
                        }}
                      />
                      <span>{d.label}</span>
                    </label>
                  );
                })}
              </div>
            </div>

            <div>
              <small style={{ fontWeight: 600, display: 'block', marginBottom: 6 }}>
                Algorithm filter (leave unchecked to benchmark all)
              </small>
              <div className="checklist-grid">
                {(catalog?.algorithms?.classifiers || []).map((alg: string) => {
                  const checked = selectedAlgos.includes(alg);
                  return (
                    <label key={alg} className="inline-check">
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={(e) => {
                          if (e.target.checked) setSelectedAlgos((prev) => [...prev, alg]);
                          else setSelectedAlgos((prev) => prev.filter((x) => x !== alg));
                        }}
                      />
                      <span>{alg}</span>
                    </label>
                  );
                })}
              </div>
            </div>
          </div>
        </div>
      </Card>

      {/* Pre-executed Suite E1-E10 summary */}
      {savedSuite?.experiments && (
        <Card
          title="Multi-dataset benchmark suite (E1–E10)"
          subtitle={`Executed offline on verified datasets (${savedSuite.generated_at}) · Reproducible seed ${savedSuite.seed}`}
        >
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>Code</th>
                  <th>Experiment</th>
                  <th>Schema</th>
                  <th className="num">Train / Test</th>
                  <th>Best Classifier</th>
                  <th className="num">Test AUC</th>
                  <th className="num">Test PR-AUC</th>
                  <th className="num">Test F1</th>
                  <th className="num">Brier</th>
                  <th>Best Regressor</th>
                  <th className="num">Test MAE</th>
                  <th>Inspect</th>
                </tr>
              </thead>
              <tbody>
                {savedSuite.experiments.map((ex: any) => {
                  const m = ex.metrics || {};
                  const clf = m.selected_classification_test;
                  const reg = m.selected_regression_test;
                  return (
                    <tr key={ex.id_label || ex.experiment_code + ex.name}>
                      <td><Badge tone="mint">{ex.experiment_code}</Badge></td>
                      <td className="wrap-cell">{ex.name}</td>
                      <td><code>{ex.feature_schema}</code></td>
                      <td className="num">
                        {ex.partition_summary?.train_count?.toLocaleString() ?? '—'} / {ex.partition_summary?.test_count?.toLocaleString() ?? '—'}
                      </td>
                      <td>{m.selected_classifier ?? (m.survival_by_dataset ? 'Survival (KM/Cox/DT)' : '—')}</td>
                      <td className="num">{clf?.roc_auc != null ? formatNumber(clf.roc_auc) : '—'}</td>
                      <td className="num">{clf?.pr_auc != null ? formatNumber(clf.pr_auc) : '—'}</td>
                      <td className="num">{clf?.f1 != null ? formatPercent(clf.f1) : '—'}</td>
                      <td className="num">{clf?.brier != null ? formatNumber(clf.brier) : '—'}</td>
                      <td>{m.selected_regressor ?? '—'}</td>
                      <td className="num">{reg?.mae != null ? `${reg.mae.toFixed(2)}d` : '—'}</td>
                      <td>
                        <button
                          type="button"
                          className="secondary sm"
                          onClick={() => setSelectedExp(ex)}
                        >
                          View
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      {/* Persisted interactive experiment history */}
      <Card title="Persisted experiment runs" subtitle="Stored in database across page reloads">
        {!history.length ? (
          <EmptyState
            title="No interactive experiments run yet"
            description="Launch an experiment above or inspect one of the precomputed E1–E10 benchmark runs."
          />
        ) : (
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>ID</th>
                  <th>Code</th>
                  <th>Name</th>
                  <th>Status</th>
                  <th>Schema</th>
                  <th className="num">Test AUC</th>
                  <th className="num">Test MAE</th>
                  <th>Inspect</th>
                </tr>
              </thead>
              <tbody>
                {history.map((ex) => (
                  <tr key={ex.id}>
                    <td className="num">#{ex.id}</td>
                    <td><Badge tone="neutral">{ex.experiment_code}</Badge></td>
                    <td className="wrap-cell">{ex.name}</td>
                    <td>
                      <Badge
                        tone={
                          ex.status === 'completed'
                            ? 'positive'
                            : ex.status === 'failed'
                              ? 'danger'
                              : 'warning'
                        }
                      >
                        {ex.status}
                      </Badge>
                    </td>
                    <td><code>{ex.feature_schema}</code></td>
                    <td className="num">
                      {ex.metrics?.selected_classification_test?.roc_auc != null
                        ? formatNumber(ex.metrics.selected_classification_test.roc_auc)
                        : '—'}
                    </td>
                    <td className="num">
                      {ex.metrics?.selected_regression_test?.mae != null
                        ? `${ex.metrics.selected_regression_test.mae.toFixed(2)}d`
                        : '—'}
                    </td>
                    <td>
                      <button type="button" className="secondary sm" onClick={() => setSelectedExp(ex)}>
                        View details
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {/* Detailed Selected Experiment Inspection */}
      {selectedExp && hasSupervised && (
        <>
          <Card
            title={`Experiment report · ${selectedExp.name}`}
            subtitle={`Schema ${selectedExp.feature_schema} (${selectedExp.feature_count} features) · Winner: ${activeMetrics.selected_classifier} / ${activeMetrics.selected_regressor} · Threshold ${activeMetrics.decision_threshold}`}
          >
            <div className="card-stack">
              {selectedExp.warnings?.length > 0 && (
                <Banner tone="warning">
                  {selectedExp.warnings.join(' ')}
                </Banner>
              )}

              <div className="metrics-grid">
                <MetricCard
                  label="Test ROC-AUC"
                  value={formatNumber(activeMetrics.selected_classification_test.roc_auc)}
                  tone="mint"
                  hint={
                    activeMetrics.selected_classification_test.roc_auc_ci95
                      ? `95% CI [${activeMetrics.selected_classification_test.roc_auc_ci95.ci95_low}, ${activeMetrics.selected_classification_test.roc_auc_ci95.ci95_high}]`
                      : undefined
                  }
                />
                <MetricCard
                  label="Test PR-AUC"
                  value={formatNumber(activeMetrics.selected_classification_test.pr_auc)}
                  hint={`Precision ${formatPercent(activeMetrics.selected_classification_test.precision)} / Recall ${formatPercent(activeMetrics.selected_classification_test.recall)}`}
                />
                <MetricCard
                  label="Test F1 / Brier"
                  value={`${formatPercent(activeMetrics.selected_classification_test.f1)} / ${formatNumber(activeMetrics.selected_classification_test.brier)}`}
                  hint={`Log loss ${formatNumber(activeMetrics.selected_classification_test.log_loss)}`}
                />
                <MetricCard
                  label="Test MAE"
                  value={`${activeMetrics.selected_regression_test.mae.toFixed(2)}d`}
                  hint={`Due-date impr: ${activeMetrics.selected_regression_test.improvement_vs_due_date_pct ?? 0}% · Hist mean impr: ${activeMetrics.selected_regression_test.improvement_vs_hist_mean_pct ?? 0}%`}
                />
                <MetricCard
                  label="Test RMSE / Median AE"
                  value={`${activeMetrics.selected_regression_test.rmse.toFixed(2)}d / ${activeMetrics.selected_regression_test.median_ae.toFixed(2)}d`}
                  hint={`R²: ${activeMetrics.selected_regression_test.r2 ?? '—'}`}
                />
                <MetricCard
                  label="80% Interval coverage"
                  value={formatPercent(activeMetrics.selected_regression_test.split_conformal_coverage)}
                  hint={`Bounds [${activeMetrics.selected_regression_test.residual_bounds_80pct?.join(', ')}]d`}
                />
              </div>

              <div className="table-scroll">
                <table>
                  <thead>
                    <tr>
                      <th>Classifier</th>
                      <th className="num">Val AUC</th>
                      <th className="num">Val Brier</th>
                      <th className="num">Test Acc</th>
                      <th className="num">Test Prec</th>
                      <th className="num">Test Rec</th>
                      <th className="num">Test F1</th>
                      <th className="num">Test AUC</th>
                      <th className="num">Test PR-AUC</th>
                      <th className="num">Time (s)</th>
                    </tr>
                  </thead>
                  <tbody>
                    {activeMetrics.classification_leaderboard.map((row: any) => (
                      <tr key={row.algorithm}>
                        <td>
                          {row.algorithm}{' '}
                          {row.algorithm === activeMetrics.selected_classifier && <Badge tone="mint">Selected</Badge>}
                        </td>
                        <td className="num">{row.validation?.roc_auc != null ? formatNumber(row.validation.roc_auc) : '—'}</td>
                        <td className="num">{row.validation?.brier != null ? formatNumber(row.validation.brier) : '—'}</td>
                        <td className="num">{row.test_uncalibrated ? formatPercent(row.test_uncalibrated.accuracy) : '—'}</td>
                        <td className="num">{row.test_uncalibrated ? formatPercent(row.test_uncalibrated.precision) : '—'}</td>
                        <td className="num">{row.test_uncalibrated ? formatPercent(row.test_uncalibrated.recall) : '—'}</td>
                        <td className="num">{row.test_uncalibrated ? formatPercent(row.test_uncalibrated.f1) : '—'}</td>
                        <td className="num">{row.test_uncalibrated?.roc_auc != null ? formatNumber(row.test_uncalibrated.roc_auc) : '—'}</td>
                        <td className="num">{row.test_uncalibrated?.pr_auc != null ? formatNumber(row.test_uncalibrated.pr_auc) : '—'}</td>
                        <td className="num">{row.train_seconds}s</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <div className="table-scroll">
                <table>
                  <thead>
                    <tr>
                      <th>Regressor</th>
                      <th className="num">Val MAE</th>
                      <th className="num">Test MAE</th>
                      <th className="num">Test RMSE</th>
                      <th className="num">Median AE</th>
                      <th className="num">P90 AE</th>
                      <th className="num">R²</th>
                      <th className="num">vs Due Date</th>
                      <th className="num">vs Hist Mean</th>
                      <th className="num">Time (s)</th>
                    </tr>
                  </thead>
                  <tbody>
                    {activeMetrics.regression_leaderboard.map((row: any) => (
                      <tr key={row.algorithm}>
                        <td>
                          {row.algorithm}{' '}
                          {row.algorithm === activeMetrics.selected_regressor && <Badge tone="mint">Selected</Badge>}
                        </td>
                        <td className="num">{row.validation?.mae?.toFixed(3) ?? '—'}</td>
                        <td className="num">{row.test?.mae?.toFixed(3) ?? '—'}</td>
                        <td className="num">{row.test?.rmse?.toFixed(3) ?? '—'}</td>
                        <td className="num">{row.test?.median_ae?.toFixed(3) ?? '—'}</td>
                        <td className="num">{row.test?.p90_ae?.toFixed(2) ?? '—'}</td>
                        <td className="num">{row.test?.r2 ?? '—'}</td>
                        <td className="num">{row.test?.improvement_vs_due_date_pct ?? 0}%</td>
                        <td className="num">{row.test?.improvement_vs_hist_mean_pct ?? 0}%</td>
                        <td className="num">{row.train_seconds}s</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </Card>

          <div className="split-grid">
            <Card title="ROC curve (calibrated test)">
              <CurvePlotSVG
                points={activeMetrics.selected_classification_test.roc_curve || []}
                xKey="fpr"
                yKey="tpr"
                xLabel="False Positive Rate"
                yLabel="True Positive Rate"
                diagonal
              />
            </Card>
            <Card title="Precision-Recall curve (calibrated test)">
              <CurvePlotSVG
                points={activeMetrics.selected_classification_test.pr_curve || []}
                xKey="recall"
                yKey="precision"
                xLabel="Recall"
                yLabel="Precision"
                color="var(--secondary)"
              />
            </Card>
          </div>

          <div className="split-grid">
            <Card title="Calibration reliability curve">
              <CurvePlotSVG
                points={activeMetrics.selected_classification_test.calibration_curve || []}
                xKey="mean_probability"
                yKey="observed_fraction"
                xLabel="Mean predicted probability"
                yLabel="Observed late fraction"
                diagonal
              />
            </Card>
            <Card title="Confusion matrix & baselines (held-out test)">
              <div className="card-stack">
                <div className="table-scroll">
                  <table>
                    <thead>
                      <tr>
                        <th>Matrix</th>
                        <th className="num">Pred On-Time</th>
                        <th className="num">Pred Late</th>
                      </tr>
                    </thead>
                    <tbody>
                      <tr>
                        <td>Actual On-Time</td>
                        <td className="num">{activeMetrics.selected_classification_test.confusion_matrix[0][0]} (TN)</td>
                        <td className="num">{activeMetrics.selected_classification_test.confusion_matrix[0][1]} (FP)</td>
                      </tr>
                      <tr>
                        <td>Actual Late</td>
                        <td className="num">{activeMetrics.selected_classification_test.confusion_matrix[1][0]} (FN)</td>
                        <td className="num">{activeMetrics.selected_classification_test.confusion_matrix[1][1]} (TP)</td>
                      </tr>
                    </tbody>
                  </table>
                </div>
                <small>
                  Baselines: Due-date MAE {activeMetrics.baselines.regression.contractual_due_date.mae.toFixed(3)}d ·
                  Customer mean MAE {activeMetrics.baselines.regression.historical_customer_mean.mae.toFixed(3)}d ·
                  Customer median MAE {activeMetrics.baselines.regression.historical_customer_median.mae.toFixed(3)}d.
                </small>
              </div>
            </Card>
          </div>

          {activeMetrics.shap_summary?.features?.length > 0 && (
            <Card title="Global SHAP importance (experimental model)" subtitle={activeMetrics.shap_summary.scale}>
              <div className="shap-list">
                {activeMetrics.shap_summary.features.map((f: any) => {
                  const top = Math.max(activeMetrics.shap_summary.features[0]?.mean_abs_shap || 1e-6, 1e-6);
                  return (
                    <div key={f.feature} className="shap-row">
                      <span className="shap-label">{formatLabel(f.feature)}</span>
                      <div className="shap-track">
                        <div style={{ width: `${(100 * f.mean_abs_shap) / top}%` }} />
                      </div>
                      <span className="shap-value">{f.mean_abs_shap.toFixed(4)}</span>
                    </div>
                  );
                })}
              </div>
            </Card>
          )}

          {activeMetrics.subgroups && (
            <Card title="Subgroup & slice generalization metrics" subtitle="Unseen customers, sparse history, payment terms, currencies, and temporal stability">
              <div className="table-scroll">
                <table>
                  <thead>
                    <tr>
                      <th>Subgroup slice</th>
                      <th className="num">Count</th>
                      <th className="num">Late %</th>
                      <th className="num">ROC-AUC</th>
                      <th className="num">PR-AUC</th>
                      <th className="num">F1</th>
                      <th className="num">MAE (d)</th>
                      <th className="num">RMSE (d)</th>
                    </tr>
                  </thead>
                  <tbody>
                    {Object.entries(activeMetrics.subgroups).map(([k, v]: [string, any]) => (
                      <tr key={k}>
                        <td><code>{k}</code></td>
                        <td className="num">{v.classification.count}</td>
                        <td className="num">{formatPercent(v.classification.positive_rate)}</td>
                        <td className="num">{v.classification.roc_auc != null ? formatNumber(v.classification.roc_auc) : '—'}</td>
                        <td className="num">{v.classification.pr_auc != null ? formatNumber(v.classification.pr_auc) : '—'}</td>
                        <td className="num">{formatPercent(v.classification.f1)}</td>
                        <td className="num">{v.regression.mae.toFixed(2)}</td>
                        <td className="num">{v.regression.rmse.toFixed(2)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>
          )}
        </>
      )}

      {/* Experimental Survival Analysis Display */}
      {selectedExp && hasSurvival && (
        <Card
          title="Experimental survival analysis (time-to-payment)"
          subtitle="Right-censored Kaplan-Meier, Cox Proportional Hazards, and Discrete-Time survival models"
          actions={<Badge tone="warning">Experimental · Not in Production</Badge>}
        >
          <div className="card-stack">
            {Object.entries(activeMetrics.survival_by_dataset).map(([dsKey, sv]: [string, any]) => (
              <div key={dsKey} className="card-stack">
                <h4>{sv.dataset_label || dsKey}</h4>
                {sv.status === 'BLOCKED' ? (
                  <Banner tone="warning">
                    <strong>Survival Blocked:</strong> {sv.reason}
                  </Banner>
                ) : (
                  <>
                    <div className="metrics-grid">
                      <MetricCard label="P(paid <= 7d)" value={formatPercent(sv.kaplan_meier.prob_paid_within_7d)} />
                      <MetricCard label="P(paid <= 14d)" value={formatPercent(sv.kaplan_meier.prob_paid_within_14d)} />
                      <MetricCard label="P(paid <= 30d)" value={formatPercent(sv.kaplan_meier.prob_paid_within_30d)} tone="mint" />
                      <MetricCard label="KM median days" value={`${sv.kaplan_meier.median_days_to_payment ?? '—'}d`} hint={`Censored: ${sv.censoring_stats.censoring_rate_pct}%`} />
                      <MetricCard label="Cox PH C-index" value={sv.cox_ph?.test_c_index != null ? formatNumber(sv.cox_ph.test_c_index) : '—'} />
                      <MetricCard label="Discrete survival C-index" value={sv.discrete_time_survival?.test_c_index != null ? formatNumber(sv.discrete_time_survival.test_c_index) : '—'} />
                    </div>
                    <CurvePlotSVG
                      points={sv.kaplan_meier.curve}
                      xKey="day"
                      yKey="paid_probability"
                      xLabel="Days since invoice issue"
                      yLabel="Cumulative payment probability"
                      bandLowKey="ci_low_paid"
                      bandHighKey="ci_high_paid"
                      maxX={120}
                      maxY={1}
                    />
                  </>
                )}
              </div>
            ))}
          </div>
        </Card>
      )}
    </div>
  );
}
