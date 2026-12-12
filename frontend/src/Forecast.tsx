import React, { useState } from 'react';
import type { RequestFn } from './api';
import type { AppMode } from './types';
import { IconDownload } from './components/Icons';
import {
  Badge,
  Banner,
  Card,
  HelpBox,
  MetricCard,
  PageHeader,
  Pagination,
  TermTooltip,
} from './components/ui';
import { formatCompactNumber, formatLabel, formatMoney } from './utils/format';

type Point = {
  date: string;
  operating_inflow: number;
  invoice_inflow: number;
  operating_outflow: number;
  supplier_outflow: number;
  balance: number;
};

type Scenario = {
  points: Point[];
  closing_balance: number;
  minimum_balance: number;
  first_reserve_breach: string | null;
  reserve_breach_days: number;
  funding_gap: number;
  invoice_receipts: number;
};

type Fit = {
  selected: string;
  history_days: number;
  models: Record<
    string,
    {
      validation_mae?: number;
      test_mae?: number;
      test_rmse?: number;
      error?: string;
    }
  >;
  residual_q10: number | null;
  residual_q90: number | null;
};

type Result = {
  dataset_label: string;
  history: { date: string; balance: number }[];
  as_of: string;
  horizon: number;
  opening_balance: number;
  reserve: number;
  model_version: number | null;
  models: Record<string, Fit>;
  scenarios: Record<string, Scenario>;
  warnings: string[];
  collection: {
    invoice_id: number;
    reference: string;
    outstanding: number;
    method: string;
    expected_in_horizon: number;
    unallocated: number;
  }[];
  total_receivable: number;
  total_payable: number;
  payable_in_horizon: number;
};

type Props = {
  business: { id: number; currency: string; horizon?: number };
  mode?: AppMode;
  request: RequestFn;
};

const SCENARIO_COLORS: Record<string, string> = {
  baseline: 'var(--text-muted)',
  expected: 'var(--primary)',
  optimistic: 'var(--positive)',
  stress: 'var(--danger)',
};

