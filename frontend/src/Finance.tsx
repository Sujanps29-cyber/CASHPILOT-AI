import React, { useEffect, useState, type FormEvent } from 'react';
import Advanced from './Advanced';
import Analytics from './Analytics';
import DataScience from './DataScience';
import Forecast from './Forecast';
import Maintenance from './Maintenance';
import Optimization from './Optimization';
import Predictions from './Predictions';
import Review2 from './Review2';
import Twin from './Twin';
import { API_BASE, type RequestFn } from './api';
import {
  IconCustomers,
  IconDownload,
  IconInvoices,
  IconSearch,
  IconSuppliers,
  IconTransactions,
} from './components/Icons';
import {
  Badge,
  Banner,
  Card,
  EmptyState,
  HelpBox,
  MetricCard,
  PageHeader,
  TermTooltip,
} from './components/ui';
import type {
  AppMode,
  Business,
  Entry,
  FinanceData,
  Invoice,
  Party,
  TabId,
} from './types';
import { formatCompactNumber, formatMoney, localTodayISO, toDecimalInput } from './utils/format';

type Props = {
  business: Business;
  tab: TabId;
  mode: AppMode;
  onTabChange: (tab: TabId) => void;
  onToggleMode: () => void;
  onAddBusiness: () => void;
  onCreateDemo: () => void;
  request: RequestFn;
  minor: (v: string) => number;
};

function statusTone(status: string): 'positive' | 'warning' | 'danger' | 'neutral' {
  const s = status.toLowerCase();
  if (s === 'paid' || s === 'settled') return 'positive';
  if (s === 'overdue') return 'danger';
  if (s === 'partial') return 'warning';
  return 'neutral';
}

