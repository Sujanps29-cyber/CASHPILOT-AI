import React, { useState } from 'react';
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
import { formatLabel, formatMoney } from './utils/format';

type Diagnostic = { k: number; inertia: number; silhouette: number | null };

type Customer = {
  id: number;
  name: string;
  cluster?: number;
  invoice_count: number;
  billed: number;
  outstanding: number;
  overdue_ratio: number;
  mean_days_past_due: number;
};

type Report = {
  as_of: string;
  business: string;
  currency: string;
  totals: Record<string, number>;
  segmentation: {
    status: string;
    selected_k: number | null;
    diagnostics: Diagnostic[];
    customers: Customer[];
    clusters: {
      cluster: number;
      count: number;
      mean_overdue_ratio: number;
      total_outstanding: number;
    }[];
    excluded_no_invoices: number;
  };
  anomalies: {
    status: string;
    sample_count: number;
    flagged: {
      id: number;
      reference: string;
      day: string;
      amount: number;
      direction: string;
      category: string;
      score: number;
    }[];
  };
  alerts: {
    code: string;
    severity: string;
    message: string;
    amount: number | null;
  }[];
};

type Props = {
  business: { id: number; currency: string };
  request: RequestFn;
};

function Plot({
  data,
  metric,
}: {
  data: Diagnostic[];
  metric: 'inertia' | 'silhouette';
}) {
  const points = data.filter((d) => d[metric] !== null);
  const values = points.map((d) => d[metric] as number);
  const low = Math.min(0, ...values);
  const high = Math.max(low + 0.000001, ...values);
  const x = (k: number) => 55 + ((k - 1) * 340) / Math.max(1, ...data.map((d) => d.k - 1));
  const y = (v: number) => 20 + ((high - v) * 125) / (high - low);

  return (
    <svg
      viewBox="0 0 420 185"
      role="img"
      aria-label={`${metric} by cluster count`}
      className="chart-svg"
      style={{ maxHeight: 240 }}
    >
      <line x1="55" x2="395" y1="20" y2="20" stroke="var(--border)" strokeWidth="1" />
      <line x1="55" x2="395" y1="82.5" y2="82.5" stroke="var(--border)" strokeWidth="1" />
      <line x1="55" x2="395" y1="145" y2="145" stroke="var(--border-strong)" strokeWidth="1" />

      <text x="48" y="24" textAnchor="end" fontSize="10" fill="var(--text-muted)" className="tabular">
        {high.toFixed(2)}
      </text>
      <text x="48" y="148" textAnchor="end" fontSize="10" fill="var(--text-muted)" className="tabular">
        {low.toFixed(2)}
      </text>

      {points.length > 0 && (
        <polyline
          fill="none"
          stroke="var(--primary)"
          strokeWidth="2.2"
          strokeLinejoin="round"
          points={points.map((d) => `${x(d.k)},${y(d[metric] as number)}`).join(' ')}
        />
      )}

      {points.map((d) => (
        <g key={d.k}>
          <circle
            cx={x(d.k)}
            cy={y(d[metric] as number)}
            r="4"
            fill="var(--primary)"
            stroke="var(--surface)"
            strokeWidth="1.5"
          >
            <title>{`k=${d.k}: ${d[metric]}`}</title>
          </circle>
          <text
            x={x(d.k)}
            y="165"
            textAnchor="middle"
            fontSize="11"
            fill="var(--text-muted)"
            className="tabular"
          >
            {d.k}
          </text>
        </g>
      ))}
    </svg>
  );
}

function severityTone(sev: string): 'danger' | 'warning' | 'neutral' {
  const s = sev.toLowerCase();
  if (s === 'high' || s === 'critical') return 'danger';
  if (s === 'medium' || s === 'warning') return 'warning';
  return 'neutral';
}