export default function Forecast({ business, mode = 'simple', request }: Props) {
  const [h, setH] = useState(business.horizon ?? 30);
  const [data, setData] = useState<Result | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [scenario, setScenario] = useState('expected');
  const [page, setPage] = useState(0);
  const [showTech, setShowTech] = useState(false);

  const money = (n: number) => formatMoney(n, business.currency);

  async function run() {
    setBusy(true);
    setError('');
    setData(null);
    setPage(0);
    try {
      setData(await request<Result>(`/business/${business.id}/forecast?horizon=${h}`));
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Forecast failed');
    } finally {
      setBusy(false);
    }
  }

  function download() {
    if (!data) return;
    const url = URL.createObjectURL(
      new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' })
    );
    const a = document.createElement('a');
    a.href = url;
    a.download = `forecast-${business.id}-${data.as_of}.json`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  const past = data?.history.slice(-30) ?? [];
  const s = data?.scenarios[scenario];
  const values = data
    ? [
        data.opening_balance,
        data.reserve,
        ...past.map((p) => p.balance),
        ...Object.values(data.scenarios).flatMap((v) => v.points.map((p) => p.balance)),
      ]
    : [0, 1];
  const lo = Math.min(0, ...values);
  const hi = Math.max(1, ...values);
  const x = (i: number) =>
    75 +
    (640 * (i + Math.max(0, past.length - 1))) /
      ((data?.horizon ?? 1) + Math.max(0, past.length - 1));
  const y = (v: number) => 15 + (205 * (hi - v)) / (hi - lo || 1);

  return (
    <section className="card-stack">
      <PageHeader
        eyebrow={mode === 'simple' ? 'Liquidity Outlook' : 'Forward Liquidity'}
        title={mode === 'simple' ? 'Cash Flow Forecast' : 'Cash flow forecasting'}
        subtitle="Read-only projections combining recorded cash, open invoices, and standalone operating flows. Expected receipts are not guaranteed funding."
        actions={
          <button
            type="button"
            className="secondary sm"
            disabled={!data || busy}
            onClick={download}
          >
            <IconDownload size={14} />
            <span>Export forecast JSON</span>
          </button>
        }
      />

      <HelpBox title="What does this do?">
        Answers <strong>&ldquo;Will my business run out of money?&rdquo;</strong> by combining your{' '}
        current cash balance, expected customer payments, supplier bills, and recurring daily costs over{' '}
        the next {h} days. Use{' '}
        <TermTooltip
          term="Forecasting"
          definition="Estimating future daily cash balances from recorded cash, open customer/supplier invoices, and past daily operating income and costs."
        />{' '}
        with a{' '}
        <TermTooltip
          term="Cash reserve"
          definition="The minimum safety cash balance you never want your business account to drop below."
        />{' '}
        to spot shortages early.
      </HelpBox>

      <Card>
        <div className="form-grid">
          <label>
            Forecast horizon
            <select value={h} onChange={(e) => setH(Number(e.target.value))}>
              {[7, 14, 30, 60, 90].map((v) => (
                <option key={v} value={v}>
                  {v} days
                </option>
              ))}
            </select>
          </label>
          <div>
            <button type="button" disabled={busy} onClick={() => void run()}>
              {busy ? 'Generating…' : 'Generate forecast'}
            </button>
          </div>
        </div>
      </Card>

      {busy && (
        <Banner tone="mint" role="status">
          Calculating forecasts and chronological backtests…
        </Banner>
      )}
      {error && (
        <Banner tone="danger" role="alert">
          {error}
        </Banner>
      )}

      {data && s && (
        <>
          <div className="controls-row">
            <Badge tone="neutral">{data.dataset_label}</Badge>
            <Badge tone="neutral">As of {data.as_of}</Badge>
            <Badge tone="neutral">{data.horizon} days</Badge>
            <Badge tone={data.model_version ? 'mint' : 'warning'}>
              {data.model_version ? `ML model v${data.model_version}` : 'No compatible ML model'}
            </Badge>
          </div>

          {data.warnings.map((w) => (
            <Banner key={w} tone="warning">
              {w}
            </Banner>
          ))}

          {data.collection.length === 0 &&
            data.history.length === 0 &&
            data.payable_in_horizon === 0 && (
              <Banner tone="neutral">
                No historical transactions or open invoices found for this business yet. Projections
                reflect your opening cash balance only until invoices or transactions are added.
              </Banner>
            )}

          {(s.first_reserve_breach || s.funding_gap > 0) && (
            <Banner tone="danger" role="alert">
              <strong>Projected cash alert:</strong> Under the {scenario} scenario, cash drops below
              your safety reserve ({money(data.reserve)}) starting on{' '}
              <strong>{s.first_reserve_breach ?? 'within horizon'}</strong>
              {s.funding_gap > 0 ? ` with an estimated shortage of ${money(s.funding_gap)}` : ''}.
              Review the Payment Planner to prioritize supplier bills safely.
            </Banner>
          )}

          <Card
            title={mode === 'simple' ? 'Cash projection & scenarios' : 'Scenario comparison'}
            subtitle="Baseline uses contractual windows; expected uses ML where available; optimistic accelerates receipts 7 days; stress delays receipts 14 days and halves weights."
            actions={
              <div className="controls-row">
                <label style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
                  <span>Inspect scenario</span>
                  <select
                    value={scenario}
                    onChange={(e) => setScenario(e.target.value)}
                  >
                    {Object.keys(data.scenarios).map((k) => (
                      <option key={k} value={k}>
                        {k}
                      </option>
                    ))}
                  </select>
                </label>
                {mode === 'simple' && (
                  <button
                    type="button"
                    className="secondary sm"
                    onClick={() => setShowTech((v) => !v)}
                  >
                    {showTech ? 'Hide technical details' : 'Show technical details'}
                  </button>
                )}
              </div>
            }
          >
            <div className="card-stack">
              <div className="metrics-grid">
                <MetricCard
                  label={mode === 'simple' ? 'Current cash' : 'Opening cash'}
                  value={money(data.opening_balance)}
                />
                <MetricCard
                  label={mode === 'simple' ? 'Expected customer receipts' : 'Projected closing cash'}
                  value={
                    mode === 'simple'
                      ? money(s.invoice_receipts)
                      : money(s.closing_balance)
                  }
                  tone="mint"
                />
                <MetricCard
                  label={mode === 'simple' ? 'Bills due in window' : 'Minimum cash (incl. opening)'}
                  value={
                    mode === 'simple'
                      ? money(data.payable_in_horizon)
                      : money(s.minimum_balance)
                  }
                />
                <MetricCard
                  label={mode === 'simple' ? 'Estimated closing cash' : 'First future reserve breach'}
                  value={
                    mode === 'simple'
                      ? money(s.closing_balance)
                      : s.first_reserve_breach ?? 'None'
                  }
                  tone={
                    mode === 'simple'
                      ? s.closing_balance < data.reserve
                        ? 'warning'
                        : 'mint'
                      : s.first_reserve_breach
                        ? 'warning'
                        : 'default'
                  }
                />
                <MetricCard
                  label={
                    mode === 'simple' ? (
                      <>
                        Lowest projected cash{' '}
                        <TermTooltip
                          term="Cash reserve"
                          definition={`Minimum safety threshold is ${money(data.reserve)}.`}
                        />
                      </>
                    ) : (
                      'Future breach days'
                    )
                  }
                  value={
                    mode === 'simple'
                      ? money(s.minimum_balance)
                      : String(s.reserve_breach_days)
                  }
                  tone={s.minimum_balance < data.reserve ? 'warning' : 'default'}
                />
                <MetricCard
                  label={mode === 'simple' ? 'Shortage below reserve' : 'Reserve funding gap'}
                  value={money(s.funding_gap)}
                  tone={s.funding_gap > 0 ? 'danger' : 'default'}
                />
              </div>

              <svg
                viewBox="0 0 750 265"
                className="chart-svg"
                role="img"
                aria-label="Projected cash balances for four scenarios"
              >
                {[0, 1, 2, 3, 4].map((i) => {
                  const v = hi - ((hi - lo) * i) / 4;
                  return (
                    <g key={i}>
                      <line
                        x1="75"
                        x2="715"
                        y1={y(v)}
                        y2={y(v)}
                        stroke="var(--border)"
                        strokeWidth="1"
                      />
                      <text
                        x="68"
                        y={y(v) + 4}
                        textAnchor="end"
                        fill="var(--text-muted)"
                        fontSize="10.5"
                        className="tabular"
                      >
                        {formatCompactNumber(v)}
                      </text>
                    </g>
                  );
                })}

                <line
                  x1="75"
                  x2="715"
                  y1={y(data.reserve)}
                  y2={y(data.reserve)}
                  stroke="var(--secondary)"
                  strokeWidth="1.5"
                  strokeDasharray="5 4"
                />

                {past.length > 0 && (
                  <polyline
                    fill="none"
                    stroke="var(--text-primary)"
                    strokeWidth="2"
                    points={past
                      .map((p, i) => `${x(i - past.length + 1)},${y(p.balance)}`)
                      .join(' ')}
                  />
                )}

                <line
                  x1={x(0)}
                  x2={x(0)}
                  y1="15"
                  y2="220"
                  stroke="var(--border-strong)"
                  strokeDasharray="3 4"
                />

                {Object.entries(data.scenarios).map(([k, v]) => (
                  <polyline
                    key={k}
                    fill="none"
                    stroke={SCENARIO_COLORS[k] ?? 'var(--primary)'}
                    strokeWidth={scenario === k ? 2.8 : 1.5}
                    strokeOpacity={scenario === k ? 1 : 0.72}
                    strokeLinejoin="round"
                    points={[data.opening_balance, ...v.points.map((p) => p.balance)]
                      .map((b, i) => `${x(i)},${y(b)}`)
                      .join(' ')}
                  />
                ))}

                <text x="75" y="245" fill="var(--text-muted)" fontSize="11" className="tabular">
                  {past[0]?.date ?? data.as_of} actual
                </text>
                <text
                  x={x(0)}
                  y="233"
                  textAnchor="middle"
                  fill="var(--text-muted)"
                  fontSize="10.5"
                  className="tabular"
                >
                  As of {data.as_of}
                </text>
                <text
                  x="715"
                  y="245"
                  textAnchor="end"
                  fill="var(--text-muted)"
                  fontSize="11"
                  className="tabular"
                >
                  {s.points.at(-1)?.date} projected
                </text>
              </svg>

              <div className="chart-legend" style={{ marginTop: 0 }}>
                <span className="legend-item">
                  <span
                    className="legend-swatch"
                    style={{ backgroundColor: 'var(--text-primary)' }}
                  />
                  Actual cash
                </span>
                {Object.entries(SCENARIO_COLORS).map(([k, color]) => (
                  <span key={k} className="legend-item">
                    <span
                      className="legend-swatch"
                      style={{ backgroundColor: color }}
                    />
                    {k}
                  </span>
                ))}
                <span className="legend-item">
                  <span
                    className="legend-swatch dashed"
                    style={{ color: 'var(--secondary)' }}
                  />
                  Reserve ({money(data.reserve)})
                </span>
              </div>

              <div className="table-scroll">
                <table>
                  <thead>
                    <tr>
                      <th>Scenario</th>
                      <th className="num">Receipts</th>
                      <th className="num">Closing cash</th>
                      <th className="num">Reserve gap</th>
                    </tr>
                  </thead>
                  <tbody>
                    {Object.entries(data.scenarios).map(([k, v]) => (
                      <tr key={k}>
                        <td>
                          {k}{' '}
                          {k === scenario && <Badge tone="mint">Active</Badge>}
                        </td>
                        <td className="num">{money(v.invoice_receipts)}</td>
                        <td className="num">{money(v.closing_balance)}</td>
                        <td className="num">{money(v.funding_gap)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </Card>

          {(mode === 'research' || showTech) && (
          <Card
            title="Operating flow model comparison"
            subtitle={`Standalone ledger only, excluding invoice payments. Three rolling validation blocks (21 days), final 7-day test. Errors in ${business.currency}; residual quantiles are daily operating-flow diagnostics, not cash balance intervals.`}
          >
            <div className="card-stack">
              {Object.entries(data.models).map(([k, v]) => (
                <div key={k} className="card-stack">
                  <div className="controls-row" style={{ justifyContent: 'space-between' }}>
                    <h4>
                      {k}: <Badge tone="mint">{v.selected}</Badge>
                    </h4>
                    <small>
                      History {v.history_days} days · 10th–90th residual percentiles:{' '}
                      {v.residual_q10 === null
                        ? 'Unavailable'
                        : `${money(v.residual_q10)} to ${money(v.residual_q90!)}`}
                    </small>
                  </div>
                  <div className="table-scroll">
                    <table>
                      <thead>
                        <tr>
                          <th>Algorithm</th>
                          <th className="num">Validation MAE</th>
                          <th className="num">Test MAE</th>
                          <th className="num">Test RMSE</th>
                        </tr>
                      </thead>
                      <tbody>
                        {Object.entries(v.models).map(([m, z]) => (
                          <tr key={m}>
                            <td>{m}</td>
                            {[z.validation_mae, z.test_mae, z.test_rmse].map((n, i) => (
                              <td key={i} className="num">
                                {n === undefined ? '—' : money(n)}
                              </td>
                            ))}
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              ))}
            </div>
          </Card>
          )}

          <Card title={`Daily projected ledger · ${scenario}`}>
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>Date</th>
                    <th className="num">Operating receipts</th>
                    <th className="num">Invoice receipts</th>
                    <th className="num">Operating costs</th>
                    <th className="num">Supplier payments</th>
                    <th className="num">Closing cash</th>
                  </tr>
                </thead>
                <tbody>
                  {s.points.map((p) => (
                    <tr key={p.date}>
                      <td>{p.date}</td>
                      {[
                        p.operating_inflow,
                        p.invoice_inflow,
                        p.operating_outflow,
                        p.supplier_outflow,
                        p.balance,
                      ].map((v, i) => (
                        <td key={i} className="num">
                          {money(v)}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>

          <Card
            title="Expected collection allocation"
            subtitle={`Outstanding ${money(data.total_receivable)} · Payables due in horizon ${money(data.payable_in_horizon)} of ${money(data.total_payable)}. Unallocated amounts remain outstanding; they are not written off.`}
          >
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>Invoice</th>
                    <th>Method</th>
                    <th className="num">Outstanding</th>
                    <th className="num">Expected in horizon</th>
                    <th className="num">Unallocated</th>
                  </tr>
                </thead>
                <tbody>
                  {data.collection.slice(page * 25, page * 25 + 25).map((c) => (
                    <tr key={c.invoice_id}>
                      <td>{c.reference}</td>
                      <td>{formatLabel(c.method)}</td>
                      <td className="num">{money(c.outstanding)}</td>
                      <td className="num">{money(c.expected_in_horizon)}</td>
                      <td className="num">{money(c.unallocated)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Pagination
              page={page}
              totalItems={data.collection.length}
              onPageChange={setPage}
            />
          </Card>
        </>
      )}
    </section>
  );
}
