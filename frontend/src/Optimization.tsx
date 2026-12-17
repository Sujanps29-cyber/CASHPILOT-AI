import React, { useEffect, useRef, useState } from 'react';
import type { RequestFn } from './api';
import type { AppMode } from './types';
import { IconDownload } from './components/Icons';
import {
  AdvancedDisclosure,
  Badge,
  Banner,
  Card,
  HelpBox,
  MetricCard,
  PageHeader,
  Pagination,
  SkeletonCard,
  TermTooltip,
} from './components/ui';
import { addDaysISO, formatMoney, parseMinorUnits } from './utils/format';

type Props = {
  business: { id: number; currency: string; horizon: number; reserve?: number; opening_balance?: number };
  mode?: AppMode;
  request: RequestFn;
};

const OPT_SCENARIO_LABELS: Record<string, string> = {
  baseline: 'Due-date schedule',
  expected: 'AI expected',
  optimistic: 'Faster payments (+7d)',
  stress: 'Slow payments (-14d)',
};

type Invoice = {
  id: number;
  reference: string;
  party_name: string;
  kind: string;
  outstanding: number;
  late_bps: number;
  discount_bps: number;
  discount_deadline: string | null;
};

type Result = {
  algorithm: string;
  status: string;
  feasible: boolean;
  objective: number | null;
  penalties: number;
  discounts: number;
  deferred: number;
  paid_count: number;
  minimum_balance: number;
  closing_balance: number;
  reserve_breach_days: number;
  reserve_gap: number;
  funding_gap: number;
  execution_ms: number;
  best_bound?: number;
  secondary_status?: string;
  delay_score?: number;
  points?: {
    day: number;
    balance: number;
    supplier_payment: number;
    reserve_shortfall: number;
  }[];
  schedule?: {
    invoice_id: number;
    reference: string;
    supplier: string;
    amount: number;
    due_day: number;
    payment_day: number | null;
    payment: number;
    penalty: number;
    discount: number;
  }[];
};

type Run = {
  model_version?: number | null;
  as_of: string;
  opening: number;
  reserve: number;
  obligation_total: number;
  obligation_count: number;
  scenario: string;
  receipt_percent: number;
  warning: string;
  outside_horizon: { reference: string; amount: number; due_date: string }[];
  results: Result[];
};

const ALGO_COLORS = ['var(--text-muted)', 'var(--secondary)', 'var(--primary)'];