export default function Advanced({ business, request }: Props) {
  const [result, setResult] = useState<Report | null>(null);
  const [contamination, setContamination] = useState(5);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [filter, setFilter] = useState('all');

  const money = (v: number) => formatMoney(v, business.currency);

  async function run() {
    setBusy(true);
    setError('');
    try {
      setResult(
        await request<Report>(
          `/business/${business.id}/advanced?contamination=${contamination / 100}`
        )
      );
      setFilter('all');
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Analytics failed');
    } finally {
      setBusy(false);
    }
  }

  function download() {
    if (!result) return;
    const url = URL.createObjectURL(
      new Blob([JSON.stringify(result, null, 2)], { type: 'application/json' })
    );
    const a = document.createElement('a');
    a.href = url;
    a.download = 'cashpilot-advanced-report.json';
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  return (
    <section className="card-stack">
      <PageHeader
        eyebrow="Diagnostic Intelligence"
        title="Advanced intelligence"
        subtitle="Read-only customer segmentation, Isolation Forest transaction review, and printable financial reporting as of the report date."
        actions={
          result && (
            <>
              <button type="button" className="secondary sm" onClick={download}>
                <IconDownload size={14} />
                <span>Export JSON</span>
              </button>
              <button type="button" className="secondary sm" onClick={() => window.print()}>
                Print report / Save PDF
              </button>
            </>
          )
        }
      />

      <HelpBox title="What does this do?">
        Uses unsupervised ML to group customers by payment risk (K-Means clustering) and flag
        unusual cash transactions using{' '}
        <TermTooltip
          term="Isolation Forest"
          definition="An unsupervised anomaly-detection algorithm that flags unusual transactions that stand out from normal amounts or patterns."
        />
        .
      </HelpBox>

      <Card>
        <div className="form-grid">
          <label>
            <div className="range-value-row">
              <span>Anomaly contamination</span>
              <strong className="tabular">{contamination}%</strong>
            </div>
            <input
              type="range"
              min="1"
              max="20"
              value={contamination}
              onChange={(e) => setContamination(Number(e.target.value))}
            />
          </label>
          <div>
            <button type="button" onClick={() => void run()} disabled={busy}>
              {busy ? 'Analyzing…' : 'Run advanced analytics'}
            </button>
          </div>
        </div>
      </Card>

      {error && (
        <Banner tone="danger" role="alert">
          {error}
        </Banner>
      )}

      {result && (
        <div className="advanced-report card-stack">
          <Card
            title={`${result.business} — financial report`}
            subtitle={`As of ${result.as_of} · ${result.currency} · Ledger amounts, not forecast values`}
          >
            <div className="metrics-grid">
              {Object.entries(result.totals).map(([k, v]) => (
                <MetricCard key={k} label={formatLabel(k)} value={money(v)} />
              ))}
            </div>
          </Card>

          <Card
            title="Intelligent notifications"
            subtitle="On-demand alerts; no external messages are sent."
          >
            <div className="card-stack">
              {result.alerts.length ? (
                result.alerts.map((a) => (
                  <Banner key={a.code} tone={severityTone(a.severity)}>
                    <Badge tone={severityTone(a.severity)}>
                      {a.severity.toUpperCase()}
                    </Badge>{' '}
                    {a.message} {a.amount !== null ? money(a.amount) : ''}
                  </Banner>
                ))
              ) : (
                <p>No triggered alerts.</p>
              )}
            </div>
          </Card>

          <Card
            title="K-Means customer segmentation"
            subtitle={`${result.segmentation.status} · Selected k: ${result.segmentation.selected_k ?? 'Unavailable'} · ${result.segmentation.excluded_no_invoices} customers without invoices excluded.`}
          >
            <div className="card-stack">
              <div className="split-grid">
                <div>
                  <h4>Elbow curve (inertia)</h4>
                  <Plot data={result.segmentation.diagnostics} metric="inertia" />
                </div>
                <div>
                  <h4>Silhouette evaluation</h4>
                  <Plot data={result.segmentation.diagnostics} metric="silhouette" />
                </div>
              </div>

              <small>
                Selection uses maximum valid silhouette score; the elbow curve is an independent
                visual diagnostic. Clusters are descriptive, not credit ratings.
              </small>

              <div className="table-scroll">
                <table>
                  <thead>
                    <tr>
                      <th className="num">k</th>
                      <th className="num">Inertia</th>
                      <th className="num">Silhouette</th>
                    </tr>
                  </thead>
                  <tbody>
                    {result.segmentation.diagnostics.map((d) => (
                      <tr key={d.k}>
                        <td className="num">{d.k}</td>
                        <td className="num">{d.inertia.toFixed(3)}</td>
                        <td className="num">{d.silhouette?.toFixed(3) ?? 'N/A'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <div className="metrics-grid">
                {result.segmentation.clusters.map((c) => (
                  <MetricCard
                    key={c.cluster}
                    label={`Cluster ${c.cluster} (${c.count} customers)`}
                    value={money(c.total_outstanding)}
                    hint={`${(c.mean_overdue_ratio * 100).toFixed(1)}% mean overdue ratio`}
                    tone={c.cluster === 0 ? 'mint' : 'default'}
                  />
                ))}
              </div>

              <div className="filter-bar">
                <label>
                  Filter cluster
                  <select value={filter} onChange={(e) => setFilter(e.target.value)}>
                    <option value="all">All customers</option>
                    {result.segmentation.clusters.map((c) => (
                      <option key={c.cluster} value={c.cluster}>
                        Cluster {c.cluster}
                      </option>
                    ))}
                  </select>
                </label>
              </div>

              <div className="table-scroll">
                <table>
                  <thead>
                    <tr>
                      <th>Customer</th>
                      <th className="num">Cluster</th>
                      <th className="num">Invoices</th>
                      <th className="num">Billed</th>
                      <th className="num">Outstanding</th>
                      <th className="num">Overdue ratio</th>
                      <th className="num">Weighted days overdue</th>
                    </tr>
                  </thead>
                  <tbody>
                    {result.segmentation.customers
                      .filter((c) => filter === 'all' || String(c.cluster) === filter)
                      .map((c) => (
                        <tr key={c.id}>
                          <td>{c.name}</td>
                          <td className="num">{c.cluster ?? '—'}</td>
                          <td className="num">{c.invoice_count}</td>
                          <td className="num">{money(c.billed)}</td>
                          <td className="num">{money(c.outstanding)}</td>
                          <td className="num">{(c.overdue_ratio * 100).toFixed(1)}%</td>
                          <td className="num">{c.mean_days_past_due.toFixed(1)}</td>
                        </tr>
                      ))}
                  </tbody>
                </table>
              </div>
            </div>
          </Card>

          <Card
            title="Isolation Forest transaction review"
            subtitle={`${result.anomalies.status} · ${result.anomalies.sample_count} transactions evaluated · ${result.anomalies.flagged.length} flagged. Lower score means more unusual; flags are not fraud findings.`}
          >
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>Reference</th>
                    <th>Date</th>
                    <th>Direction</th>
                    <th>Category</th>
                    <th className="num">Amount</th>
                    <th className="num">Score</th>
                  </tr>
                </thead>
                <tbody>
                  {result.anomalies.flagged.map((a) => (
                    <tr key={a.id}>
                      <td>{a.reference}</td>
                      <td>{a.day}</td>
                      <td>
                        <Badge tone={a.direction === 'inflow' ? 'positive' : 'warning'}>
                          {a.direction}
                        </Badge>
                      </td>
                      <td>{a.category}</td>
                      <td className="num">{money(a.amount)}</td>
                      <td className="num">{a.score.toFixed(4)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
        </div>
      )}
    </section>
  );
}
