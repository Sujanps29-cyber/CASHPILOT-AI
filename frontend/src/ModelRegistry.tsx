import React, { useState } from 'react';
import type { RequestFn } from './api';
import { IconDownload, IconMaintenance } from './components/Icons';
import {
  Badge,
  Banner,
  Card,
  EmptyState,
  HelpBox,
  MetricCard,
  TermTooltip,
} from './components/ui';
import { formatLabel, formatNumber, formatPercent } from './utils/format';

type Metrics = {
  confusion_matrix?: number[][];
  accuracy: number;
  precision: number;
  recall: number;
  f1: number;
  roc_auc: number;
  brier: number;
};

type Regression = {
  mae: number;
  rmse: number;
  median_ae: number;
};

type Gate = {
  passed: boolean;
  checks: Record<string, boolean>;
  classification: Metrics;
  constant_classifier: Metrics;
  regression: Regression;
  due_date: Regression;
  historical_delay: Regression;
  warning: string;
};

type Dataset = {
  currency: string;
  usable_rows: number;
  settled: number;
  unsettled: number;
  customers: number;
  sha256: string;
  source: string;
  assumptions: string;
};

type Version = {
  version: number;
  compatible: boolean;
  role?: 'champion' | 'challenger' | 'legacy';
  feature_schema?: string;
  training_date?: string;
  activation_eligibility?: { eligible: boolean; compatible: boolean; gate_passed: boolean };
  rollback_available?: boolean;
  dataset_label: string;
  currency?: string;
  selected_classifier: string;
  selected_regressor: string;
  decision_threshold?: number;
  selected_calibrated_test: Metrics;
  selected_regression_test: Regression;
  external_dataset?: Dataset;
  validation_gate?: Gate;
  validation_report?: {
    baseline_regression: Regression;
    historical_delay_baseline: Regression;
    baseline_classifier: Metrics;
    counts: number[];
    selected_classifier?: { ablation: boolean };
    calibration_mode?: string;
  };
};

type Registry = {
  active_version: number | null;
  currency: string;
  versions: Version[];
};

type Props = {
  business: { id: number; currency: string };
  request: RequestFn;
};

