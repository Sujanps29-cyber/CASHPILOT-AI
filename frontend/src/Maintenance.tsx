import React, { useState } from 'react';
import ModelRegistry from './ModelRegistry';
import type { RequestFn } from './api';
import { IconDownload } from './components/Icons';
import {
  Badge,
  Banner,
  Card,
  HelpBox,
  MetricCard,
  PageHeader,
  TermTooltip,
} from './components/ui';
import { formatLabel, formatMoney, formatNumber } from './utils/format';

type Props = {
  business: { id: number; currency: string };
  request: RequestFn;
};

type Warning = {
  scenario: string;
  horizon: number;
  minimum_cash: number;
  reserve_gap: number;
  funding_gap: number;
  first_breach_day: number | null;
};

type Health = {
  score: number;
  score_label: string;
  components: Record<string, number>;
  early_warnings: Warning[];
  actions: { priority: string; message: string; amount: number }[];
  drift: {
    status: string;
    warning?: string;
    features?: { feature: string; psi: number; flag: boolean }[];
  };
  warnings: string[];
  as_of: string;
  dataset_label: string;
};

type Score = {
  f1: number;
  roc_auc: number;
  brier: number;
  recall: number;
  precision: number;
  accuracy: number;
};

type Candidate = {
  name: string;
  params: Record<string, number>;
  ablation: boolean;
  validation_auc: number;
  validation_brier: number;
};

type Bench = {
  dataset_label: string;
  counts: number[];
  excluded: number;
  cutoffs: string[];
  selected_classifier: Candidate;
  selected_regressor: { name: string; validation_mae: number };
  threshold: number;
  calibration_mode: string;
  test: Score;
  uncalibrated_test: Score;
  baseline_classifier: Score;
  regression_test: { mae: number };
  baseline_regression: { mae: number };
  historical_delay_baseline: { mae: number };
  classification_candidates: Candidate[];
  walk_forward: {
    start: string;
    end: string;
    train: number;
    test: number;
    auc: number;
  }[];
  limitations: string;
};

