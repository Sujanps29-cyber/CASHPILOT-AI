import React, { useEffect, useState } from 'react';
import type { RequestFn } from './api';
import { IconAnalytics, IconDownload, IconSearch } from './components/Icons';
import {
  Badge,
  Banner,
  Card,
  EmptyState,
  HelpBox,
  MetricCard,
  PageHeader,
} from './components/ui';
import {
  formatCompactNumber,
  formatLabel,
  formatMoney,
} from './utils/format';

type Point = {
  date: string;
  inflow: number;
  outflow: number;
  net: number;
  balance: number;
};

type Result = {
  start: string;
  end: string;
  currency: string;
  opening_balance: number;
  closing_balance: number;
  reserve: number;
  minimum_balance: number;
  reserve_breach_days: number;
  daily: Point[];
  monthly: Point[];
  aging: {
    bucket: string;
    receivable: number;
    payable: number;
    receivable_count: number;
    payable_count: number;
  }[];
  customers: {
    id: number;
    name: string;
    invoiced: number;
    paid: number;
    outstanding: number;
    overdue: number;
    settled: number;
    on_time_pct: number | null;
    average_delay_days: number | null;
  }[];
  expenses: { category: string; amount: number }[];
  receipts: { category: string; amount: number }[];
  transaction_stats: Record<string, number | null>;
  delay_distribution: { label: string; count: number }[];
  quality: {
    transaction_count: number;
    active_days: number;
    settled_receivables: number;
    history_days: number;
    issue_count: number;
    issues: string[];
    reconciled: boolean;
    invoice_counts: Record<string, number>;
  };
};

type Props = {
  business: { id: number; currency: string; opening_date: string };
  request: RequestFn;
};