export default function Finance({
  business,
  tab,
  mode,
  onTabChange,
  onToggleMode,
  onAddBusiness,
  onCreateDemo,
  request,
  minor,
}: Props) {
  const [data, setData] = useState<FinanceData | null>(null);
  const [dashForecast, setDashForecast] = useState<any>(null);
  const [dashHealth, setDashHealth] = useState<any>(null);
  const [dashModel, setDashModel] = useState<any>(null);
  const [expandChart, setExpandChart] = useState(false);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [query, setQuery] = useState('');
  const [edit, setEdit] = useState<Party | Invoice | Entry | null>(null);
  const [pay, setPay] = useState<Invoice | null>(null);
  const [notice, setNotice] = useState('');

  const base = `/business/${business.id}`;
  const today = localTodayISO();
  const money = (v: number) => formatMoney(v, business.currency);

  const load = async () => setData(await request<FinanceData>(`${base}/finance`));

  useEffect(() => {
    setEdit(null);
    setPay(null);
    setQuery('');
    setNotice('');
    setError('');
    setDashForecast(null);
    setDashHealth(null);
    setDashModel(null);
    load().catch((e) => setError(e instanceof Error ? e.message : 'Failed to load financial records'));
  }, [business.id]);

  useEffect(() => {
    if (tab !== 'Overview' || !data) return;
    let active = true;
    Promise.allSettled([
      request<any>(`${base}/forecast?horizon=30`),
      request<any>(`${base}/maintenance`),
      request<any>(`${base}/ml/model`),
    ]).then(([fRes, mRes, modRes]) => {
      if (!active) return;
      if (fRes.status === 'fulfilled') setDashForecast(fRes.value);
      if (mRes.status === 'fulfilled') setDashHealth(mRes.value);
      if (modRes.status === 'fulfilled') setDashModel(modRes.value);
    });
    return () => {
      active = false;
    };
  }, [business.id, tab, data?.invoices.length, data?.transactions.length]);

  useEffect(() => {
    setEdit(null);
    setPay(null);
    setQuery('');
    setNotice('');
  }, [tab]);

  async function action(fn: () => Promise<unknown>) {
    setBusy(true);
    setError('');
    setNotice('');
    try {
      await fn();
      await load();
      setEdit(null);
      setPay(null);
      setNotice('Saved successfully.');
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Request failed');
    } finally {
      setBusy(false);
    }
  }

  function submit(e: FormEvent<HTMLFormElement>, collection: string) {
    e.preventDefault();
    const form = e.currentTarget;
    const f = new FormData(form);
    const s = (k: string) => String(f.get(k));

    void action(async () => {
      let body: unknown;
      if (collection === 'parties') {
        body = {
          kind: tab === 'Customers' ? 'customer' : 'supplier',
          name: s('name'),
          terms: Number(s('terms')),
          priority: Number(s('priority')),
        };
      } else if (collection === 'invoices') {
        body = {
          party_id: Number(s('party_id')),
          reference: s('reference'),
          amount: minor(s('amount')),
          issue_date: s('issue_date'),
          due_date: s('due_date'),
        };
      } else if (collection === 'payments') {
        body = {
          reference: s('reference'),
          amount: minor(s('amount')),
          day: s('day'),
        };
      } else {
        body = {
          reference: s('reference'),
          direction: s('direction'),
          amount: minor(s('amount')),
          day: s('day'),
          category: s('category'),
        };
      }

      const path =
        collection === 'payments'
          ? `${base}/invoices/${pay!.id}/payments`
          : `${base}/${collection}${edit ? `/${edit.id}` : ''}`;

      await request(path, edit ? 'PATCH' : 'POST', body);
      form.reset();
    });
  }

  const remove = (collection: string, id: number) => {
    if (window.confirm('Delete this record?')) {
      void action(() => request(`${base}/${collection}/${id}`, 'DELETE'));
    }
  };

  const match = (value: string) => value.toLowerCase().includes(query.toLowerCase());
  const p = edit as Party | null;
  const inv = edit as Invoice | null;
  const tx = edit as Entry | null;

  const renderRowActions = (
    collection: string,
    row: Party | Invoice | Entry,
    locked = false
  ) =>
    !locked ? (
      <>
        <button
          type="button"
          className="secondary sm"
          disabled={busy}
          onClick={() => {
            setEdit(row);
            setPay(null);
          }}
        >
          Edit
        </button>
        <button
          type="button"
          className="danger-ghost sm"
          disabled={busy}
          onClick={() => remove(collection, row.id)}
        >
          Delete
        </button>
      </>
    ) : null;

  if (!data) {
    return error ? (
      <Banner tone="danger" role="alert">
        {error}
      </Banner>
    ) : (
      <Card>
        <p role="status">Loading financial records…</p>
      </Card>
    );
  }

  if (tab === 'Data Science') {
    return <DataScience request={request} />;
  }
  if (tab === 'Maintenance') {
    return <Maintenance key={business.id} business={business} request={request} />;
  }
  if (tab === 'Review 2') {
    return <Review2 key={business.id} business={business} request={request} onTabChange={onTabChange} />;
  }
  if (tab === 'Advanced') {
    return <Advanced key={business.id} business={business} request={request} />;
  }
  if (tab === 'Digital Twin') {
    return <Twin key={business.id} business={business} mode={mode} request={request} />;
  }
  if (tab === 'Optimization') {
    return <Optimization key={business.id} business={business} mode={mode} request={request} />;
  }
  if (tab === 'Forecasting') {
    return <Forecast key={business.id} business={business} mode={mode} request={request} />;
  }
  if (tab === 'AI Predictions') {
    return <Predictions key={business.id} business={business} mode={mode} request={request} />;
  }
  if (tab === 'Analytics') {
    return <Analytics business={business} request={request} />;
  }

  const reserveHealthy = data.metrics.balance >= business.reserve;
  const netWorkingPosition =
    data.metrics.balance + data.metrics.receivable - data.metrics.payable;
  const customerCount = data.parties.filter((x) => x.kind === 'customer').length;
  const supplierCount = data.parties.filter((x) => x.kind === 'supplier').length;
  const openInvoiceCount = data.invoices.filter((x) => x.outstanding > 0).length;
  const settledInvoiceCount = data.invoices.filter((x) => x.outstanding === 0).length;
  const openInvoices = data.invoices
    .filter((x) => x.outstanding > 0)
    .sort((a, b) => a.due_date.localeCompare(b.due_date))
    .slice(0, 5);
  const recentTransactions = [...data.transactions]
    .sort((a, b) => b.day.localeCompare(a.day) || b.id - a.id)
    .slice(0, 5);

  const filteredParties = data.parties.filter(
    (x) => x.kind === (tab === 'Customers' ? 'customer' : 'supplier') && match(x.name)
  );
  const filteredInvoices = data.invoices.filter((x) =>
    match(`${x.reference} ${x.party_name} ${x.status}`)
  );
  const filteredTransactions = data.transactions.filter((x) =>
    match(`${x.reference} ${x.category} ${x.direction}`)
  );

  return (
    <section className="card-stack">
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

      {tab === 'Overview' && (() => {
        const expectedScenario = dashForecast?.scenarios?.expected;
        const optimisticScenario = dashForecast?.scenarios?.optimistic;
        const stressScenario = dashForecast?.scenarios?.stress;
        const hasOperationalRecords = data.invoices.length > 0 || data.transactions.length > 0;
        const expectedClosing = expectedScenario?.closing_balance;
        const expectedWarning = dashHealth?.early_warnings?.find((w: any) => w.scenario === 'expected' && w.horizon === 30);
        const stressWarning = dashHealth?.early_warnings?.find((w: any) => w.scenario === 'stress' && w.horizon === 30);

        let healthLabel: 'Healthy' | 'Needs Attention' | 'At Risk' = 'Healthy';
        let healthTone: 'positive' | 'warning' | 'danger' = 'positive';
        let healthExplanation = 'Your business currently has sufficient cash above your safety reserve.';
        if (!reserveHealthy || (expectedWarning?.funding_gap ?? 0) > 0 || (stressWarning?.funding_gap ?? 0) > 0) {
          healthLabel = 'At Risk';
          healthTone = 'danger';
          healthExplanation = !reserveHealthy
            ? 'Available cash is currently below your minimum safety reserve.'
            : 'Upcoming payments may exceed available cash under expected or stress conditions.';
        } else if ((expectedWarning?.reserve_gap ?? 0) > 0 || (stressWarning?.reserve_gap ?? 0) > 0 || data.metrics.overdue > 0) {
          healthLabel = 'Needs Attention';
          healthTone = 'warning';
          healthExplanation = (expectedWarning?.reserve_gap ?? 0) > 0 || (stressWarning?.reserve_gap ?? 0) > 0
            ? 'Your projected cash may fall below your minimum safety reserve within the next 30 days.'
            : 'You have overdue customer invoices that should be followed up.';
        }

        const expectedPoints: { date: string; balance: number }[] = expectedScenario?.points ?? [];
        const optPoints: { date: string; balance: number }[] = optimisticScenario?.points ?? [];
        const strPoints: { date: string; balance: number }[] = stressScenario?.points ?? [];
        const chartVals = expectedPoints.length
          ? [
              data.metrics.balance,
              business.reserve,
              ...expectedPoints.map((p) => p.balance),
              ...(expandChart ? [...optPoints.map((p) => p.balance), ...strPoints.map((p) => p.balance)] : []),
            ]
          : [0, 1];
        const cLo = Math.min(0, ...chartVals);
        const cHi = Math.max(1, ...chartVals);
        const cx = (i: number) => 68 + (630 * i) / Math.max(1, expectedPoints.length - 1);
        const cy = (v: number) => 16 + (165 * (cHi - v)) / (cHi - cLo || 1);
        const shortageDates = expectedPoints
          .map((p, idx) => ({ ...p, idx }))
          .filter((p) => p.balance < business.reserve);

        return (
        <>
          <PageHeader
            eyebrow={mode === 'simple' ? 'Workspace' : 'Financial Workspace'}
            title={mode === 'simple' ? `${business.name} — Dashboard` : business.name}
            subtitle={`${business.industry} · Minimum safety reserve ${money(business.reserve)} · ${business.horizon}-day planning horizon`}
          />

          <HelpBox>
            This dashboard summarizes how much money your business has right now, what customers owe you, what bills you need to pay, and whether your cash balance could dip below your safety reserve in the next 30 days.
          </HelpBox>

          {/* Section A — Financial summary */}
          <div className="metrics-grid" style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(210px, 1fr))' }}>
            <MetricCard
              label="Available cash"
              value={money(data.metrics.balance)}
              tone={reserveHealthy ? 'mint' : 'warning'}
              hint={`Safety reserve: ${money(business.reserve)}`}
            />
            <MetricCard
              label={
                <TermTooltip
                  term="Money to receive"
                  definition="Accounts Receivable — money customers owe your business for unpaid invoices."
                />
              }
              value={money(data.metrics.receivable)}
              hint={data.metrics.overdue > 0 ? `${money(data.metrics.overdue)} overdue` : 'All open customer invoices'}
            />
            <MetricCard
              label={
                <TermTooltip
                  term="Money to pay"
                  definition="Accounts Payable — money your business owes suppliers for open bills."
                />
              }
              value={money(data.metrics.payable)}
              hint="Open supplier bills"
            />
            <MetricCard
              label="Expected cash balance (30d)"
              value={hasOperationalRecords && expectedClosing !== undefined ? money(expectedClosing) : '—'}
              tone={expectedClosing !== undefined && expectedClosing < business.reserve ? 'warning' : 'default'}
              hint={hasOperationalRecords ? 'Based on current 30-day expected forecast' : 'Add invoices or transactions first'}
            />
          </div>

          {/* Section B — Financial health & Section E — Quick actions */}
          <div className="split-grid">
            <Card
              title="Financial health"
              subtitle="Derived directly from your cash balance, overdue invoices, and 30-day reserve rules"
              actions={<Badge tone={healthTone}>{healthLabel}</Badge>}
            >
              <div className="card-stack">
                <p>{healthExplanation}</p>
                <div className="controls-row">
                  <Badge tone="neutral">Overdue receivables: {money(data.metrics.overdue)}</Badge>
                  {expectedScenario?.first_reserve_breach && (
                    <Badge tone="warning">
                      First reserve dip: {expectedScenario.first_reserve_breach}
                    </Badge>
                  )}
                </div>
              </div>
            </Card>

            <Card
              title="Quick actions"
              subtitle="Jump straight to the next financial decision"
            >
              <div className="quick-links-list">
                <button type="button" className="quick-link-row" onClick={() => onTabChange('AI Predictions')}>
                  <span className="quick-link-copy">
                    <strong>View predicted payments</strong>
                    <small>See when customers are likely to pay open invoices</small>
                  </span>
                  <small>Open →</small>
                </button>
                <button type="button" className="quick-link-row" onClick={() => onTabChange('Invoices')}>
                  <span className="quick-link-copy">
                    <strong>View upcoming bills</strong>
                    <small>Review customer receivables and supplier bills due soon</small>
                  </span>
                  <small>Open →</small>
                </button>
                <button type="button" className="quick-link-row" onClick={() => onTabChange('Optimization')}>
                  <span className="quick-link-copy">
                    <strong>Plan supplier payments</strong>
                    <small>Generate a cash-safe bill payment schedule</small>
                  </span>
                  <small>Open →</small>
                </button>
                <button type="button" className="quick-link-row" onClick={() => onTabChange('Digital Twin')}>
                  <span className="quick-link-copy">
                    <strong>Simulate an emergency expense</strong>
                    <small>Test what happens if payments are delayed or costs spike</small>
                  </span>
                  <small>Open →</small>
                </button>
              </div>
            </Card>
          </div>

          {/* Section C — Cash flow preview */}
          <Card
            title="30-day cash flow preview"
            subtitle="Expected cash balance compared against your minimum safety reserve"
            actions={
              expectedPoints.length > 0 && (
                <button
                  type="button"
                  className="secondary sm"
                  onClick={() => setExpandChart((v) => !v)}
                >
                  {expandChart ? 'Hide optimistic & stress' : 'Expand scenarios'}
                </button>
              )
            }
          >
            {!hasOperationalRecords ? (
              <Banner tone="warning">
                {dashModel
                  ? 'This business has a trained research model but no operational invoices. Financial forecasting requires operational invoice and transaction records.'
                  : 'No operational invoices or transactions recorded yet. Add invoices or create a synthetic demo business to see a 30-day cash flow preview.'}
              </Banner>
            ) : !expectedPoints.length ? (
              <p role="status">Loading 30-day cash flow preview…</p>
            ) : (
              <div className="card-stack">
                <svg viewBox="0 0 720 215" className="chart-svg" role="img" aria-label="30-day cash flow preview">
                  {[0, 0.5, 1].map((t) => {
                    const val = cLo + (cHi - cLo) * t;
                    const py = cy(val);
                    return (
                      <g key={t}>
                        <line x1="68" x2="698" y1={py} y2={py} stroke="var(--border)" strokeWidth="1" />
                        <text x="62" y={py + 4} textAnchor="end" fontSize="10" fill="var(--text-muted)" className="tabular">
                          {formatCompactNumber(val / 100)}
                        </text>
                      </g>
                    );
                  })}
                  <line
                    x1="68"
                    x2="698"
                    y1={cy(business.reserve)}
                    y2={cy(business.reserve)}
                    stroke="var(--secondary)"
                    strokeDasharray="5 4"
                    strokeWidth="1.6"
                  />
                  {expandChart && optPoints.length > 0 && (
                    <polyline
                      fill="none"
                      stroke="var(--positive)"
                      strokeWidth="1.8"
                      strokeOpacity="0.85"
                      points={optPoints.map((p, i) => `${cx(i)},${cy(p.balance)}`).join(' ')}
                    />
                  )}
                  {expandChart && strPoints.length > 0 && (
                    <polyline
                      fill="none"
                      stroke="var(--danger)"
                      strokeWidth="1.8"
                      strokeOpacity="0.85"
                      points={strPoints.map((p, i) => `${cx(i)},${cy(p.balance)}`).join(' ')}
                    />
                  )}
                  <polyline
                    fill="none"
                    stroke="var(--primary)"
                    strokeWidth="2.6"
                    points={expectedPoints.map((p, i) => `${cx(i)},${cy(p.balance)}`).join(' ')}
                  />
                  {shortageDates.map((p) => (
                    <circle key={p.date} cx={cx(p.idx)} cy={cy(p.balance)} r="3.6" fill="var(--danger)">
                      <title>{`Reserve shortage on ${p.date}: ${money(p.balance)}`}</title>
                    </circle>
                  ))}
                  <text x="68" y="202" fontSize="10" fill="var(--text-muted)">
                    {expectedPoints[0]?.date}
                  </text>
                  <text x="698" y="202" textAnchor="end" fontSize="10" fill="var(--text-muted)">
                    {expectedPoints[expectedPoints.length - 1]?.date}
                  </text>
                </svg>
                <div className="chart-legend">
                  <span className="legend-item">
                    <span className="legend-swatch" style={{ background: 'var(--primary)' }} />
                    Expected cash balance
                  </span>
                  <span className="legend-item">
                    <span className="legend-swatch dashed" style={{ color: 'var(--secondary)' }} />
                    Minimum safety reserve ({money(business.reserve)})
                  </span>
                  {shortageDates.length > 0 && (
                    <span className="legend-item" style={{ color: 'var(--danger)' }}>
                      ● {shortageDates.length} day(s) below reserve
                    </span>
                  )}
                  {expandChart && (
                    <>
                      <span className="legend-item">
                        <span className="legend-swatch" style={{ background: 'var(--positive)' }} />
                        Optimistic
                      </span>
                      <span className="legend-item">
                        <span className="legend-swatch" style={{ background: 'var(--danger)' }} />
                        Stress
                      </span>
                    </>
                  )}
                </div>
              </div>
            )}
          </Card>

          {/* Section D — Recommended actions */}
          {dashHealth?.actions?.length > 0 && (
            <Card title="Recommended actions" subtitle="Generated from your actual ledger balances and reserve forecast">
              <div className="card-stack">
                {dashHealth.actions.map((act: any, idx: number) => (
                  <Banner
                    key={idx}
                    tone={act.priority === 'high' ? 'danger' : act.priority === 'warning' ? 'warning' : 'mint'}
                  >
                    <strong>{act.priority.toUpperCase()}:</strong> {act.message}
                    {act.amount > 0 ? ` (${money(act.amount)})` : ''}
                  </Banner>
                ))}
              </div>
            </Card>
          )}

          <div className="split-grid">
            <Card
              title="Open invoices requiring attention"
              subtitle="Earliest due receivables and payables"
              actions={
                <button
                  type="button"
                  className="ghost sm"
                  onClick={() => onTabChange('Invoices')}
                >
                  View all invoices
                </button>
              }
            >
              {openInvoices.length === 0 ? (
                <EmptyState
                  icon={<IconInvoices size={18} />}
                  title="No open invoices"
                  description="All recorded invoices are settled, or no invoices have been created yet."
                  action={
                    <button
                      type="button"
                      className="secondary sm"
                      onClick={() => onTabChange('Invoices')}
                    >
                      Manage invoices
                    </button>
                  }
                />
              ) : (
                <div className="table-scroll">
                  <table>
                    <thead>
                      <tr>
                        <th>Invoice</th>
                        <th>Party</th>
                        <th>Due</th>
                        <th className="num">Outstanding</th>
                        <th>Status</th>
                      </tr>
                    </thead>
                    <tbody>
                      {openInvoices.map((item) => (
                        <tr key={item.id}>
                          <td>{item.reference}</td>
                          <td>{item.party_name}</td>
                          <td>{item.due_date}</td>
                          <td className="num">{money(item.outstanding)}</td>
                          <td>
                            <Badge tone={statusTone(item.status)}>{item.status}</Badge>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </Card>

            <Card
              title="Working capital & ledger summary"
              subtitle="Derived directly from current ledger balances and directory records"
            >
              <dl className="kv-list">
                <dt>Net cash + receivables − payables</dt>
                <dd>{money(netWorkingPosition)}</dd>
                <dt>Reserve headroom</dt>
                <dd>{money(data.metrics.balance - business.reserve)}</dd>
                <dt>Opening cash ({business.opening_date})</dt>
                <dd>{money(business.opening_balance)}</dd>
                <dt>Customers / Suppliers</dt>
                <dd>{customerCount} / {supplierCount}</dd>
                <dt>Open / Settled invoices</dt>
                <dd>{openInvoiceCount} / {settledInvoiceCount}</dd>
                <dt>Posted transactions</dt>
                <dd>{data.transactions.length}</dd>
              </dl>
            </Card>
          </div>
        </>
        );
      })()}

      {tab === 'Business Settings' && (
        <>
          <PageHeader
            eyebrow="Workspace Settings"
            title="Business Settings"
            subtitle="Inspect your active business configuration, create a synthetic demo business, or switch application modes."
          />
          <HelpBox>
            This screen shows your active business profile and lets you switch between Simple Mode (for everyday financial planning) and Research Mode (for Data Science, ML training, and academic evaluation).
          </HelpBox>
          <div className="split-grid">
            <Card title="Active business profile" subtitle={`Business ID #${business.id}`}>
              <dl className="kv-list">
                <dt>Name</dt><dd>{business.name}</dd>
                <dt>Industry</dt><dd>{business.industry}</dd>
                <dt>Size</dt><dd>{business.size}</dd>
                <dt>Currency</dt><dd>{business.currency}</dd>
                <dt>Opening balance</dt><dd>{money(business.opening_balance)}</dd>
                <dt>Opening date</dt><dd>{business.opening_date}</dd>
                <dt><TermTooltip term="Minimum cash reserve" definition="Money you want to keep available for emergencies." /></dt>
                <dd>{money(business.reserve)}</dd>
                <dt>Default horizon</dt><dd>{business.horizon} days</dd>
              </dl>
            </Card>
            <Card title="Workspace actions" subtitle="Safe non-destructive actions">
              <div className="card-stack">
                <button type="button" onClick={onAddBusiness}>
                  Add new business
                </button>
                <button type="button" className="secondary" onClick={onCreateDemo}>
                  Create separate synthetic demo business
                </button>
                <button type="button" className="secondary" onClick={onToggleMode}>
                  {mode === 'simple' ? 'Switch to Research Mode' : 'Switch to Simple Mode'}
                </button>
              </div>
            </Card>
          </div>
        </>
      )}

      {(tab === 'Customers' || tab === 'Suppliers') && (
        <>
          <PageHeader
            eyebrow="Operations & Directory"
            title={tab}
            subtitle={
              tab === 'Customers'
                ? 'Manage customer payment terms and priority weighting for collection scoring.'
                : 'Manage supplier payment terms and priority levels used in schedule optimization.'
            }
          />

          <Card
            title={`${edit ? 'Edit' : 'Add'} ${tab === 'Customers' ? 'customer' : 'supplier'}`}
          >
            <form
              key={tab + String(edit?.id)}
              className="form-stack"
              onSubmit={(e) => submit(e, 'parties')}
            >
              <div className="form-grid">
                <label>
                  Name
                  <input
                    name="name"
                    required
                    defaultValue={p?.name}
                    placeholder={tab === 'Customers' ? 'Customer name' : 'Supplier name'}
                  />
                </label>
                <label>
                  Payment terms (days)
                  <input
                    name="terms"
                    type="number"
                    min="0"
                    max="365"
                    defaultValue={p?.terms ?? 30}
                    required
                  />
                </label>
                <label>
                  Priority (5 highest)
                  <input
                    name="priority"
                    type="number"
                    min="1"
                    max="5"
                    defaultValue={p?.priority ?? 3}
                    required
                  />
                </label>
              </div>
              <div className="controls-row">
                <button type="submit" disabled={busy}>
                  Save
                </button>
                {edit && (
                  <button
                    type="button"
                    className="secondary"
                    onClick={() => setEdit(null)}
                  >
                    Cancel
                  </button>
                )}
              </div>
            </form>
          </Card>

          <div className="filter-bar">
            <label className="search-field">
              Search records
              <IconSearch size={15} className="search-icon" />
              <input
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder={`Filter ${tab.toLowerCase()} by name…`}
              />
            </label>
            <small className="tabular">{filteredParties.length} records</small>
          </div>

          {filteredParties.length === 0 ? (
            <EmptyState
              icon={tab === 'Customers' ? <IconCustomers size={18} /> : <IconSuppliers size={18} />}
              title={`No ${tab.toLowerCase()} found`}
              description={
                query
                  ? 'No entries match your search filter.'
                  : `Add your first ${tab === 'Customers' ? 'customer' : 'supplier'} above to begin creating invoices.`
              }
            />
          ) : (
            <div className="table-card">
              <div className="table-scroll">
                <table>
                  <thead>
                    <tr>
                      <th>Name</th>
                      <th className="num">Terms (days)</th>
                      <th className="num">Priority</th>
                      <th>Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {filteredParties.map((row) => (
                      <tr key={row.id}>
                        <td>{row.name}</td>
                        <td className="num">{row.terms}</td>
                        <td className="num">
                          <Badge tone={row.priority >= 4 ? 'mint' : 'neutral'}>
                            P{row.priority}
                          </Badge>
                        </td>
                        <td className="actions-cell">{renderRowActions('parties', row)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </>
      )}

      {tab === 'Invoices' && (
        <>
          <PageHeader
            eyebrow="Operations & Ledger"
            title="Invoices"
            subtitle="Track customer receivables, supplier payables, and actual cash settlements."
          />

          {pay ? (
            <Card
              title={`Record payment · ${pay.reference}`}
              subtitle={`Outstanding balance: ${money(pay.outstanding)} (${pay.party_name})`}
            >
              <form
                key={`pay${pay.id}`}
                className="form-stack"
                onSubmit={(e) => submit(e, 'payments')}
              >
                <div className="form-grid">
                  <label>
                    Payment reference
                    <input name="reference" required placeholder="PAY-001" />
                  </label>
                  <label>
                    Amount
                    <input
                      name="amount"
                      required
                      inputMode="decimal"
                      defaultValue={toDecimalInput(pay.outstanding)}
                    />
                  </label>
                  <label>
                    Payment date
                    <input name="day" type="date" defaultValue={today} required />
                  </label>
                </div>
                <div className="controls-row">
                  <button type="submit" disabled={busy}>
                    Record payment
                  </button>
                  <button
                    type="button"
                    className="secondary"
                    onClick={() => setPay(null)}
                  >
                    Cancel
                  </button>
                </div>
              </form>
            </Card>
          ) : (
            <Card title={`${edit ? 'Edit' : 'Add'} invoice`}>
              <form
                key={`invoice${String(edit?.id)}`}
                className="form-stack"
                onSubmit={(e) => submit(e, 'invoices')}
              >
                <div className="form-grid">
                  <label>
                    Customer / supplier
                    <select
                      name="party_id"
                      required
                      defaultValue={inv?.party_id ?? ''}
                    >
                      <option value="">Select party</option>
                      {data.parties.map((party) => (
                        <option key={party.id} value={party.id}>
                          {party.name} ({party.kind})
                        </option>
                      ))}
                    </select>
                  </label>
                  <label>
                    Reference
                    <input
                      name="reference"
                      required
                      defaultValue={inv?.reference}
                      placeholder="INV-1001"
                    />
                  </label>
                  <label>
                    Amount
                    <input
                      name="amount"
                      inputMode="decimal"
                      required
                      defaultValue={toDecimalInput(inv?.amount)}
                    />
                  </label>
                  <label>
                    Issue date
                    <input
                      name="issue_date"
                      type="date"
                      defaultValue={inv?.issue_date ?? today}
                      required
                    />
                  </label>
                  <label>
                    Due date
                    <input
                      name="due_date"
                      type="date"
                      defaultValue={inv?.due_date ?? today}
                      required
                    />
                  </label>
                </div>
                <div className="controls-row">
                  <button type="submit" disabled={busy || !data.parties.length}>
                    Save invoice
                  </button>
                  {edit && (
                    <button
                      type="button"
                      className="secondary"
                      onClick={() => setEdit(null)}
                    >
                      Cancel
                    </button>
                  )}
                  {!data.parties.length && (
                    <small>Add a customer or supplier first to create an invoice.</small>
                  )}
                </div>
              </form>
            </Card>
          )}

          <div className="filter-bar">
            <label className="search-field">
              Search records
              <IconSearch size={15} className="search-icon" />
              <input
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Filter by reference, party, or status…"
              />
            </label>
            <small className="tabular">{filteredInvoices.length} invoices</small>
          </div>

          {filteredInvoices.length === 0 ? (
            <EmptyState
              icon={<IconInvoices size={18} />}
              title="No matching invoices"
              description={
                query
                  ? 'Try clearing or adjusting your search query.'
                  : 'Create an invoice above once at least one customer or supplier exists.'
              }
            />
          ) : (
            <div className="table-card">
              <div className="table-scroll">
                <table>
                  <thead>
                    <tr>
                      <th>Invoice</th>
                      <th>Party</th>
                      <th>Due</th>
                      <th className="num">Amount</th>
                      <th className="num">Outstanding</th>
                      <th>Status</th>
                      <th>Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {filteredInvoices.map((row) => (
                      <tr key={row.id}>
                        <td>{row.reference}</td>
                        <td>
                          {row.party_name} <small>({row.kind})</small>
                        </td>
                        <td>{row.due_date}</td>
                        <td className="num">{money(row.amount)}</td>
                        <td className="num">{money(row.outstanding)}</td>
                        <td>
                          <Badge tone={statusTone(row.status)}>{row.status}</Badge>
                        </td>
                        <td className="actions-cell">
                          {row.outstanding > 0 && (
                            <button
                              type="button"
                              className="sm"
                              disabled={busy}
                              onClick={() => {
                                setPay(row);
                                setEdit(null);
                              }}
                            >
                              Record payment
                            </button>
                          )}
                          {renderRowActions('invoices', row, row.paid > 0)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </>
      )}

      {tab === 'Transactions' && (
        <>
          <PageHeader
            eyebrow="Operations & Ledger"
            title="Transactions"
            subtitle="Record standalone operating inflows and outflows, or import and export CSV ledgers."
            actions={
              <a
                className="btn secondary sm"
                href={`${API_BASE}${base}/transactions/export`}
                download
              >
                <IconDownload size={14} />
                <span>Export ledger CSV</span>
              </a>
            }
          />

          <div className="split-grid">
            <Card title={`${edit ? 'Edit' : 'Add'} transaction`}>
              <form
                key={`tx${String(edit?.id)}`}
                className="form-stack"
                onSubmit={(e) => submit(e, 'transactions')}
              >
                <div className="form-grid">
                  <label>
                    Reference
                    <input
                      name="reference"
                      required
                      defaultValue={tx?.reference}
                      placeholder="TXN-001"
                    />
                  </label>
                  <label>
                    Direction
                    <select name="direction" defaultValue={tx?.direction ?? 'inflow'}>
                      <option value="inflow">Inflow</option>
                      <option value="outflow">Outflow</option>
                    </select>
                  </label>
                  <label>
                    Amount
                    <input
                      name="amount"
                      required
                      inputMode="decimal"
                      defaultValue={toDecimalInput(tx?.amount)}
                    />
                  </label>
                  <label>
                    Date
                    <input
                      name="day"
                      type="date"
                      required
                      defaultValue={tx?.day ?? today}
                    />
                  </label>
                  <label>
                    Category
                    <input
                      name="category"
                      required
                      defaultValue={tx?.category}
                      placeholder="Payroll, Rent, Sales…"
                    />
                  </label>
                </div>
                <div className="controls-row">
                  <button type="submit" disabled={busy}>
                    Save transaction
                  </button>
                  {edit && (
                    <button
                      type="button"
                      className="secondary"
                      onClick={() => setEdit(null)}
                    >
                      Cancel
                    </button>
                  )}
                </div>
              </form>
            </Card>

            <Card
              title="Bulk CSV import"
              subtitle="Import standalone transaction entries (minor units; excludes invoice settlements)."
            >
              <div className="form-stack">
                <label>
                  Select CSV file
                  <input
                    type="file"
                    accept=".csv,text/csv"
                    disabled={busy}
                    onChange={(e) => {
                      const file = e.target.files?.[0];
                      e.target.value = '';
                      if (file) {
                        void action(async () => {
                          if (file.size > 1000000) throw new Error('CSV too large');
                          await request(`${base}/transactions/import`, 'POST', {
                            text: await file.text(),
                          });
                        });
                      }
                    }}
                  />
                </label>
                <Banner tone="neutral">
                  Required headers: <code>reference,direction,amount,day,category</code>
                </Banner>
              </div>
            </Card>
          </div>

          <div className="filter-bar">
            <label className="search-field">
              Search records
              <IconSearch size={15} className="search-icon" />
              <input
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Filter by reference, category, or direction…"
              />
            </label>
            <small className="tabular">{filteredTransactions.length} transactions</small>
          </div>

          {filteredTransactions.length === 0 ? (
            <EmptyState
              icon={<IconTransactions size={18} />}
              title="No matching transactions"
              description={
                query
                  ? 'No transactions match your search filter.'
                  : 'Add a standalone transaction or import a CSV ledger above.'
              }
            />
          ) : (
            <div className="table-card">
              <div className="table-scroll">
                <table>
                  <thead>
                    <tr>
                      <th>Reference</th>
                      <th>Date</th>
                      <th>Direction</th>
                      <th className="num">Amount</th>
                      <th>Category</th>
                      <th>Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {filteredTransactions.map((row) => (
                      <tr key={row.id}>
                        <td>{row.reference}</td>
                        <td>{row.day}</td>
                        <td>
                          <Badge
                            tone={row.direction === 'inflow' ? 'positive' : 'warning'}
                          >
                            {row.direction}
                          </Badge>
                        </td>
                        <td className="num">{money(row.amount)}</td>
                        <td>{row.category}</td>
                        <td className="actions-cell">
                          {renderRowActions('transactions', row, row.invoice_id !== null)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </>
      )}
    </section>
  );
}