export default function Maintenance({ business, request }: Props) {
  const [health, setHealth] = useState<Health | null>(null);
  const [bench, setBench] = useState<Bench | null>(null);
  const [knowledge, setKnowledge] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  const base = `/business/${business.id}/maintenance`;
  const money = (v: number) => formatMoney(v, business.currency);

  async function run(kind: 'health' | 'benchmark' | 'knowledge') {
    setBusy(true);
    setError('');
    try {
      if (kind === 'health') setHealth(await request<Health>(base));
      else if (kind === 'benchmark') setBench(await request<Bench>(`${base}/benchmark`, 'POST'));
      else setKnowledge(await request<any>(`/business/${business.id}/review/knowledge`));
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Request failed');
    } finally {
      setBusy(false);
    }
  }

  async function activate() {
    if (
      !window.confirm(
        'Train a new tuned model version and make it active for predictions and forecasts? Previous versions remain stored. Synthetic validation does not establish real-world reliability.'
      )
    ) {
      return;
    }
    setBusy(true);
    setError('');
    setNotice('');
    try {
      const result = await request<{ version: number }>(
        `${base}/train-candidate`,
        'POST'
      );
      setNotice(
        `Tuned model version ${result.version} is active. Reassess health and open AI Predictions to inspect it.`
      );
      setHealth(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Request failed');
    } finally {
      setBusy(false);
    }
  }

  function download() {
    const url = URL.createObjectURL(
      new Blob([JSON.stringify({ health, benchmark: bench }, null, 2)], {
        type: 'application/json',
      })
    );
    const a = document.createElement('a');
    a.href = url;
    a.download = 'cashpilot-maintenance.json';
    a.click();
    URL.revokeObjectURL(url);
  }

  return (
    <section className="card-stack">
      <PageHeader
        eyebrow="System & Model Governance"
        title="Predictive financial maintenance"
        subtitle="Review projected reserve breaches, preventive actions, feature drift, validation benchmarks, and the model version registry."
        actions={
          <button
            type="button"
            className="secondary sm"
            disabled={!health && !bench}
            onClick={download}
          >
            <IconDownload size={14} />
            <span>Export JSON</span>
          </button>
        }
      />

      <HelpBox title="What does this do?">
        Acts like a health checkup for both business cash and AI models: evaluates reserve risks,
        runs 8 symbolic business rules (R1–R8), checks for{' '}
        <TermTooltip
          term="Feature drift (PSI)"
          definition="Population Stability Index checks whether new invoices look statistically different from the historical data used to train the AI model."
        />
        , and lets you inspect or switch stored model versions safely.
      </HelpBox>

      <Card>
        <div className="controls-row">
          <button type="button" disabled={busy} onClick={() => void run('health')}>
            Assess financial health
          </button>
          <button type="button" disabled={busy} onClick={() => void run('knowledge')}>
            Run knowledge & rule reasoning
          </button>
          <button type="button" disabled={busy} onClick={() => void run('benchmark')}>
            Run ML validation benchmark
          </button>
          <button
            type="button"
            className="secondary"
            disabled={busy || !bench}
            onClick={() => void activate()}
          >
            Train and activate tuned model
          </button>
        </div>
      </Card>

      {busy && (
        <Banner tone="mint" role="status">
          Calculating results…
        </Banner>
      )}
      {notice && (
        <Banner tone="positive" role="status">
          {notice}
        </Banner>
      )}
      {error && (
        <Banner tone="danger" role="alert">
          {error}
        </Banner>
      )}

      {health && (
        <>
          <Card
            title="Liquidity resilience"
            subtitle={`${health.dataset_label} · ${health.as_of}`}
          >
            <div className="metrics-grid">
              <article className="metric-card tone-mint">
                <div className="metric-label">{health.score_label}</div>
                <div className="metric-value">{health.score}/100</div>
                <progress
                  className="cp-progress"
                  aria-label="Liquidity resilience score"
                  value={health.score}
                  max={100}
                />
              </article>
              {Object.entries(health.components).map(([k, v]) => (
                <MetricCard
                  key={k}
                  label={formatLabel(k)}
                  value={String(v)}
                />
              ))}
            </div>
          </Card>

          <Card title="Early warnings & preventive actions">
            <div className="card-stack">
              <div className="table-scroll">
                <table>
                  <thead>
                    <tr>
                      <th scope="col">Scenario</th>
                      <th scope="col" className="num">
                        Horizon
                      </th>
                      <th scope="col" className="num">
                        Minimum cash
                      </th>
                      <th scope="col" className="num">
                        Reserve gap
                      </th>
                      <th scope="col" className="num">
                        Funding gap
                      </th>
                      <th scope="col">First reserve breach</th>
                    </tr>
                  </thead>
                  <tbody>
                    {health.early_warnings.map((w) => (
                      <tr key={w.scenario + w.horizon}>
                        <td>{w.scenario}</td>
                        <td className="num">{w.horizon} days</td>
                        <td className="num">{money(w.minimum_cash)}</td>
                        <td className="num">{money(w.reserve_gap)}</td>
                        <td className="num">{money(w.funding_gap)}</td>
                        <td>
                          {w.first_breach_day === null ? (
                            <Badge tone="positive">None</Badge>
                          ) : (
                            <Badge tone="warning">Day {w.first_breach_day}</Badge>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <h4>Preventive actions</h4>
              <div className="card-stack">
                {health.actions.map((a, i) => (
                  <Banner key={i} tone="neutral">
                    <strong>{a.priority}:</strong> {a.message}{' '}
                    {a.amount > 0 ? money(a.amount) : ''}
                  </Banner>
                ))}
                {health.warnings.map((w) => (
                  <Banner key={w} tone="warning">
                    {w}
                  </Banner>
                ))}
              </div>
            </div>
          </Card>

          <Card
            title="Feature drift screening"
            subtitle={`${health.drift.status}${health.drift.warning ? ` · ${health.drift.warning}` : ''}`}
          >
            {health.drift.features && (
              <div className="table-scroll">
                <table>
                  <thead>
                    <tr>
                      <th scope="col">Feature</th>
                      <th scope="col" className="num">
                        PSI
                      </th>
                      <th scope="col">Review</th>
                    </tr>
                  </thead>
                  <tbody>
                    {health.drift.features.map((f) => (
                      <tr key={f.feature}>
                        <td>{f.feature}</td>
                        <td className="num">{formatNumber(f.psi)}</td>
                        <td>
                          <Badge tone={f.flag ? 'warning' : 'positive'}>
                            {f.flag ? 'Investigate' : 'Below screening threshold'}
                          </Badge>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Card>
        </>
      )}

      {bench && (
        <Card
          title="Chronological model evaluation"
          subtitle={`${bench.dataset_label} · ${bench.limitations}`}
        >
          <div className="card-stack">
            <small>
              Train / tune / calibration / test: {bench.counts.join(' / ')}; excluded:{' '}
              {bench.excluded}. Boundaries: {bench.cutoffs.join(', ')}. Selected classifier:{' '}
              {bench.selected_classifier.name}; relationship duration removed:{' '}
              {String(bench.selected_classifier.ablation)}. Threshold{' '}
              {formatNumber(bench.threshold)}. {bench.calibration_mode}.
            </small>

            <div className="metrics-grid">
              {[
                ['Test ROC-AUC', bench.test.roc_auc],
                ['Test F1', bench.test.f1],
                ['Baseline F1', bench.baseline_classifier.f1],
                ['Test recall', bench.test.recall],
                ['Test Brier', bench.test.brier],
                ['Uncalibrated Brier', bench.uncalibrated_test.brier],
                ['Delay MAE (days)', bench.regression_test.mae],
                ['Due-date MAE (days)', bench.baseline_regression.mae],
                ['History MAE (days)', bench.historical_delay_baseline.mae],
              ].map(([k, v]) => (
                <MetricCard
                  key={String(k)}
                  label={String(k)}
                  value={formatNumber(Number(v))}
                />
              ))}
            </div>

            <h4>Hyperparameter search and ablation (validation only)</h4>
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th scope="col">Candidate</th>
                    <th scope="col">Parameters</th>
                    <th scope="col">Remove relationship duration</th>
                    <th scope="col" className="num">
                      ROC-AUC
                    </th>
                    <th scope="col" className="num">
                      Brier
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {bench.classification_candidates.map((c, i) => (
                    <tr key={i}>
                      <td>{c.name}</td>
                      <td>
                        <code>{JSON.stringify(c.params)}</code>
                      </td>
                      <td>{c.ablation ? 'Yes' : 'No'}</td>
                      <td className="num">{formatNumber(c.validation_auc)}</td>
                      <td className="num">{formatNumber(c.validation_brier)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <h4>Walk-forward diagnostics (development period)</h4>
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>Start</th>
                    <th>End</th>
                    <th className="num">Training count</th>
                    <th className="num">Evaluation count</th>
                    <th className="num">ROC-AUC</th>
                  </tr>
                </thead>
                <tbody>
                  {bench.walk_forward.map((f) => (
                    <tr key={f.start}>
                      <td>{f.start}</td>
                      <td>{f.end}</td>
                      <td className="num">{f.train}</td>
                      <td className="num">{f.test}</td>
                      <td className="num">{formatNumber(f.auc)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </Card>
      )}

      {knowledge && (
        <Card
          title="Knowledge representation & symbolic rule reasoning"
          subtitle={knowledge.distinction_note}
        >
          <div className="card-stack">
            <div className="controls-row">
              <Badge tone="mint">{knowledge.entities.length} Entities</Badge>
              <Badge tone="neutral">{knowledge.relationships.length} Relations</Badge>
              <Badge tone={knowledge.triggered_count > 0 ? 'warning' : 'positive'}>
                {knowledge.triggered_count}/{knowledge.total_rules} Rules triggered
              </Badge>
            </div>
            <div className="entity-grid">
              {knowledge.entities.map((ent: any) => (
                <div key={ent.id} className="entity-node">
                  <div className="range-value-row">
                    <Badge tone="mint">{ent.id}</Badge>
                    <small>{ent.type}</small>
                  </div>
                  <strong>{ent.label}</strong>
                  <small>{ent.summary}</small>
                </div>
              ))}
            </div>
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>Rule ID</th>
                    <th>Status</th>
                    <th>Condition & Trace</th>
                    <th>Conclusion</th>
                    <th>Recommended Action</th>
                  </tr>
                </thead>
                <tbody>
                  {knowledge.rules.map((r: any) => (
                    <tr key={r.rule_id}>
                      <td><code>{r.rule_id}</code></td>
                      <td>
                        <Badge tone={!r.triggered ? 'positive' : r.severity === 'critical' ? 'danger' : 'warning'}>
                          {r.triggered ? `Triggered (${r.severity})` : 'Clear'}
                        </Badge>
                      </td>
                      <td className="wrap-cell">{r.trace}</td>
                      <td className="wrap-cell">{r.conclusion}</td>
                      <td className="wrap-cell">{r.recommended_action}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </Card>
      )}

      <ModelRegistry business={business} request={request} />
    </section>
  );
}