export default function Optimization({ business, mode = 'simple', request }: Props) {
  const [h, setH] = useState(business.horizon);
  const [scenario, setScenario] = useState('expected');
  const [receipt, setReceipt] = useState(50);
  const [opening, setOpening] = useState('');
  const [emergency, setEmergency] = useState('0');
  const [data, setData] = useState<Run | null>(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [selected, setSelected] = useState('CBC MILP');
  const [showCompare, setShowCompare] = useState(false);
  const [invoices, setInvoices] = useState<Invoice[]>([]);
  const [loadingInvoices, setLoadingInvoices] = useState(false);
  const [invoice, setInvoice] = useState('');
  const [late, setLate] = useState('0');
  const [discount, setDiscount] = useState('0');
  const [deadline, setDeadline] = useState('');
  const [notice, setNotice] = useState('');
  const [page, setPage] = useState(0);
  const resultsRef = useRef<HTMLDivElement | null>(null);

  const base = `/business/${business.id}`;
  const money = (n: number | undefined | null) => formatMoney(n, business.currency);

  useEffect(() => {
    let active = true;
    setLoadingInvoices(true);
    request<{ invoices: Invoice[] }>(`${base}/finance`)
      .then((res) => {
        if (active) {
          setInvoices(res.invoices.filter((i) => i.kind === 'supplier' && i.outstanding > 0));
        }
      })
      .catch(() => {})
      .finally(() => {
        if (active) setLoadingInvoices(false);
      });
    return () => {
      active = false;
    };
  }, [business.id]);

  async function execute(fn: () => Promise<void>) {
    setBusy(true);
    setError('');
    setNotice('');
    try {
      await fn();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  const run = () =>
    execute(async () => {
      setData(null);
      setPage(0);
      setData(
        await request<Run>(`${base}/optimization/run`, 'POST', {
          horizon: h,
          scenario,
          receipt_percent: receipt,
          opening_override: opening === '' ? null : parseMinorUnits(opening),
          emergency_cost: parseMinorUnits(emergency),
        })
      );
      requestAnimationFrame(() =>
        resultsRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })
      );
    });

  const dayDate = (day: number) => addDaysISO(data!.as_of, day);
  const r = data?.results.find((x) => x.algorithm === selected);
  const all = data?.results.flatMap((x) => x.points?.map((p) => p.balance) ?? []) ?? [];
  const lo = Math.min(0, data?.opening ?? 0, ...all);
  const hi = Math.max(1, data?.reserve ?? 0, data?.opening ?? 0, ...all);
  const y = (v: number) => 180 - ((v - lo) / (hi - lo || 1)) * 160;
  const cbc = data?.results.find((v) => v.algorithm === 'CBC MILP');

  return (
    <section className="card-stack">
      <PageHeader
        eyebrow={mode === 'simple' ? 'Supplier Bills' : 'Prescriptive Intelligence'}
        title={mode === 'simple' ? 'Payment Planner' : 'Optimization Center'}
        subtitle={
          mode === 'simple'
            ? 'Recommends which supplier bills to pay first and which to schedule later so you avoid late penalties and keep cash positive.'
            : 'Compare supplier payment schedules under identical cash assumptions, contractual penalties, and early payment discounts.'
        }
        actions={
          data && (
            <button
              type="button"
              className="secondary sm"
              onClick={() => {
                const url = URL.createObjectURL(
                  new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' })
                );
                const a = document.createElement('a');
                a.href = url;
                a.download = 'optimization.json';
                a.click();
                URL.revokeObjectURL(url);
              }}
            >
              <IconDownload size={14} />
              <span>Export comparison JSON</span>
            </button>
          )
        }
      />

      <HelpBox>
        {mode === 'simple' ? (
          <>
            Chooses the smartest dates to pay your supplier bills—capturing early-payment
            discounts, avoiding late fees, and keeping your cash above your safety cushion.
          </>
        ) : (
          <>
            Answers <strong>&ldquo;Which supplier bills should I pay first?&rdquo;</strong> Using{' '}
            <TermTooltip
              term="Optimization"
              definition="Mathematical scheduling that selects payment dates across supplier bills to minimize late fees, capture early discounts, and keep cash above zero."
            />{' '}
            with{' '}
            <TermTooltip
              term="CBC MILP"
              definition="Coin-or Branch and Cut Mixed-Integer Linear Programming solver (OR-Tools) used to find the mathematically optimal feasible payment schedule."
            />
            , CashPilot protects your liquidity while respecting bill terms.
          </>
        )}
      </HelpBox>

      {busy && <SkeletonCard lines={4} />}

      {error && (
        <Banner tone="danger" role="alert">
          {error}
        </Banner>
      )}
      {notice && (
        <Banner tone="positive" role="status">
          {notice}
        </Banner>
      )}

      <div className="split-grid">
        <Card
          title="Planning assumptions"
          subtitle="Plans are hypothetical. Use 0% receipts for a no-future-receipts test; reserve is a soft target while cash cannot go negative."
        >
          <form
            className="form-stack"
            onSubmit={(e) => {
              e.preventDefault();
              void run();
            }}
          >
            <div className="form-grid">
              <label>
                Horizon
                <select value={h} onChange={(e) => setH(Number(e.target.value))}>
                  {[7, 14, 30, 60, 90].map((v) => (
                    <option key={v} value={v}>
                      {v} days
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Scenario
                <select value={scenario} onChange={(e) => setScenario(e.target.value)}>
                  {['baseline', 'expected', 'optimistic', 'stress'].map((v) => (
                    <option key={v} value={v}>
                      {mode === 'simple' ? (OPT_SCENARIO_LABELS[v] ?? v) : v}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Assumed receipts (%)
                <input
                  type="number"
                  min="0"
                  max="100"
                  value={receipt}
                  onChange={(e) => setReceipt(Number(e.target.value))}
                />
              </label>
              <label>
                Opening cash override (optional)
                <input
                  value={opening}
                  onChange={(e) => setOpening(e.target.value)}
                  placeholder="Actual opening cash"
                />
              </label>
              <label>
                Day-one emergency expense
                <input
                  value={emergency}
                  onChange={(e) => setEmergency(e.target.value)}
                  required
                />
              </label>
            </div>

            <div className="controls-row">
              <button type="submit" disabled={busy}>
                {busy
                  ? 'Solving…'
                  : mode === 'simple'
                    ? 'Generate Payment Plan'
                    : 'Compare algorithms'}
              </button>
              <button
                type="button"
                className="secondary"
                disabled={busy}
                onClick={() => {
                  const baseCash = business.reserve && business.reserve > 0
                    ? Math.round(business.reserve / 100)
                    : 1000;
                  setScenario('stress');
                  setReceipt(0);
                  setOpening(String(baseCash));
                  setEmergency(String(Math.max(100, Math.round(baseCash * 0.25))));
                  setData(null);
                }}
              >
                {mode === 'simple' ? 'Test tight cash scenario' : 'Load constrained stress assumptions'}
              </button>
            </div>
          </form>
        </Card>

        <Card
          title="Supplier contractual terms"
          subtitle={
            mode === 'simple'
              ? 'Optional late-fee or early-discount rules (100 basis points = 1.00%).'
              : 'Rates are basis points (100 = 1%). Late rate is daily on future incremental days; discount applies to outstanding principal through its deadline.'
          }
          actions={
            <button
              type="button"
              className="secondary sm"
              disabled={busy || loadingInvoices}
              onClick={() =>
                void execute(async () => {
                  setInvoices(
                    (
                      await request<{ invoices: Invoice[] }>(`${base}/finance`)
                    ).invoices.filter((i) => i.kind === 'supplier' && i.outstanding > 0)
                  );
                })
              }
            >
              {loadingInvoices ? 'Loading…' : 'Refresh supplier invoices'}
            </button>
          }
        >
          <form
            className="form-stack"
            onSubmit={(e) => {
              e.preventDefault();
              void execute(async () => {
                await request(`${base}/optimization/terms/${invoice}`, 'PATCH', {
                  late_bps: Number(late),
                  discount_bps: Number(discount),
                  discount_deadline: deadline || null,
                });
                setData(null);
                setNotice('Terms saved. Run comparison again.');
                setInvoices(
                  (
                    await request<{ invoices: Invoice[] }>(`${base}/finance`)
                  ).invoices.filter((i) => i.kind === 'supplier' && i.outstanding > 0)
                );
              });
            }}
          >
            <div className="form-grid">
              <label>
                Invoice
                <select
                  required
                  value={invoice}
                  onChange={(e) => {
                    setInvoice(e.target.value);
                    const inv = invoices.find((x) => String(x.id) === e.target.value);
                    setLate(String(inv?.late_bps ?? 0));
                    setDiscount(String(inv?.discount_bps ?? 0));
                    setDeadline(inv?.discount_deadline ?? '');
                  }}
                >
                  <option value="">
                    {loadingInvoices
                      ? 'Loading supplier bills…'
                      : invoices.length === 0
                        ? 'No open supplier bills'
                        : 'Select invoice'}
                  </option>
                  {invoices.map((i) => (
                    <option key={i.id} value={i.id}>
                      {i.reference} · {i.party_name}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Daily late fee ({(Number(late || 0) / 100).toFixed(2)}%/day)
                <input
                  type="number"
                  min="0"
                  max="1000"
                  value={late}
                  onChange={(e) => setLate(e.target.value)}
                />
              </label>
              <label>
                Early discount ({(Number(discount || 0) / 100).toFixed(2)}%)
                <input
                  type="number"
                  min="0"
                  max="10000"
                  value={discount}
                  onChange={(e) => setDiscount(e.target.value)}
                />
              </label>
              <label>
                Discount deadline
                <input
                  type="date"
                  value={deadline}
                  onChange={(e) => setDeadline(e.target.value)}
                />
              </label>
            </div>
            <div className="controls-row">
              <button type="submit" disabled={busy || !invoice}>
                Save terms
              </button>
            </div>
          </form>
        </Card>
      </div>

      {data && (
        <>
          <div ref={resultsRef} />
          {mode === 'simple' && r && (
            <Card
              title="Recommended payment plan summary"
              subtitle={`${data.obligation_count} open supplier bills totaling ${money(data.obligation_total)}.`}
            >
              <div className="card-stack">
                {data.warning && <Banner tone="warning">{data.warning}</Banner>}
                {!r.feasible && (
                  <Banner tone="danger" role="alert">
                    {r.status === 'INFEASIBLE'
                      ? `Even with optimal scheduling, cash is insufficient to cover all due bills cleanly (${money(r.funding_gap)} funding gap). Consider deferring non-urgent bills or increasing expected receipts.`
                      : `Schedule status: ${r.status}. Funding gap: ${money(r.funding_gap)}.`}
                  </Banner>
                )}
                <div className="metrics-grid">
                  <MetricCard label="Available cash" value={money(data.opening)} />
                  <MetricCard label="Supplier bills due" value={money(data.obligation_total)} />
                  <MetricCard label="Safety reserve target" value={money(data.reserve)} />
                  <MetricCard
                    label="Bills scheduled"
                    value={`${r.paid_count} / ${data.obligation_count}`}
                    tone="mint"
                  />
                  <MetricCard label="Delayed principal" value={money(r.deferred)} />
                  <MetricCard label="Late penalties" value={money(r.penalties)} />
                  <MetricCard label="Early discounts saved" value={money(r.discounts)} tone="mint" />
                  <MetricCard label="Lowest projected cash" value={money(r.minimum_balance)} />
                  <MetricCard
                    label="Additional cash needed"
                    value={money(r.funding_gap)}
                    tone={r.funding_gap > 0 ? 'danger' : 'default'}
                  />
                </div>
              </div>
            </Card>
          )}

          {mode === 'research' ? (
          <Card
            title="Algorithm benchmark"
            subtitle={`${data.scenario} · ${data.receipt_percent}% assumed receipts · ${data.obligation_count} eligible invoices (${money(data.obligation_total)}) · opening ${money(data.opening)} · model ${data.model_version ?? 'contractual fallback'}`}
          >
            <div className="card-stack">
              {data.warning && <Banner tone="warning">{data.warning}</Banner>}

              <div className="table-scroll">
                <table>
                  <thead>
                    <tr>
                      <th>Algorithm</th>
                      <th>Status</th>
                      <th className="num">Objective (cost units)</th>
                      <th className="num">Penalties</th>
                      <th className="num">Discounts</th>
                      <th className="num">Deferred principal</th>
                      <th className="num">Minimum cash</th>
                      <th className="num">Reserve days</th>
                      <th className="num">Reserve gap</th>
                      <th className="num">Funding gap</th>
                      <th className="num">Time (ms)</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.results.map((v) => (
                      <tr key={v.algorithm}>
                        <td>{v.algorithm}</td>
                        <td>
                          <Badge tone={v.feasible ? 'positive' : 'danger'}>
                            {v.status}
                          </Badge>
                        </td>
                        {[
                          v.objective,
                          v.penalties,
                          v.discounts,
                          v.deferred,
                          v.minimum_balance,
                        ].map((n, i) => (
                          <td key={i} className="num">
                            {money(n)}
                          </td>
                        ))}
                        <td className="num">{v.reserve_breach_days ?? '—'}</td>
                        <td className="num">{money(v.reserve_gap)}</td>
                        <td className="num">{money(v.funding_gap)}</td>
                        <td className="num">{v.execution_ms.toFixed(1)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <small>
                Objective = late fees − discounts + deferred policy cost + daily reserve
                shortfalls (not an accounting expense total).{' '}
                {cbc?.best_bound !== undefined &&
                  `CBC best bound: ${money(cbc.best_bound)}. `}
                CBC secondary lateness objective: {cbc?.secondary_status ?? 'not available'} ·
                priority-weighted late days: {cbc?.delay_score ?? '—'}.
              </small>

              {!data.results.some((v) => v.feasible) && (
                <Banner tone="danger" role="alert">
                  No feasible schedule found.{' '}
                  {data.results.some((v) => v.status === 'INFEASIBLE' && v.points)
                    ? `Dashed red line shows mandatory-only diagnostic cash, not a payment plan. Funding gap: ${money(data.results[0]?.funding_gap)}.`
                    : 'Inspect solver statuses; no validated trajectory is available.'}
                </Banner>
              )}

              <svg
                viewBox="0 0 720 220"
                className="chart-svg"
                role="img"
                aria-label="Daily cash balance comparison"
              >
                {[0, 0.25, 0.5, 0.75, 1].map((t) => {
                  const v = lo + (hi - lo) * t;
                  return (
                    <line
                      key={t}
                      x1="60"
                      x2="700"
                      y1={y(v)}
                      y2={y(v)}
                      stroke="var(--border)"
                      strokeWidth="1"
                    />
                  );
                })}
                <line
                  x1="60"
                  x2="700"
                  y1={y(data.reserve)}
                  y2={y(data.reserve)}
                  stroke="var(--secondary)"
                  strokeWidth="1.5"
                  strokeDasharray="5 4"
                />
                {data.results.map(
                  (v, i) =>
                    v.points &&
                    (v.feasible || v.status === 'INFEASIBLE') && (
                      <polyline
                        key={v.algorithm}
                        fill="none"
                        stroke={
                          v.feasible
                            ? ALGO_COLORS[i] ?? 'var(--primary)'
                            : 'var(--danger)'
                        }
                        strokeDasharray={v.feasible ? undefined : '5 4'}
                        strokeWidth={v.algorithm === selected ? 2.8 : 1.8}
                        strokeLinejoin="round"
                        points={[data.opening, ...v.points.map((p) => p.balance)]
                          .map((b, j) => `${60 + (j * 640) / v.points!.length},${y(b)}`)
                          .join(' ')}
                      />
                    )
                )}
                <text x="60" y="210" fill="var(--text-muted)" fontSize="11">
                  Day 0
                </text>
                <text
                  x="700"
                  y="210"
                  textAnchor="end"
                  fill="var(--text-muted)"
                  fontSize="11"
                >
                  Final day
                </text>
              </svg>

              <div className="chart-legend" style={{ marginTop: 0 }}>
                <span className="legend-item">
                  <span
                    className="legend-swatch"
                    style={{ backgroundColor: 'var(--text-muted)' }}
                  />
                  FIFO
                </span>
                <span className="legend-item">
                  <span
                    className="legend-swatch"
                    style={{ backgroundColor: 'var(--secondary)' }}
                  />
                  Greedy
                </span>
                <span className="legend-item">
                  <span
                    className="legend-swatch"
                    style={{ backgroundColor: 'var(--primary)' }}
                  />
                  CBC MILP
                </span>
                <span className="legend-item">
                  <span
                    className="legend-swatch dashed"
                    style={{ color: 'var(--secondary)' }}
                  />
                  Reserve ({money(data.reserve)})
                </span>
                <span className="legend-item">
                  <span
                    className="legend-swatch dashed"
                    style={{ color: 'var(--danger)' }}
                  />
                  Infeasible diagnostic
                </span>
              </div>
            </div>
          </Card>
          ) : (
            <AdvancedDisclosure
              title="Advanced Insights — Compare payment scheduling methods"
              subtitle="Inspect FIFO vs. Greedy vs. optimal mathematical solver trajectories and objectives"
            >
              <div className="table-scroll">
                <table>
                  <thead>
                    <tr>
                      <th>Method</th>
                      <th>Status</th>
                      <th className="num">Penalties</th>
                      <th className="num">Discounts</th>
                      <th className="num">Deferred</th>
                      <th className="num">Lowest cash</th>
                      <th className="num">Funding gap</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.results.map((v) => (
                      <tr key={v.algorithm}>
                        <td>{v.algorithm}</td>
                        <td>
                          <Badge tone={v.feasible ? 'positive' : 'danger'}>
                            {v.status}
                          </Badge>
                        </td>
                        <td className="num">{money(v.penalties)}</td>
                        <td className="num">{money(v.discounts)}</td>
                        <td className="num">{money(v.deferred)}</td>
                        <td className="num">{money(v.minimum_balance)}</td>
                        <td className="num">{money(v.funding_gap)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <label style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
                <span>Inspect schedule from</span>
                <select
                  value={selected}
                  onChange={(e) => {
                    setSelected(e.target.value);
                    setPage(0);
                  }}
                >
                  {data.results.map((v) => (
                    <option key={v.algorithm} value={v.algorithm}>
                      {v.algorithm}
                    </option>
                  ))}
                </select>
              </label>
            </AdvancedDisclosure>
          )}

          <Card
            title={mode === 'simple' ? 'Recommended payment schedule' : 'Payment schedule'}
            subtitle={`Outside planning scope: ${data.outside_horizon.length} invoices (${money(data.outside_horizon.reduce((a, v) => a + v.amount, 0))} remaining outstanding).`}
            actions={
              mode === 'research' ? (
                <label style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
                  <span>Inspect algorithm</span>
                  <select
                    value={selected}
                    onChange={(e) => {
                      setSelected(e.target.value);
                      setPage(0);
                    }}
                  >
                    {data.results.map((v) => (
                      <option key={v.algorithm} value={v.algorithm}>
                        {v.algorithm}
                      </option>
                    ))}
                  </select>
                </label>
              ) : undefined
            }
          >
            {r?.feasible ? (
              <>
                <div className="table-scroll">
                  <table>
                    <thead>
                      <tr>
                        <th>Invoice</th>
                        <th>Supplier</th>
                        <th className="num">Outstanding</th>
                        <th>Due date</th>
                        <th>Recommended date</th>
                        <th className="num">Payment</th>
                        <th className="num">Penalty</th>
                        <th className="num">Discount</th>
                      </tr>
                    </thead>
                    <tbody>
                      {r.schedule?.slice(page * 25, page * 25 + 25).map((v) => (
                        <tr key={v.invoice_id}>
                          <td>{v.reference}</td>
                          <td>{v.supplier}</td>
                          <td className="num">{money(v.amount)}</td>
                          <td>{dayDate(v.due_day)}</td>
                          <td>
                            {v.payment_day === null ? (
                              <Badge tone="warning">Deferred</Badge>
                            ) : (
                              dayDate(v.payment_day)
                            )}
                          </td>
                          <td className="num">{money(v.payment)}</td>
                          <td className="num">{money(v.penalty)}</td>
                          <td className="num">{money(v.discount)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <Pagination
                  page={page}
                  totalItems={r.schedule?.length ?? 0}
                  onPageChange={setPage}
                />
              </>
            ) : (
              <Banner tone="warning">
                No feasible schedule available: {r?.status ?? 'Unknown status'}
              </Banner>
            )}
          </Card>
        </>
      )}
    </section>
  );
}
