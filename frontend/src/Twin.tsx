import React, { useEffect, useRef, useState } from 'react';
import type { RequestFn } from './api';
import type { AppMode } from './types';
import { IconDownload, IconTwin } from './components/Icons';
import {
  AdvancedDisclosure,
  Badge,
  Banner,
  Card,
  EmptyState,
  HelpBox,
  MetricCard,
  PageHeader,
  Pagination,
  SkeletonCard,
  TermTooltip,
} from './components/ui';
import { addDaysISO, formatLabel, formatMoney } from './utils/format';

type Props = {
  business: { id: number; currency: string; horizon: number; reserve?: number; opening_balance?: number };
  mode?: AppMode;
  request: RequestFn;
};

const TWIN_METRIC_LABELS: Record<string, string> = {
  closing_balance: 'Closing cash balance',
  minimum_balance: 'Lowest cash point',
  reserve_gap: 'Shortfall below reserve',
  funding_gap: 'Cash needed (below zero)',
  assumed_receipts: 'Projected incoming cash',
  eligible_total: 'Supplier bills due',
};

type A = {
  horizon: number;
  receipt_percent: number;
  collection_recovery_percent: number;
  collection_delay: number;
  revenue_change: number;
  expense_change: number;
  emergency_cost: number;
  emergency_day: number;
  opening_override: number | null;
  reserve_override: number | null;
  supplier_deadline_shift: number;
  major_delay: number;
  discounts_enabled: boolean;
};

type Point = { day: number; balance: number };

type Payment = {
  invoice_id: number;
  reference: string;
  supplier: string;
  amount: number;
  due_day: number;
  payment_day: number | null;
  payment: number;
  penalty: number;
  discount: number;
};

type Result = {
  algorithm: string;
  status: string;
  feasible: boolean;
  objective: number | null;
  minimum_balance?: number;
  closing_balance?: number;
  reserve_gap?: number;
  funding_gap?: number;
  deferred?: number;
  points?: Point[];
  schedule?: Payment[];
  secondary_status?: string;
};

type Side = {
  opening: number;
  reserve: number;
  forecast: Point[];
  minimum_balance: number;
  closing_balance: number;
  first_reserve_breach: number | null;
  reserve_gap: number;
  funding_gap: number;
  assumed_receipts: number;
  eligible_total: number;
  outside_horizon: { amount: number }[];
  results: Result[];
};

type Run = {
  model_version?: number | null;
  as_of: string;
  currency: string;
  dataset_label: string;
  major_customer: string | null;
  assumptions: A;
  baseline: Side;
  scenario: Side;
  warnings: string[];
  saved_id?: number;
  name?: string;
};

type Saved = { id: number; name: string; created: string };

const defaults = (horizon: number): A => ({
  horizon,
  receipt_percent: 50,
  collection_recovery_percent: 100,
  collection_delay: 0,
  revenue_change: 0,
  expense_change: 0,
  emergency_cost: 0,
  emergency_day: 1,
  opening_override: null,
  reserve_override: null,
  supplier_deadline_shift: 0,
  major_delay: 0,
  discounts_enabled: true,
});

const SLIDERS: {
  k:
    | 'receipt_percent'
    | 'collection_recovery_percent'
    | 'collection_delay'
    | 'revenue_change'
    | 'expense_change'
    | 'supplier_deadline_shift'
    | 'major_delay';
  label: string;
  min: number;
  max: number;
  unit: string;
}[] = [
  {
    k: 'receipt_percent',
    label: 'Customer payment reliability',
    min: 0,
    max: 100,
    unit: '%',
  },
  {
    k: 'collection_recovery_percent',
    label: 'Expected collection recovery rate',
    min: 0,
    max: 100,
    unit: '%',
  },
  {
    k: 'collection_delay',
    label: 'Delay all customer payments',
    min: 0,
    max: 90,
    unit: ' days',
  },
  {
    k: 'revenue_change',
    label: 'Other operating income change',
    min: -100,
    max: 100,
    unit: '%',
  },
  {
    k: 'expense_change',
    label: 'Operating expense change',
    min: -100,
    max: 200,
    unit: '%',
  },
  {
    k: 'supplier_deadline_shift',
    label: 'Supplier due-date shift',
    min: -30,
    max: 30,
    unit: ' days',
  },
  {
    k: 'major_delay',
    label: 'Extra delay from top customer',
    min: 0,
    max: 90,
    unit: ' days',
  },
];