export default function ModelRegistry({ business, request }: Props) {
  const [data, setData] = useState<Registry | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  const base = `/business/${business.id}/ml`;

  const refresh = async () => {
    setBusy(true);
    setError('');
    try {
      setData(await request<Registry>(`${base}/versions`));
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Request failed');
    } finally {
      setBusy(false);
    }
  };

  const activate = async (v: Version) => {
    if (
      !window.confirm(
        `Activate version ${v.version} for ${business.currency}? This changes future predictions and forecasts, not the ledger or saved scenarios. External model transfer is not independently validated.`
      )
    ) {
      return;
    }
    setBusy(true);
    setError('');
    try {
      await request(`${base}/versions/${v.version}/activate`, 'POST');
      setData(await request<Registry>(`${base}/versions`));
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Activation failed');
    } finally {
      setBusy(false);
    }
  };

  const deactivate = async () => {
    if (
      !window.confirm(
        'Deactivate the current model and use contractual / conservative forecast assumptions?'
      )
    ) {
      return;
    }
    setBusy(true);
    setError('');
    try {
      await request(`${base}/versions/active/deactivate`, 'POST');
      setData(await request<Registry>(`${base}/versions`));
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Deactivation failed');
    } finally {
      setBusy(false);
    }
  };

  const stageChallenger = async (source: 'business_history' | 'external_research') => {
    setBusy(true);
    setError('');
    try {
      await request(`${base}/train-challenger?source=${source}`, 'POST');
      setData(await request<Registry>(`${base}/versions`));
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Challenger staging failed');
    } finally {
      setBusy(false);
    }
  };

  const download = (v: Version) => {
    const url = URL.createObjectURL(
      new Blob([JSON.stringify(v, null, 2)], { type: 'application/json' })
    );
    const a = document.createElement('a');
    a.href = url;
    a.download = `cashpilot-model-${v.version}-evaluation.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <Card
      title="Model registry and external dataset evaluation"
      subtitle={`Business ${business.id} · ${business.currency}. Stage external candidates via the local administrator CLI; only compatible models passing the development baseline gate can be activated.`}
        actions={
        <div className="controls-row">
          <button type="button" disabled={busy} onClick={() => void refresh()}>
            Refresh model registry
          </button>
          <button
            type="button"
            className="secondary sm"
            disabled={busy}
            onClick={() => void stageChallenger('business_history')}
          >
            Train Business Model (v2)
          </button>
          {(business.currency === 'USD' || business.currency === 'CAD') && (
            <button
              type="button"
              className="secondary sm"
              disabled={busy}
              onClick={() => void stageChallenger('external_research')}
            >
              Train Research Model ({business.currency} v2)
            </button>
          )}
          {data && (
            <button
              type="button"
              className="secondary sm"
              disabled={busy || data.active_version === null}
              onClick={() => void deactivate()}
            >
              Deactivate model / contractual fallback
            </button>
          )}
        </div>
      }
    >
      <div className="card-stack">
        <HelpBox title="Business vs Research models">
          <strong>Train Business Model</strong> uses only your current business&rsquo;s settled
          invoice history. <strong>Train Research Model</strong> trains a candidate model on the
          benchmark {business.currency} research dataset without replacing your currently active
          model (USD v6 / CAD v7 remain active until you manually click Activate).
        </HelpBox>
        <Banner tone="neutral">
          USD/CAD models cannot be used for INR businesses. Currency compatibility is not
          proof of population compatibility. Original invoice export provenance and field
          semantics remain unverified.
        </Banner>

        {busy && (
          <Banner tone="mint" role="status">
            Loading registry…
          </Banner>
        )}
        {error && (
          <Banner tone="danger" role="alert">
            {error}
          </Banner>
        )}

        {data && (
          <>
            <div className="controls-row">
              <Badge tone={data.active_version !== null ? 'mint' : 'neutral'}>
                Active version: {data.active_version ?? 'None'}
              </Badge>
              <small className="tabular">{data.versions.length} stored versions</small>
            </div>

            {!data.versions.length ? (
              <EmptyState
                icon={<IconMaintenance size={18} />}
                title="No models stored for this business"
                description="Train a model in AI Predictions or stage an external candidate using the CLI."
              />
            ) : (
              data.versions.map((v) => {
                const isActive = v.version === data.active_version;
                return (
                  <Card
                    key={v.version}
                    title={`Version ${v.version}`}
                    subtitle={`${v.dataset_label} · ${v.selected_classifier} / ${v.selected_regressor} · Threshold: ${
                      v.decision_threshold === undefined
                        ? 'Default 0.5'
                        : formatNumber(v.decision_threshold)
                    }`}
                    actions={
                      <div className="controls-row">
                        {isActive && <Badge tone="mint">Champion (Active)</Badge>}
                        {!isActive && v.role && (
                          <Badge tone={v.role === 'challenger' ? 'warning' : 'neutral'}>
                            {v.role === 'challenger' ? 'Challenger' : 'Legacy'}
                          </Badge>
                        )}
                        {v.feature_schema && <Badge tone="neutral">{v.feature_schema}</Badge>}
                        <Badge tone={v.compatible ? 'positive' : 'danger'}>
                          {v.compatible ? 'Compatible' : 'Incompatible'}
                        </Badge>
                      </div>
                    }
                  >
                    <div className="card-stack">
                      <div className="metrics-grid">
                        <MetricCard
                          label={
                            <>
                              Accuracy{' '}
                              <TermTooltip
                                term="Accuracy"
                                definition="Share of all test invoices classified correctly (on-time vs late)."
                              />
                            </>
                          }
                          value={formatPercent(v.selected_calibrated_test.accuracy, 2)}
                        />
                        <MetricCard
                          label={
                            <>
                              Precision{' '}
                              <TermTooltip
                                term="Precision"
                                definition="When the model flags an invoice as late, how often it is actually late."
                              />
                            </>
                          }
                          value={formatPercent(v.selected_calibrated_test.precision, 2)}
                        />
                        <MetricCard
                          label={
                            <>
                              Recall{' '}
                              <TermTooltip
                                term="Recall"
                                definition="Out of all truly late invoices, how many the model successfully catches."
                              />
                            </>
                          }
                          value={formatPercent(v.selected_calibrated_test.recall, 2)}
                        />
                        <MetricCard
                          label="F1"
                          value={formatNumber(v.selected_calibrated_test.f1)}
                        />
                        <MetricCard
                          label={
                            <>
                              ROC-AUC{' '}
                              <TermTooltip
                                term="ROC-AUC"
                                definition="Ranking score from 0.5 (coin flip) to 1.0 (perfect) measuring how well the model separates late vs on-time invoices."
                              />
                            </>
                          }
                          value={formatNumber(v.selected_calibrated_test.roc_auc)}
                        />
                        <MetricCard
                          label="Brier"
                          value={formatNumber(v.selected_calibrated_test.brier)}
                        />
                        <MetricCard
                          label={
                            <>
                              MAE (days){' '}
                              <TermTooltip
                                term="MAE"
                                definition="Mean Absolute Error: average error in days between predicted and actual payment date."
                              />
                            </>
                          }
                          value={formatNumber(v.selected_regression_test.mae)}
                        />
                        <MetricCard
                          label="RMSE (days)"
                          value={formatNumber(v.selected_regression_test.rmse)}
                        />
                        <MetricCard
                          label="Median error (days)"
                          value={formatNumber(v.selected_regression_test.median_ae)}
                        />
                      </div>

                      {v.selected_calibrated_test.confusion_matrix && (
                        <small>
                          Confusion matrix (TN, FP / FN, TP):{' '}
                          {v.selected_calibrated_test.confusion_matrix
                            .map((row) => row.join(', '))
                            .join(' / ')}
                        </small>
                      )}

                      {v.external_dataset && (
                        <div className="banner" style={{ flexDirection: 'column', gap: 6 }}>
                          <div>
                            {v.external_dataset.currency} · {v.external_dataset.usable_rows}{' '}
                            invoices · {v.external_dataset.customers} customers ·{' '}
                            {v.external_dataset.settled} settled /{' '}
                            {v.external_dataset.unsettled} unsettled.{' '}
                            {v.external_dataset.source}. {v.external_dataset.assumptions}
                          </div>
                          <div>
                            SHA-256:{' '}
                            <code style={{ overflowWrap: 'anywhere' }}>
                              {v.external_dataset.sha256}
                            </code>
                          </div>
                        </div>
                      )}

                      {v.validation_gate && (
                        <div className="card-stack">
                          <div className="controls-row">
                            <h4>Development baseline gate</h4>
                            <Badge
                              tone={v.validation_gate.passed ? 'positive' : 'danger'}
                            >
                              {v.validation_gate.passed ? 'Passed' : 'Not passed'}
                            </Badge>
                          </div>
                          <small>{v.validation_gate.warning}</small>
                          <div className="controls-row">
                            {Object.entries(v.validation_gate.checks).map(([k, ok]) => (
                              <Badge key={k} tone={ok ? 'positive' : 'danger'}>
                                {formatLabel(k)}: {ok ? 'Pass' : 'Fail'}
                              </Badge>
                            ))}
                          </div>
                          <div className="table-scroll">
                            <table>
                              <thead>
                                <tr>
                                  <th>Development metric</th>
                                  <th className="num">Candidate</th>
                                  <th className="num">Baseline</th>
                                </tr>
                              </thead>
                              <tbody>
                                <tr>
                                  <td>Classifier Brier</td>
                                  <td className="num">
                                    {formatNumber(v.validation_gate.classification.brier)}
                                  </td>
                                  <td className="num">
                                    {formatNumber(
                                      v.validation_gate.constant_classifier.brier
                                    )}
                                  </td>
                                </tr>
                                <tr>
                                  <td>Regressor MAE vs due date</td>
                                  <td className="num">
                                    {formatNumber(v.validation_gate.regression.mae)}
                                  </td>
                                  <td className="num">
                                    {formatNumber(v.validation_gate.due_date.mae)}
                                  </td>
                                </tr>
                                <tr>
                                  <td>Regressor MAE vs history</td>
                                  <td className="num">
                                    {formatNumber(v.validation_gate.regression.mae)}
                                  </td>
                                  <td className="num">
                                    {formatNumber(v.validation_gate.historical_delay.mae)}
                                  </td>
                                </tr>
                              </tbody>
                            </table>
                          </div>
                        </div>
                      )}

                      {v.validation_report && (
                        <small>
                          Held-out due-date MAE{' '}
                          {formatNumber(v.validation_report.baseline_regression.mae)} ·
                          historical MAE{' '}
                          {formatNumber(v.validation_report.historical_delay_baseline.mae)}{' '}
                          days. Train / tune / calibration / test:{' '}
                          {v.validation_report.counts.join(' / ')}. Relationship duration
                          removed:{' '}
                          {v.validation_report.selected_classifier?.ablation ? 'Yes' : 'No'}.{' '}
                          {v.validation_report.calibration_mode}
                        </small>
                      )}

                      {v.validation_report &&
                        v.selected_regression_test.mae >=
                          v.validation_report.historical_delay_baseline.mae && (
                          <Banner tone="warning">
                            Held-out MAE did not improve over the historical-delay baseline. A
                            passing development gate does not establish reliable deployment
                            performance.
                          </Banner>
                        )}

                      <div className="controls-row">
                        <button
                          type="button"
                          className="secondary sm"
                          onClick={() => download(v)}
                        >
                          <IconDownload size={14} />
                          <span>Export evaluation JSON</span>
                        </button>
                        <button
                          type="button"
                          className="sm"
                          disabled={
                            busy ||
                            !v.compatible ||
                            isActive ||
                            Boolean(v.external_dataset && !v.validation_gate?.passed)
                          }
                          onClick={() => void activate(v)}
                        >
                          {isActive
                            ? 'Active version'
                            : 'Activate / roll back to this version'}
                        </button>
                      </div>
                    </div>
                  </Card>
                );
              })
            )}
          </>
        )}
      </div>
    </Card>
  );
}