function Bars({
  items,
  format,
  primaryLabel,
  secondaryLabel,
}: {
  items: { label: string; a: number; b?: number }[];
  format: (n: number) => string;
  primaryLabel?: string;
  secondaryLabel?: string;
}) {
  const max = Math.max(1, ...items.flatMap((i) => [i.a, i.b ?? 0]));
  return (
    <div className="card-stack">
      {(primaryLabel || secondaryLabel) && (
        <div className="chart-legend" style={{ marginTop: 0 }}>
          {primaryLabel && (
            <span className="legend-item">
              <span
                className="legend-swatch"
                style={{ backgroundColor: 'var(--primary)' }}
              />
              {primaryLabel}
            </span>
          )}
          {secondaryLabel && (
            <span className="legend-item">
              <span
                className="legend-swatch"
                style={{ backgroundColor: 'var(--secondary)' }}
              />
              {secondaryLabel}
            </span>
          )}
        </div>
      )}
      <div className="analytic-bars">
        {items.map((i) => (
          <div key={i.label} className="bar-group">
            <span className="bar-group-label">{i.label}</span>
            <div className="bar-row">
              <div className="bar-track">
                <div
                  className="bar-fill"
                  style={{ width: `${(i.a / max) * 100}%` }}
                />
              </div>
              <span>{format(i.a)}</span>
            </div>
            {i.b !== undefined && (
              <div className="bar-row">
                <div className="bar-track">
                  <div
                    className="bar-fill secondary"
                    style={{ width: `${(i.b / max) * 100}%` }}
                  />
                </div>
                <span>{format(i.b)}</span>
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}

export default function Analytics({ business, request }: Props) {
  const today = new Date().toISOString().slice(0, 10);
  const initial = new Date(Date.now() - 364 * 86400000).toISOString().slice(0, 10);
  const initialStart =
    business.opening_date > initial ? business.opening_date : initial;

  const [start, setStart] = useState(initialStart);
  const [end, setEnd] = useState(today);
  const [range, setRange] = useState({ start: initialStart, end: today });
  const [data, setData] = useState<Result | null>(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(true);
  const [query, setQuery] = useState('');
  const [granularity, setGranularity] = useState('monthly');
  const [hover, setHover] = useState<number | null>(null);

  const money = (n: number) => formatMoney(n, business.currency, 2);

  useEffect(() => {
    let active = true;
    setBusy(true);
    setError('');
    setData(null);
    setHover(null);
    request<Result>(
      `/business/${business.id}/analytics?start=${range.start}&end=${range.end}`
    )
      .then((d) => {
        if (active) setData(d);
      })
      .catch((e) => {
        if (active) setError(e instanceof Error ? e.message : 'Analytics failed');
      })
      .finally(() => {
        if (active) setBusy(false);
      });
    return () => {
      active = false;
    };
  }, [business.id, range]);

  const download = () => {
    if (!data) return;
    const url = URL.createObjectURL(
      new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' })
    );
    const a = document.createElement('a');
    a.href = url;
    a.download = `cashpilot-analytics-${business.id}-${data.end}.json`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  };

  const points = data ? (granularity === 'daily' ? data.daily : data.monthly) : [];
  const lo = data
    ? Math.min(0, data.reserve, data.opening_balance, ...points.map((p) => p.balance))
    : 0;
  const hi = data
    ? Math.max(1, data.reserve, data.opening_balance, ...points.map((p) => p.balance))
    : 1;
  const x = (i: number) => 70 + (i * 650) / Math.max(1, points.length - 1);
  const y = (n: number) => 20 + ((hi - n) * 190) / (hi - lo || 1);
  const selectedIndex = hover ?? points.length - 1;
  const selected = points[selectedIndex];

  const filteredCustomers =
    data?.customers.filter((c) =>
      c.name.toLowerCase().includes(query.toLowerCase())
    ) ?? [];

  return (
    <section className="card-stack">
      <PageHeader
        eyebrow="Historical Intelligence"
        title="Data science & analytics"
        subtitle="Cash movements reflect the selected date range; invoice aging and customer behaviour are cumulative through the end date."
        actions={
          <button
            type="button"
            className="secondary sm"
            disabled={!data}
            onClick={download}
          >
            <IconDownload size={14} />
            <span>Export analysis JSON</span>
          </button>
        }
      />

      <HelpBox title="What does this show?">
        Explores historical cash inflows/outflows, invoice aging buckets, customer payment habits,
        and data quality checks for the selected business over your chosen date range.
      </HelpBox>

      <Card>
        <form
          className="form-grid"
          onSubmit={(e) => {
            e.preventDefault();
            setRange({ start, end });
          }}
        >
          <label>
            From
            <input
              type="date"
              required
              min={business.opening_date}
              max={end}
              value={start}
              onChange={(e) => setStart(e.target.value)}
            />
          </label>
          <label>
            Through
            <input
              type="date"
              required
              min={start}
              max={today}
              value={end}
              onChange={(e) => setEnd(e.target.value)}
            />
          </label>
          <div>
            <button type="submit" disabled={busy}>
              {busy ? 'Calculating…' : 'Apply range'}
            </button>
          </div>
        </form>
      </Card>

      {busy && (
        <Card>
          <p role="status">Calculating analytics…</p>
        </Card>
      )}
      {error && (
        <Banner tone="danger" role="alert">
          {error}
        </Banner>
      )}

      {data && (
        <>
          <div className="metrics-grid">
            <MetricCard label="Opening cash" value={money(data.opening_balance)} />
            <MetricCard
              label="Closing cash"
              value={money(data.closing_balance)}
              tone="mint"
            />
            <MetricCard
              label="Lowest daily closing cash"
              value={money(data.minimum_balance)}
            />
            <MetricCard
              label="Days below reserve"
              value={String(data.reserve_breach_days)}
              tone={data.reserve_breach_days > 0 ? 'warning' : 'default'}
              badge={
                data.reserve_breach_days > 0 ? (
                  <Badge tone="warning">Breach</Badge>
                ) : (
                  <Badge tone="positive">0 days</Badge>
                )
              }
            />
            <MetricCard
              label="Settled customer invoices"
              value={String(data.quality.settled_receivables)}
            />
            <MetricCard
              label="Active transaction days"
              value={String(data.quality.active_days)}
            />
          </div>

          {!data.quality.transaction_count && (
            <Banner tone="neutral">
              No transactions in this range. Historical balance is carried forward; summary
              statistics are unavailable.
            </Banner>
          )}

          <Card
            title="Historical cash balance"
            subtitle={`Closing ledger cash vs current configured reserve (${business.currency})`}
            actions={
              <label style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
                <span>Granularity</span>
                <select
                  value={granularity}
                  onChange={(e) => {
                    setGranularity(e.target.value);
                    setHover(null);
                  }}
                >
                  <option value="monthly">Monthly</option>
                  <option value="daily">Daily</option>
                </select>
              </label>
            }
          >
            <svg
              viewBox="0 0 750 250"
              className="chart-svg"
              role="img"
              aria-label="Historical closing cash balance and reserve threshold"
            >
              {[0, 1, 2, 3, 4].map((i) => {
                const v = hi - ((hi - lo) * i) / 4;
                return (
                  <g key={i}>
                    <line
                      x1="70"
                      x2="720"
                      y1={y(v)}
                      y2={y(v)}
                      stroke="var(--border)"
                      strokeWidth="1"
                    />
                    <text
                      x="62"
                      y={y(v) + 4}
                      textAnchor="end"
                      fontSize="10.5"
                      fill="var(--text-muted)"
                      className="tabular"
                    >
                      {formatCompactNumber(v)}
                    </text>
                  </g>
                );
              })}

              <line
                x1="70"
                x2="720"
                y1={y(data.reserve)}
                y2={y(data.reserve)}
                stroke="var(--secondary)"
                strokeWidth="1.5"
                strokeDasharray="5 4"
              />

              {points.length > 0 && (
                <polyline
                  points={points.map((pt, i) => `${x(i)},${y(pt.balance)}`).join(' ')}
                  fill="none"
                  stroke="var(--primary)"
                  strokeWidth="2.5"
                  strokeLinejoin="round"
                  strokeLinecap="round"
                />
              )}

              {selected && (
                <circle
                  cx={x(selectedIndex)}
                  cy={y(selected.balance)}
                  r="4.5"
                  fill="var(--primary)"
                  stroke="var(--surface)"
                  strokeWidth="2"
                />
              )}

              {[0, Math.floor((points.length - 1) / 2), points.length - 1]
                .filter((v, i, a) => v >= 0 && a.indexOf(v) === i)
                .map((i) => (
                  <text
                    key={i}
                    x={x(i)}
                    y="235"
                    textAnchor={
                      i === 0 ? 'start' : i === points.length - 1 ? 'end' : 'middle'
                    }
                    fill="var(--text-muted)"
                    fontSize="11"
                    className="tabular"
                  >
                    {points[i]?.date}
                  </text>
                ))}
            </svg>

            <div className="chart-legend">
              <span className="legend-item">
                <span
                  className="legend-swatch"
                  style={{ backgroundColor: 'var(--primary)' }}
                />
                Cash balance
              </span>
              <span className="legend-item">
                <span
                  className="legend-swatch dashed"
                  style={{ color: 'var(--secondary)' }}
                />
                Configured reserve ({money(data.reserve)})
              </span>
            </div>

            {selected && points.length > 1 && (
              <div style={{ marginTop: 14 }}>
                <label>
                  <div className="range-value-row">
                    <span>Inspect date: {selected.date}</span>
                    <strong className="tabular">{money(selected.balance)}</strong>
                  </div>
                  <input
                    aria-label="Inspect historical point"
                    type="range"
                    min="0"
                    max={points.length - 1}
                    value={selectedIndex}
                    onChange={(e) => setHover(Number(e.target.value))}
                  />
                </label>
              </div>
            )}
          </Card>

          <div className="split-grid">
            <Card title="Monthly inflows vs outflows">
              <Bars
                items={data.monthly.map((pt) => ({
                  label: pt.date,
                  a: pt.inflow,
                  b: pt.outflow,
                }))}
                format={money}
                primaryLabel="Inflows"
                secondaryLabel="Outflows"
              />
            </Card>

            <Card
              title={`Invoice aging as of ${data.end}`}
              subtitle="Days overdue across open balances"
            >
              <Bars
                items={data.aging.map((pt) => ({
                  label: pt.bucket,
                  a: pt.receivable,
                  b: pt.payable,
                }))}
                format={money}
                primaryLabel="Receivables"
                secondaryLabel="Payables"
              />
            </Card>

            <Card title="Cash outflow categories">
              {data.expenses.length ? (
                <Bars
                  items={data.expenses.map((pt) => ({
                    label: pt.category,
                    a: pt.amount,
                  }))}
                  format={money}
                />
              ) : (
                <EmptyState
                  icon={<IconAnalytics size={18} />}
                  title="No outflows recorded"
                  description="No cash outflows exist in the selected historical date range."
                />
              )}
            </Card>

            <Card
              title="Customer settlement delays"
              subtitle="Fully settled customer invoices only; days after due date."
            >
              <Bars
                items={data.delay_distribution.map((pt) => ({
                  label: pt.label,
                  a: pt.count,
                }))}
                format={String}
              />
            </Card>
          </div>

          <Card
            title="Customer payment behaviour"
            subtitle={`Lifetime invoice activity through ${data.end}. Ordered by overdue exposure, not predicted risk.`}
          >
            <div className="filter-bar" style={{ marginBottom: 14 }}>
              <label className="search-field">
                Search customer
                <IconSearch size={15} className="search-icon" />
                <input
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  placeholder="Filter by customer name…"
                />
              </label>
              <small className="tabular">{filteredCustomers.length} customers</small>
            </div>

            {filteredCustomers.length === 0 ? (
              <EmptyState
                icon={<IconAnalytics size={18} />}
                title="No customers available"
                description="Add customers and record invoices to analyze historical payment behaviour."
              />
            ) : (
              <div className="table-scroll">
                <table>
                  <thead>
                    <tr>
                      {[
                        ['Customer', false],
                        ['Invoiced', true],
                        ['Received', true],
                        ['Outstanding', true],
                        ['Overdue', true],
                        ['Settled', true],
                        ['On time', true],
                        ['Mean delay (days)', true],
                      ].map(([label, isNum]) => (
                        <th key={String(label)} className={isNum ? 'num' : undefined}>
                          {label}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {filteredCustomers.map((c) => (
                      <tr key={c.id}>
                        <td>{c.name}</td>
                        <td className="num">{money(c.invoiced)}</td>
                        <td className="num">{money(c.paid)}</td>
                        <td className="num">{money(c.outstanding)}</td>
                        <td className="num">{money(c.overdue)}</td>
                        <td className="num">{c.settled}</td>
                        <td className="num">
                          {c.on_time_pct === null ? '—' : `${c.on_time_pct}%`}
                        </td>
                        <td className="num">{c.average_delay_days ?? '—'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Card>

          <div className="split-grid">
            <Card
              title="Transaction statistics"
              subtitle="Absolute ledger amounts across both directions; not a fraud model."
            >
              <dl className="kv-list">
                {Object.entries(data.transaction_stats).map(([k, v]) => (
                  <React.Fragment key={k}>
                    <dt>{formatLabel(k)}</dt>
                    <dd>
                      {v === null
                        ? 'Not available'
                        : ['count', 'large_outliers'].includes(k)
                          ? v
                          : money(v)}
                    </dd>
                  </React.Fragment>
                ))}
              </dl>
            </Card>

            <Card
              title="Data quality & sufficiency"
              actions={
                <Badge tone={data.quality.reconciled ? 'positive' : 'danger'}>
                  {data.quality.reconciled ? 'Reconciled' : 'Check failed'}
                </Badge>
              }
            >
              <div className="card-stack">
                <dl className="kv-list">
                  <dt>History days through end</dt>
                  <dd>{data.quality.history_days}</dd>
                  <dt>Transactions in range</dt>
                  <dd>{data.quality.transaction_count}</dd>
                  <dt>Cash arithmetic reconciliation</dt>
                  <dd>{data.quality.reconciled ? 'Pass' : 'Fail'}</dd>
                  <dt>Detected integrity issues</dt>
                  <dd>{data.quality.issue_count}</dd>
                  {Object.entries(data.quality.invoice_counts).map(([k, v]) => (
                    <React.Fragment key={k}>
                      <dt>{formatLabel(k)}</dt>
                      <dd>{v}</dd>
                    </React.Fragment>
                  ))}
                </dl>

                {data.quality.issues.map((v, i) => (
                  <Banner key={i} tone="warning">
                    {v}
                  </Banner>
                ))}

                {data.quality.settled_receivables < 30 && (
                  <Banner tone="neutral">
                    Limited settled invoice history. Payment behaviour may be unstable; no
                    model-readiness claim.
                  </Banner>
                )}
              </div>
            </Card>
          </div>
        </>
      )}
    </section>
  );
}