export default function Twin({ business, mode = 'simple', request }: Props) {
  const [a, setA] = useState(defaults(business.horizon));
  const [run, setRun] = useState<Run | null>(null);
  const [saved, setSaved] = useState<Saved[]>([]);
  const [name, setName] = useState('');
  const [err, setErr] = useState('');
  const [busy, setBusy] = useState(false);
  const [algorithm, setAlgorithm] = useState('CBC MILP');
  const [page, setPage] = useState(0);
  const [comparison, setComparison] = useState<Run | null>(null);
  const [staleAssumptions, setStaleAssumptions] = useState(false);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [editingName, setEditingName] = useState('');
  const [confirmDeleteId, setConfirmDeleteId] = useState<number | null>(null);
  const resultsRef = useRef<HTMLDivElement | null>(null);

  const base = `/business/${business.id}/twin`;
  const money = (n: number | null | undefined) => formatMoney(n, business.currency);
  const refresh = async () => setSaved(await request<Saved[]>(`${base}/scenarios`));

  useEffect(() => {
    refresh().catch((e) => setErr(String(e)));
  }, [business.id]);

  async function action(fn: () => Promise<void>) {
    setBusy(true);
    setErr('');
    try {
      await fn();
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  function change<K extends keyof A>(k: K, v: A[K]) {
    setA((old) => {
      const next = { ...old, [k]: v };
      if (k === 'horizon') {
        next.emergency_day = Math.min(old.emergency_day, Number(v));
      }
      return next;
    });
    if (run) setStaleAssumptions(true);
    setPage(0);
  }

  function preset(k: string) {
    const d = defaults(a.horizon);
    const refEmergency =
      business.reserve && business.reserve > 0
        ? Math.max(5000, Math.round(business.reserve * 0.25))
        : 250000;
    const refOpening =
      business.opening_balance && business.opening_balance > 0
        ? Math.round(business.opening_balance * 0.5)
        : 500000;
    if (k === 'delays') d.collection_delay = 21;
    if (k === 'downturn') {
      d.revenue_change = -30;
      d.collection_recovery_percent = 70;
    }
    if (k === 'emergency') d.emergency_cost = refEmergency;
    if (k === 'pressure') d.supplier_deadline_shift = -14;
    if (k === 'combined') {
      d.opening_override = refOpening;
      d.collection_delay = 30;
      d.collection_recovery_percent = 0;
      d.emergency_cost = refEmergency;
      d.expense_change = 20;
    }
    setA(d);
    setStaleAssumptions(Boolean(run));
    setPage(0);
  }

  function simulate(save: boolean) {
    void action(async () => {
      if (save && !name.trim()) throw new Error('Enter a scenario name');
      setPage(0);
      setRun(
        await request<Run>(`${base}/simulate`, 'POST', {
          ...a,
          save_name: save ? name.trim() : null,
        })
      );
      setStaleAssumptions(false);
      if (save) {
        setName('');
        await refresh();
      }
      requestAnimationFrame(() =>
        resultsRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })
      );
    });
  }

  const selected = run?.scenario.results.find((r) => r.algorithm === algorithm);
  const baseline = run?.baseline.results.find((r) => r.algorithm === algorithm);

  const chart = run
    ? [
        {
          label: 'Baseline due-date forecast',
          color: 'var(--text-muted)',
          points: [run.baseline.opening, ...run.baseline.forecast.map((p) => p.balance)],
          dash: '4 4',
        },
        {
          label: 'Scenario due-date forecast',
          color: 'var(--danger)',
          points: [run.scenario.opening, ...run.scenario.forecast.map((p) => p.balance)],
          dash: '4 4',
        },
        ...(baseline?.points
          ? [
              {
                label: `Baseline ${algorithm}`,
                color: 'var(--brand-peach)',
                points: [run.baseline.opening, ...baseline.points.map((p) => p.balance)],
                dash: baseline.feasible ? undefined : '2 4',
              },
            ]
          : []),
        ...(selected?.points
          ? [
              {
                label: `Scenario ${algorithm}`,
                color: 'var(--primary)',
                points: [run.scenario.opening, ...selected.points.map((p) => p.balance)],
                dash: selected.feasible ? undefined : '2 4',
              },
            ]
          : []),
      ]
    : [];

  const values = chart.flatMap((c) => c.points);
  const lo = Math.min(0, ...values);
  const hi = Math.max(
    1,
    run?.baseline.reserve ?? 0,
    run?.scenario.reserve ?? 0,
    ...values
  );
  const y = (v: number) => 190 - ((v - lo) / (hi - lo || 1)) * 165;
  const dateAt = (day: number | null) =>
    day === null ? 'None' : addDaysISO(run!.as_of, day);

  return (
    <section className="card-stack">
      <PageHeader
        eyebrow={mode === 'simple' ? 'Stress Testing' : 'What-If Intelligence'}
        title={mode === 'simple' ? 'What-If Simulator' : 'Financial Digital Twin'}
        subtitle="Simulate a hypothetical business state and compare forecasting and payment schedules. No actual financial records are changed."
        actions={
          run && (
            <button
              type="button"
              className="secondary sm"
              onClick={() => {
                const url = URL.createObjectURL(
                  new Blob([JSON.stringify(run, null, 2)], { type: 'application/json' })
                );
                const link = document.createElement('a');
                link.href = url;
                link.download = 'cashpilot-twin.json';
                link.click();
                URL.revokeObjectURL(url);
              }}
            >
              <IconDownload size={14} />
              <span>Export scenario JSON</span>
            </button>
          )
        }
      />

      <HelpBox title="What does this do?">
        Answers <strong>&ldquo;What happens if something unexpected occurs?&rdquo;</strong> Test
        shocks like delayed customer payments, revenue drops, or an emergency repair bill using your{' '}
        <TermTooltip
          term="Digital Twin"
          definition="A safe virtual copy of your business cash flow and invoices used to test what-if problems without changing any real database records."
        />
        .
      </HelpBox>

      {err && (
        <Banner tone="danger" role="alert">
          {err}
        </Banner>
      )}
      {busy && (
        <Banner tone="mint" role="status">
          Calculating or loading scenario…
        </Banner>
      )}

      <Card
        title="Scenario controls"
        subtitle="Select a stress preset or adjust parameters below, then run the simulation."
      >
        <div className="card-stack">
          <div className="controls-row">
            {[
              ['normal', 'Normal'],
              ['delays', 'Delayed collections'],
              ['downturn', 'Revenue downturn'],
              ['emergency', 'Emergency expense'],
              ['pressure', 'Supplier pressure'],
              ['combined', 'Combined stress'],
            ].map(([k, label]) => (
              <button
                key={k}
                type="button"
                disabled={busy}
                className="secondary sm"
                onClick={() => preset(k)}
              >
                {label}
              </button>
            ))}
          </div>

          <fieldset disabled={busy} className="twin-fieldset">
            <legend>Custom assumptions</legend>
            <div className="twin-inputs">
              <label>
                Horizon
                <select
                  value={a.horizon}
                  onChange={(e) => change('horizon', Number(e.target.value))}
                >
                  {[7, 14, 30, 60, 90].map((v) => (
                    <option key={v} value={v}>
                      {v} days
                    </option>
                  ))}
                </select>
              </label>

              {SLIDERS.map((s) => (
                <label key={s.k}>
                  <div className="range-value-row">
                    <span>{s.label}</span>
                    <strong className="tabular">
                      {a[s.k]}
                      {s.unit}
                    </strong>
                  </div>
                  <input
                    type="range"
                    min={s.min}
                    max={s.max}
                    value={a[s.k]}
                    onChange={(e) => change(s.k, Number(e.target.value))}
                  />
                </label>
              ))}

              <label>
                Emergency expense ({business.currency})
                <input
                  type="number"
                  min="0"
                  step="0.01"
                  value={a.emergency_cost / 100}
                  onChange={(e) =>
                    change('emergency_cost', Math.round(Number(e.target.value) * 100))
                  }
                />
              </label>

              <label>
                Emergency day
                <input
                  type="number"
                  min="1"
                  max={a.horizon}
                  value={a.emergency_day}
                  onChange={(e) => change('emergency_day', Number(e.target.value))}
                />
              </label>

              {(['opening_override', 'reserve_override'] as const).map((k) => (
                <label key={k}>
                  {k === 'opening_override'
                    ? 'Opening cash override'
                    : 'Reserve override'}{' '}
                  ({business.currency})
                  <input
                    type="number"
                    min="0"
                    step="0.01"
                    placeholder="Use business value"
                    value={a[k] === null ? '' : a[k]! / 100}
                    onChange={(e) =>
                      change(
                        k,
                        e.target.value === ''
                          ? null
                          : Math.round(Number(e.target.value) * 100)
                      )
                    }
                  />
                </label>
              ))}

              <label className="inline-check" style={{ alignSelf: 'end', paddingBottom: 8 }}>
                <input
                  type="checkbox"
                  checked={a.discounts_enabled}
                  onChange={(e) => change('discounts_enabled', e.target.checked)}
                />
                <span>Enable contractual discounts</span>
              </label>
            </div>
          </fieldset>

          <div className="controls-row">
            <button type="button" disabled={busy} onClick={() => simulate(false)}>
              {busy ? 'Simulating…' : 'Run simulation'}
            </button>
            <input
              aria-label="Scenario name"
              placeholder="Scenario name for snapshot…"
              maxLength={100}
              value={name}
              onChange={(e) => setName(e.target.value)}
            />
            <button
              type="button"
              className="secondary"
              disabled={busy || !name.trim()}
              onClick={() => simulate(true)}
            >
              {busy ? 'Saving…' : 'Run and save snapshot'}
            </button>
          </div>
          {err && (
            <Banner tone="danger" role="alert">
              {err}
            </Banner>
          )}

          <small>
            Changes apply when you run the simulation. Existing invoices are not resized by
            revenue shocks; delayed receipts beyond the horizon remain outstanding.
          </small>
        </div>
      </Card>

      <Card title="Saved scenarios">
        {saved.length === 0 ? (
          <EmptyState
            icon={<IconTwin size={18} />}
            title="No saved scenarios"
            description="Enter a scenario name and choose 'Run and save snapshot' to store scenarios for comparison."
          />
        ) : (
          <div className="card-stack">
            {saved.map((s) => (
              <div
                key={s.id}
                className="controls-row"
                style={{
                  justifyContent: 'space-between',
                  paddingBottom: 10,
                  borderBottom: '1px solid var(--border)',
                }}
              >
                <div>
                  <strong>{s.name}</strong>{' '}
                  <small>· {new Date(s.created).toLocaleString()}</small>
                </div>
                <div className="controls-row">
                  <button
                    type="button"
                    className="sm"
                    disabled={busy}
                    onClick={() =>
                      void action(async () => {
                        const v = await request<Run>(`${base}/scenarios/${s.id}`);
                        setRun(v);
                        setA(v.assumptions);
                        setStaleAssumptions(false);
                        setPage(0);
                        requestAnimationFrame(() =>
                          resultsRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })
                        );
                      })
                    }
                  >
                    Load
                  </button>
                  <button
                    type="button"
                    disabled={busy}
                    className="secondary sm"
                    onClick={() =>
                      void action(async () =>
                        setComparison(await request<Run>(`${base}/scenarios/${s.id}`))
                      )
                    }
                  >
                    Compare
                  </button>
                  {editingId === s.id ? (
                    <>
                      <input
                        aria-label="Rename scenario"
                        value={editingName}
                        onChange={(e) => setEditingName(e.target.value)}
                        maxLength={100}
                        style={{ width: 160 }}
                      />
                      <button
                        type="button"
                        className="sm"
                        disabled={busy || !editingName.trim()}
                        onClick={() =>
                          void action(async () => {
                            await request(`${base}/scenarios/${s.id}`, 'PATCH', {
                              name: editingName.trim(),
                            });
                            setEditingId(null);
                            await refresh();
                          })
                        }
                      >
                        Save
                      </button>
                      <button
                        type="button"
                        className="secondary sm"
                        disabled={busy}
                        onClick={() => setEditingId(null)}
                      >
                        Cancel
                      </button>
                    </>
                  ) : (
                    <button
                      type="button"
                      disabled={busy}
                      className="secondary sm"
                      onClick={() => {
                        setEditingId(s.id);
                        setEditingName(s.name);
                        setConfirmDeleteId(null);
                      }}
                    >
                      Rename
                    </button>
                  )}
                  {confirmDeleteId === s.id ? (
                    <>
                      <button
                        type="button"
                        className="danger-ghost sm"
                        disabled={busy}
                        onClick={() =>
                          void action(async () => {
                            await request(`${base}/scenarios/${s.id}`, 'DELETE');
                            setConfirmDeleteId(null);
                            await refresh();
                            if (comparison?.saved_id === s.id) setComparison(null);
                          })
                        }
                      >
                        Confirm
                      </button>
                      <button
                        type="button"
                        className="secondary sm"
                        disabled={busy}
                        onClick={() => setConfirmDeleteId(null)}
                      >
                        Cancel
                      </button>
                    </>
                  ) : (
                    <button
                      type="button"
                      disabled={busy}
                      className="danger-ghost sm"
                      onClick={() => {
                        setConfirmDeleteId(s.id);
                        setEditingId(null);
                      }}
                    >
                      Delete
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </Card>

      {busy && <SkeletonCard lines={4} />}
      {run && (
        <>
          <div ref={resultsRef} />
          {staleAssumptions && (
            <Banner tone="warning">
              Assumptions updated above. Click <strong>Run simulation</strong> to refresh these results.
            </Banner>
          )}
          <Card
            title={mode === 'simple' ? 'Normal vs. Simulated outcome' : 'Baseline versus scenario'}
            subtitle={
              mode === 'simple'
                ? `As of ${run.as_of} · Top customer exposure: ${run.major_customer ?? 'None'}`
                : `${run.dataset_label} · as of ${run.as_of} · model ${run.model_version ?? 'contractual fallback'} · largest customer exposure: ${run.major_customer ?? 'None'}`
            }
            actions={
              mode === 'research' ? (
                <div className="controls-row">
                  <label style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
                    <span>Inspect algorithm</span>
                    <select
                      value={algorithm}
                      onChange={(e) => {
                        setAlgorithm(e.target.value);
                        setPage(0);
                      }}
                    >
                      {['FIFO', 'Greedy', 'CBC MILP'].map((k) => (
                        <option key={k} value={k}>
                          {k}
                        </option>
                      ))}
                    </select>
                  </label>
                </div>
              ) : undefined
            }
          >
            <div className="card-stack">
              <div className="metrics-grid">
                <MetricCard
                  label={mode === 'simple' ? 'Normal closing cash' : 'Scenario closing cash (due-date forecast)'}
                  value={
                    mode === 'simple'
                      ? money(run.baseline.closing_balance)
                      : money(run.scenario.closing_balance)
                  }
                  tone="mint"
                />
                <MetricCard
                  label={mode === 'simple' ? 'Simulated closing cash' : 'Minimum cash'}
                  value={
                    mode === 'simple'
                      ? money(run.scenario.closing_balance)
                      : money(run.scenario.minimum_balance)
                  }
                  tone={
                    mode === 'simple' && run.scenario.closing_balance < run.baseline.closing_balance
                      ? 'warning'
                      : 'default'
                  }
                />
                <MetricCard
                  label={mode === 'simple' ? 'Cash impact vs normal' : 'First future reserve breach'}
                  value={
                    mode === 'simple'
                      ? money(run.scenario.closing_balance - run.baseline.closing_balance)
                      : dateAt(run.scenario.first_reserve_breach)
                  }
                  tone={
                    mode === 'simple'
                      ? run.scenario.closing_balance < run.baseline.closing_balance
                        ? 'danger'
                        : 'mint'
                      : run.scenario.first_reserve_breach !== null
                        ? 'warning'
                        : 'default'
                  }
                />
                <MetricCard
                  label={mode === 'simple' ? 'Lowest simulated cash' : 'Reserve gap'}
                  value={
                    mode === 'simple'
                      ? money(run.scenario.minimum_balance)
                      : money(run.scenario.reserve_gap)
                  }
                />
                <MetricCard
                  label={mode === 'simple' ? 'Shortage / Funding gap' : 'Funding gap'}
                  value={money(run.scenario.funding_gap)}
                  tone={run.scenario.funding_gap > 0 ? 'danger' : 'default'}
                />
                <MetricCard
                  label={mode === 'simple' ? 'Bills recommended to delay' : 'Optimized deferred principal'}
                  value={money(selected?.deferred)}
                />
              </div>

              {(run.scenario.funding_gap > 0 || run.scenario.reserve_gap > 0) && (
                <Banner tone="warning">
                  <strong>Recommended precautions:</strong>{' '}
                  {run.scenario.funding_gap > 0
                    ? `Cash shortage of ${money(run.scenario.funding_gap)} occurs under this shock. Follow up with your top customers (${run.major_customer ?? 'largest receivables'}) early, defer non-urgent supplier bills (${money(selected?.deferred ?? 0)} delayed in plan), or hold an extra ${money(run.scenario.funding_gap)} liquidity buffer.`
                    : `Minimum cash drops below your safety reserve by ${money(run.scenario.reserve_gap)}. Prioritize high-penalty supplier bills first using the Payment Planner.`}
                </Banner>
              )}

              {selected && !selected.feasible && (
                <Banner tone="danger" role="alert">
                  No feasible optimized payment schedule: {selected.status}. Dotted optimized
                  line, if present, is diagnostic only. Mandatory funding gap:{' '}
                  {money(selected.funding_gap)}.
                </Banner>
              )}

              <svg
                viewBox="0 0 720 225"
                className="chart-svg"
                role="img"
                aria-label="Baseline and hypothetical cash trajectories"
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
                  y1={y(run.scenario.reserve)}
                  y2={y(run.scenario.reserve)}
                  stroke="var(--secondary)"
                  strokeWidth="1.5"
                  strokeDasharray="5 4"
                />
                {chart.map((c) => (
                  <polyline
                    key={c.label}
                    points={c.points
                      .map((b, j) => `${60 + (j * 640) / Math.max(1, c.points.length - 1)},${y(b)}`)
                      .join(' ')}
                    stroke={c.color}
                    strokeDasharray={c.dash}
                    strokeWidth="2.2"
                    strokeLinejoin="round"
                    fill="none"
                  />
                ))}
                <text x="60" y="215" fill="var(--text-muted)" fontSize="11">
                  Day 0
                </text>
                <text
                  x="700"
                  y="215"
                  textAnchor="end"
                  fill="var(--text-muted)"
                  fontSize="11"
                >
                  Day {run.assumptions.horizon}
                </text>
              </svg>

              <div className="chart-legend" style={{ marginTop: 0 }}>
                {chart.map((c) => (
                  <span key={c.label} className="legend-item">
                    <span
                      className={`legend-swatch ${c.dash ? 'dashed' : ''}`}
                      style={
                        c.dash ? { color: c.color } : { backgroundColor: c.color }
                      }
                    />
                    {c.label}
                  </span>
                ))}
                <span className="legend-item">
                  <span
                    className="legend-swatch dashed"
                    style={{ color: 'var(--secondary)' }}
                  />
                  Scenario reserve
                </span>
              </div>

              <div className="table-scroll">
                <table>
                  <thead>
                    <tr>
                      <th>Metric</th>
                      <th className="num">Baseline</th>
                      <th className="num">Scenario</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(
                      [
                        'closing_balance',
                        'minimum_balance',
                        'reserve_gap',
                        'funding_gap',
                        'assumed_receipts',
                        'eligible_total',
                      ] as const
                    ).map((k) => (
                      <tr key={k}>
                        <td>{mode === 'simple' ? (TWIN_METRIC_LABELS[k] ?? formatLabel(k)) : formatLabel(k)}</td>
                        <td className="num">{money(run.baseline[k])}</td>
                        <td className="num">{money(run.scenario[k])}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </Card>

          {mode === 'research' ? (
          <Card
            title="Optimization comparison"
            subtitle={`Selected algorithm secondary status: ${selected?.secondary_status ?? '—'}. Primary optimality does not imply the lateness tie-break was proven optimal.`}
          >
            <div className="card-stack">
              <div className="table-scroll">
                <table>
                  <thead>
                    <tr>
                      <th>Case</th>
                      <th>Algorithm</th>
                      <th>Status</th>
                      <th className="num">Objective</th>
                      <th className="num">Deferred</th>
                      <th className="num">Minimum cash</th>
                      <th className="num">Funding gap</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(['baseline', 'scenario'] as const).flatMap((k) =>
                      run[k].results.map((r) => (
                        <tr key={k + r.algorithm}>
                          <td>{k}</td>
                          <td>{r.algorithm}</td>
                          <td>
                            <Badge tone={r.feasible ? 'positive' : 'danger'}>
                              {r.status}
                            </Badge>
                          </td>
                          <td className="num">{money(r.objective)}</td>
                          <td className="num">{money(r.deferred)}</td>
                          <td className="num">{money(r.minimum_balance)}</td>
                          <td className="num">{money(r.funding_gap)}</td>
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>

              <h4>Scenario schedule changes</h4>
              {selected?.feasible ? (
                <>
                  <div className="table-scroll">
                    <table>
                      <thead>
                        <tr>
                          <th>Invoice</th>
                          <th>Supplier</th>
                          <th>Baseline payment</th>
                          <th>Scenario payment</th>
                          <th className="num">Amount</th>
                          <th className="num">Penalty</th>
                          <th className="num">Discount</th>
                        </tr>
                      </thead>
                      <tbody>
                        {selected.schedule?.slice(page * 25, page * 25 + 25).map((s) => {
                          const b = baseline?.feasible
                            ? baseline.schedule?.find(
                                (i) => i.invoice_id === s.invoice_id
                              )
                            : undefined;
                          return (
                            <tr key={s.invoice_id}>
                              <td>{s.reference}</td>
                              <td>{s.supplier}</td>
                              <td>
                                {!b
                                  ? 'Not scheduled / unavailable'
                                  : b.payment_day === null
                                    ? 'Deferred'
                                    : dateAt(b.payment_day)}
                              </td>
                              <td>
                                {s.payment_day === null ? (
                                  <Badge tone="warning">Deferred</Badge>
                                ) : (
                                  dateAt(s.payment_day)
                                )}
                              </td>
                              <td className="num">{money(s.payment)}</td>
                              <td className="num">{money(s.penalty)}</td>
                              <td className="num">{money(s.discount)}</td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                  <Pagination
                    page={page}
                    totalItems={selected.schedule?.length ?? 0}
                    onPageChange={setPage}
                  />
                </>
              ) : (
                <Banner tone="warning">No feasible scenario schedule.</Banner>
              )}

              <small>
                Outside scenario horizon: {run.scenario.outside_horizon.length} invoices ·{' '}
                {money(run.scenario.outside_horizon.reduce((n, i) => n + i.amount, 0))}.
              </small>
            </div>
          </Card>
          ) : (
            <AdvancedDisclosure
              title="Advanced Insights — Solver comparison & schedule changes"
              subtitle="Inspect how FIFO, Greedy, and optimal scheduling behave under this stress scenario"
            >
              <div className="controls-row">
                <label style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
                  <span>Inspect solver</span>
                  <select
                    value={algorithm}
                    onChange={(e) => {
                      setAlgorithm(e.target.value);
                      setPage(0);
                    }}
                  >
                    {['FIFO', 'Greedy', 'CBC MILP'].map((k) => (
                      <option key={k} value={k}>
                        {k}
                      </option>
                    ))}
                  </select>
                </label>
              </div>
              <div className="table-scroll">
                <table>
                  <thead>
                    <tr>
                      <th>Case</th>
                      <th>Method</th>
                      <th>Status</th>
                      <th className="num">Deferred</th>
                      <th className="num">Lowest cash</th>
                      <th className="num">Funding gap</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(['baseline', 'scenario'] as const).flatMap((k) =>
                      run[k].results.map((res) => (
                        <tr key={k + res.algorithm}>
                          <td>{k === 'baseline' ? 'Normal' : 'Simulated'}</td>
                          <td>{res.algorithm}</td>
                          <td>
                            <Badge tone={res.feasible ? 'positive' : 'danger'}>
                              {res.status}
                            </Badge>
                          </td>
                          <td className="num">{money(res.deferred)}</td>
                          <td className="num">{money(res.minimum_balance)}</td>
                          <td className="num">{money(res.funding_gap)}</td>
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>
            </AdvancedDisclosure>
          )}

          {comparison && (
            <Card
              title={`Compare saved snapshot: ${comparison.name}`}
              subtitle="Different as-of dates or assumptions may make comparisons non-equivalent."
              actions={
                <button
                  type="button"
                  className="secondary sm"
                  onClick={() => setComparison(null)}
                >
                  Clear comparison
                </button>
              }
            >
              <div className="table-scroll">
                <table>
                  <thead>
                    <tr>
                      <th>Metric</th>
                      <th className="num">Current result</th>
                      <th className="num">Saved result ({comparison.as_of})</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(
                      [
                        'closing_balance',
                        'minimum_balance',
                        'reserve_gap',
                        'funding_gap',
                      ] as const
                    ).map((k) => (
                      <tr key={k}>
                        <td>{formatLabel(k)}</td>
                        <td className="num">{money(run.scenario[k])}</td>
                        <td className="num">{money(comparison.scenario[k])}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>
          )}

          {mode === 'research' ? (
            <Card title="Assumptions and limitations">
              <div className="card-stack">
                {run.warnings.map((w) => (
                  <Banner key={w} tone="neutral">
                    {w}
                  </Banner>
                ))}
              </div>
            </Card>
          ) : (
            <AdvancedDisclosure
              title="Simulation notes & assumptions"
              subtitle="How baseline and shock assumptions are applied"
            >
              <div className="card-stack">
                {run.warnings.map((w) => (
                  <Banner key={w} tone="neutral">
                    {w}
                  </Banner>
                ))}
              </div>
            </AdvancedDisclosure>
          )}
        </>
      )}
    </section>
  );
}
