import React, { Suspense, lazy, useEffect, useMemo, useRef, useState, type FormEvent } from 'react';
import { API_BASE, type RequestFn } from './api';
import {
  IconAlert,
  IconArrowDownRight,
  IconArrowUpRight,
  IconCheck,
  IconClose,
  IconCustomers,
  IconDownload,
  IconInvoices,
  IconPlus,
  IconSearch,
  IconShield,
  IconSparkles,
  IconSuppliers,
  IconTransactions,
} from './components/Icons';
import {
  AdvancedDisclosure,
  Badge,
  Banner,
  Card,
  DonutChart,
  EmptyState,
  MetricCard,
  PageHeader,
  Pagination,
  ProgressBar,
  SkeletonDashboard,
  TermTooltip,
  type DonutSegment,
  type ToastMessage,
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
import { formatCompactNumber, formatMoney, formatPercent, localTodayISO, toDecimalInput } from './utils/format';

const Advanced = lazy(() => import('./Advanced'));
const Analytics = lazy(() => import('./Analytics'));
const DataScience = lazy(() => import('./DataScience'));
const Forecast = lazy(() => import('./Forecast'));
const Maintenance = lazy(() => import('./Maintenance'));
const Optimization = lazy(() => import('./Optimization'));
const Predictions = lazy(() => import('./Predictions'));
const Review2 = lazy(() => import('./Review2'));
const Twin = lazy(() => import('./Twin'));

type Props = {
  business: Business;
  userEmail?: string;
  tab: TabId;
  mode: AppMode;
  onTabChange: (tab: TabId) => void;
  onToggleMode: () => void;
  onAddBusiness: () => void;
  onCreateDemo: () => void;
  notify?: (title: string, tone?: ToastMessage['tone']) => void;
  request: RequestFn;
  minor: (v: string) => number;
};

const DONUT_COLORS = ['#2563EB', '#059669', '#D97706', '#0EA5E9', '#8B5CF6', '#64748B'];

function statusTone(status: string): 'positive' | 'warning' | 'danger' | 'neutral' {
  const s = status.toLowerCase();
  if (s === 'paid' || s === 'settled') return 'positive';
  if (s === 'overdue') return 'danger';
  if (s === 'partial') return 'warning';
  return 'neutral';
}

function greetingForTime(email?: string): string {
  const hour = new Date().getHours();
  const part = hour < 12 ? 'Good morning' : hour < 18 ? 'Good afternoon' : 'Good evening';
  if (!email) return part;
  const handle = email.split('@')[0]?.replace(/[._-]+/g, ' ').trim();
  if (!handle) return part;
  const formatted = handle
    .split(' ')
    .filter(Boolean)
    .slice(0, 2)
    .map((w) => w[0].toUpperCase() + w.slice(1))
    .join(' ');
  return `${part}, ${formatted}`;
}

export default function Finance({
  business,
  userEmail,
  tab,
  mode,
  onTabChange,
  onToggleMode,
  onAddBusiness,
  onCreateDemo,
  notify,
  request,
  minor,
}: Props) {
  const [data, setData] = useState<FinanceData | null>(null);
  const [dashForecast, setDashForecast] = useState<any>(null);
  const [dashHealth, setDashHealth] = useState<any>(null);
  const [dashModel, setDashModel] = useState<any>(null);
  const [dashAdvanced, setDashAdvanced] = useState<any>(null);
  const [expandChart, setExpandChart] = useState(false);
  const [hoverDayIdx, setHoverDayIdx] = useState<number | null>(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [query, setQuery] = useState('');
  const [page, setPage] = useState(0);
  const [edit, setEdit] = useState<Party | Invoice | Entry | null>(null);
  const [editCollection, setEditCollection] = useState<'parties' | 'invoices' | 'transactions' | null>(null);
  const [pay, setPay] = useState<Invoice | null>(null);
  const [confirmDeleteKey, setConfirmDeleteKey] = useState<string | null>(null);
  const [notice, setNotice] = useState('');
  const dashCacheRef = useRef<{ key: string; forecast: any; health: any; model: any } | null>(null);

  const base = `/business/${business.id}`;
  const today = localTodayISO();
  const money = (v: number) => formatMoney(v, business.currency);

  const load = async () => setData(await request<FinanceData>(`${base}/finance`));

  useEffect(() => {
    setEdit(null);
    setEditCollection(null);
    setPay(null);
    setConfirmDeleteKey(null);
    setQuery('');
    setPage(0);
    setNotice('');
    setError('');
    setDashForecast(null);
    setDashHealth(null);
    setDashModel(null);
    setDashAdvanced(null);
    dashCacheRef.current = null;
    load().catch((e) => setError(e instanceof Error ? e.message : 'Failed to load financial records'));
  }, [business.id]);

  const dataSignature = data
    ? `${data.metrics.balance}_${data.metrics.receivable}_${data.metrics.payable}_${data.invoices.length}_${data.transactions.length}`
    : '';

  useEffect(() => {
    if (tab !== 'Overview' || !data) return;
    const cacheKey = `${business.id}:${dataSignature}`;
    if (dashCacheRef.current?.key === cacheKey) {
      setDashForecast(dashCacheRef.current.forecast);
      setDashHealth(dashCacheRef.current.health);
      setDashModel(dashCacheRef.current.model);
      return;
    }
    let active = true;
    Promise.allSettled([
      request<any>(`${base}/forecast?horizon=30`),
      request<any>(`${base}/maintenance`),
      request<any>(`${base}/ml/model`),
    ]).then(([fRes, mRes, modRes]) => {
      if (!active) return;
      const fc = fRes?.status === 'fulfilled' ? fRes.value : null;
      const hl = mRes?.status === 'fulfilled' ? mRes.value : null;
      const md = modRes?.status === 'fulfilled' ? modRes.value : null;
      if (fc) setDashForecast(fc);
      if (hl) setDashHealth(hl);
      if (md) setDashModel(md);
      dashCacheRef.current = { key: cacheKey, forecast: fc, health: hl, model: md };
    });
    return () => {
      active = false;
    };
  }, [business.id, tab, dataSignature]);

  useEffect(() => {
    setEdit(null);
    setEditCollection(null);
    setPay(null);
    setConfirmDeleteKey(null);
    setQuery('');
    setPage(0);
    setNotice('');
  }, [tab]);

  useEffect(() => {
    if (!edit && !pay) return;
    const onKey = (ev: KeyboardEvent) => {
      if (ev.key === 'Escape' && !busy) {
        setEdit(null);
        setEditCollection(null);
        setPay(null);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [edit, pay, busy]);

  useEffect(() => {
    setPage(0);
  }, [query]);

  async function action(fn: () => Promise<unknown>, successMessage = 'Saved successfully.') {
    setBusy(true);
    setError('');
    setNotice('');
    try {
      await fn();
      dashCacheRef.current = null;
      await load();
      setEdit(null);
      setEditCollection(null);
      setPay(null);
      setConfirmDeleteKey(null);
      setNotice(successMessage);
      notify?.(successMessage, 'positive');
    } catch (e) {
      const msg = e instanceof Error ? e.message : 'Request failed';
      setError(msg);
      notify?.(msg, 'danger');
    } finally {
      setBusy(false);
    }
  }

  function submit(e: FormEvent<HTMLFormElement>, collection: string, isEdit = false) {
    e.preventDefault();
    const form = e.currentTarget;
    const f = new FormData(form);
    const s = (k: string) => String(f.get(k));

    void action(async () => {
      let body: unknown;
      if (collection === 'parties') {
        const existingKind = isEdit ? (edit as Party | null)?.kind : undefined;
        body = {
          kind: existingKind || (tab === 'Customers' ? 'customer' : 'supplier'),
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
          : `${base}/${collection}${isEdit && edit ? `/${edit.id}` : ''}`;

      await request(path, isEdit && edit ? 'PATCH' : 'POST', body);
      if (!isEdit) form.reset();
    }, collection === 'payments' ? 'Payment recorded.' : isEdit ? 'Changes saved.' : 'Saved successfully.');
  }

  const remove = (collection: string, id: number) => {
    void action(() => request(`${base}/${collection}/${id}`, 'DELETE'), 'Record deleted.');
  };

  const p = edit as Party | null;
  const inv = edit as Invoice | null;
  const tx = edit as Entry | null;

  const renderRowActions = (
    collection: 'parties' | 'invoices' | 'transactions',
    row: Party | Invoice | Entry,
    locked = false
  ) => {
    if (locked) return null;
    const key = `${collection}:${row.id}`;
    const confirming = confirmDeleteKey === key;
    return (
      <>
        <button
          type="button"
          className="secondary sm"
          disabled={busy}
          onClick={() => {
            setEdit(row);
            setEditCollection(collection);
            setPay(null);
            setConfirmDeleteKey(null);
          }}
        >
          Edit
        </button>
        {confirming ? (
          <>
            <button
              type="button"
              className="sm"
              style={{ backgroundColor: 'var(--danger)', color: '#fff' }}
              disabled={busy}
              onClick={() => remove(collection, row.id)}
            >
              Confirm
            </button>
            <button
              type="button"
              className="ghost sm"
              disabled={busy}
              onClick={() => setConfirmDeleteKey(null)}
            >
              Cancel
            </button>
          </>
        ) : (
          <button
            type="button"
            className="danger-ghost sm"
            disabled={busy}
            onClick={() => setConfirmDeleteKey(key)}
          >
            Delete
          </button>
        )}
      </>
    );
  };

  const ledgerDerived = useMemo(() => {
    if (!data) return null;
    const customerCount = data.parties.filter((x) => x.kind === 'customer').length;
    const supplierCount = data.parties.filter((x) => x.kind === 'supplier').length;
    const openInvoicesAll = data.invoices.filter((x) => x.outstanding > 0);
    const settledInvoiceCount = data.invoices.length - openInvoicesAll.length;
    const openInvoices = [...openInvoicesAll]
      .sort((a, b) => a.due_date.localeCompare(b.due_date))
      .slice(0, 6);
    const recentTransactions = [...data.transactions]
      .sort((a, b) => b.day.localeCompare(a.day) || b.id - a.id)
      .slice(0, 6);

    const catMap = new Map<string, number>();
    let totalInflow = 0;
    let totalOutflow = 0;
    for (const t of data.transactions) {
      if (t.direction === 'inflow') totalInflow += t.amount;
      else {
        totalOutflow += t.amount;
        const cat = t.category || 'Uncategorized';
        catMap.set(cat, (catMap.get(cat) ?? 0) + t.amount);
      }
    }
    const sortedCats = Array.from(catMap.entries()).sort((a, b) => b[1] - a[1]);
    const topCats = sortedCats.slice(0, 5);
    const otherTotal = sortedCats.slice(5).reduce((s, [, v]) => s + v, 0);
    if (otherTotal > 0) topCats.push(['Other', otherTotal]);

    const expenseSegments: DonutSegment[] = topCats.map(([label, value], i) => ({
      label,
      value,
      color: DONUT_COLORS[i % DONUT_COLORS.length],
      formattedValue: formatMoney(value, business.currency, 0),
    }));

    const q = query.trim().toLowerCase();
    const filteredParties = data.parties.filter(
      (x) =>
        x.kind === (tab === 'Customers' ? 'customer' : 'supplier') &&
        (!q || x.name.toLowerCase().includes(q))
    );
    const filteredInvoices = data.invoices.filter(
      (x) => !q || `${x.reference} ${x.party_name} ${x.status}`.toLowerCase().includes(q)
    );
    const filteredTransactions = data.transactions.filter(
      (x) => !q || `${x.reference} ${x.category} ${x.direction}`.toLowerCase().includes(q)
    );

    const customerInvoices = data.invoices.filter((i) => i.kind === 'customer');
    const overdueCustomerCount = customerInvoices.filter((i) => i.status === 'overdue').length;
    const settledCustomerCount = customerInvoices.filter((i) => i.outstanding === 0).length;

    return {
      customerCount,
      supplierCount,
      openInvoiceCount: openInvoicesAll.length,
      settledInvoiceCount,
      openInvoices,
      recentTransactions,
      totalInflow,
      totalOutflow,
      expenseSegments,
      topCategory: sortedCats[0] ?? null,
      filteredParties,
      filteredInvoices,
      filteredTransactions,
      customerInvoiceCount: customerInvoices.length,
      overdueCustomerCount,
      settledCustomerCount,
    };
  }, [data, query, tab, business.currency]);

  if (!data || !ledgerDerived) {
    return error ? (
      <Banner tone="danger" role="alert">
        {error}
      </Banner>
    ) : (
      <SkeletonDashboard />
    );
  }

  if (tab === 'Data Science') {
    return (
      <div className="cp-page-enter">
        <Suspense fallback={<SkeletonDashboard />}>
          <DataScience request={request} />
        </Suspense>
      </div>
    );
  }
  if (tab === 'Maintenance') {
    return (
      <div className="cp-page-enter">
        <Suspense fallback={<SkeletonDashboard />}>
          <Maintenance key={business.id} business={business} request={request} />
        </Suspense>
      </div>
    );
  }
  if (tab === 'Review 2') {
    return (
      <div className="cp-page-enter">
        <Suspense fallback={<SkeletonDashboard />}>
          <Review2 key={business.id} business={business} request={request} onTabChange={onTabChange} />
        </Suspense>
      </div>
    );
  }
  if (tab === 'Advanced') {
    return (
      <div className="cp-page-enter">
        <Suspense fallback={<SkeletonDashboard />}>
          <Advanced key={business.id} business={business} request={request} />
        </Suspense>
      </div>
    );
  }
  if (tab === 'Digital Twin') {
    return (
      <div className="cp-page-enter">
        <Suspense fallback={<SkeletonDashboard />}>
          <Twin key={business.id} business={business} mode={mode} request={request} />
        </Suspense>
      </div>
    );
  }
  if (tab === 'Optimization') {
    return (
      <div className="cp-page-enter">
        <Suspense fallback={<SkeletonDashboard />}>
          <Optimization key={business.id} business={business} mode={mode} request={request} />
        </Suspense>
      </div>
    );
  }
  if (tab === 'Forecasting') {
    return (
      <div className="cp-page-enter">
        <Suspense fallback={<SkeletonDashboard />}>
          <Forecast key={business.id} business={business} mode={mode} request={request} />
        </Suspense>
      </div>
    );
  }
  if (tab === 'AI Predictions') {
    return (
      <div className="cp-page-enter">
        <Suspense fallback={<SkeletonDashboard />}>
          <Predictions key={business.id} business={business} mode={mode} request={request} />
        </Suspense>
      </div>
    );
  }
  if (tab === 'Analytics') {
    return (
      <div className="cp-page-enter">
        <Suspense fallback={<SkeletonDashboard />}>
          <Analytics business={business} request={request} />
        </Suspense>
      </div>
    );
  }

  const reserveHealthy = data.metrics.balance >= business.reserve;
  const netWorkingPosition =
    data.metrics.balance + data.metrics.receivable - data.metrics.payable;
  const pageSize = 20;

  return (
    <section className="card-stack cp-page-enter">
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
        const expectedDelta =
          expectedClosing !== undefined ? expectedClosing - data.metrics.balance : null;
        const expectedWarning = dashHealth?.early_warnings?.find(
          (w: any) => w.scenario === 'expected' && w.horizon === 30
        );
        const stressWarning = dashHealth?.early_warnings?.find(
          (w: any) => w.scenario === 'stress' && w.horizon === 30
        );

        let healthLabel: 'Healthy' | 'Needs Attention' | 'At Risk' = 'Healthy';
        let healthTone: 'positive' | 'warning' | 'danger' = 'positive';
        let healthExplanation =
          'Your cash balance is above your safety reserve with no immediate shortfall projected.';
        if (
          !reserveHealthy ||
          (expectedWarning?.funding_gap ?? 0) > 0 ||
          (stressWarning?.funding_gap ?? 0) > 0
        ) {
          healthLabel = 'At Risk';
          healthTone = 'danger';
          healthExplanation = !reserveHealthy
            ? 'Available cash is currently below your minimum safety reserve.'
            : 'Upcoming bills may exceed available cash under expected or stressed conditions.';
        } else if (
          (expectedWarning?.reserve_gap ?? 0) > 0 ||
          (stressWarning?.reserve_gap ?? 0) > 0 ||
          data.metrics.overdue > 0
        ) {
          healthLabel = 'Needs Attention';
          healthTone = 'warning';
          healthExplanation =
            (expectedWarning?.reserve_gap ?? 0) > 0 || (stressWarning?.reserve_gap ?? 0) > 0
              ? 'Projected cash may dip below your safety reserve within the next 30 days.'
              : 'You have overdue customer invoices that need follow-up.';
        }

        const expectedPoints: { date: string; balance: number }[] = expectedScenario?.points ?? [];
        const optPoints: { date: string; balance: number }[] = optimisticScenario?.points ?? [];
        const strPoints: { date: string; balance: number }[] = stressScenario?.points ?? [];
        const chartVals = expectedPoints.length
          ? [
              data.metrics.balance,
              business.reserve,
              ...expectedPoints.map((pt) => pt.balance),
              ...(expandChart
                ? [
                    ...optPoints.map((pt) => pt.balance),
                    ...strPoints.map((pt) => pt.balance),
                  ]
                : []),
            ]
          : [0, 1];
        const cLo = Math.min(0, ...chartVals);
        const cHi = Math.max(1, ...chartVals);
        const cx = (i: number) => 68 + (630 * i) / Math.max(1, expectedPoints.length - 1);
        const cy = (v: number) => 16 + (165 * (cHi - v)) / (cHi - cLo || 1);
        const shortageDates = expectedPoints
          .map((pt, idx) => ({ ...pt, idx }))
          .filter((pt) => pt.balance < business.reserve);

        const expectedAreaPath =
          expectedPoints.length > 1
            ? `M ${cx(0)},${cy(expectedPoints[0].balance)} ` +
              expectedPoints.map((pt, i) => `L ${cx(i)},${cy(pt.balance)}`).join(' ') +
              ` L ${cx(expectedPoints.length - 1)},${cy(cLo)} L ${cx(0)},${cy(cLo)} Z`
            : '';

        // Real AI-powered & ledger insights (zero fabricated numbers)
        const insights: {
          title: string;
          body: string;
          tone: 'positive' | 'warning' | 'danger' | 'info';
        }[] = [];

        if (ledgerDerived.totalOutflow > 0 || ledgerDerived.totalInflow > 0) {
          const netFlow = ledgerDerived.totalInflow - ledgerDerived.totalOutflow;
          if (netFlow >= 0) {
            insights.push({
              title: 'Positive net cash flow recorded',
              body: `Recorded inflows (${money(ledgerDerived.totalInflow)}) exceed outflows (${money(ledgerDerived.totalOutflow)}) by ${money(netFlow)}.`,
              tone: 'positive',
            });
          } else {
            insights.push({
              title: 'Spending exceeds recorded income',
              body: `Recorded outflows (${money(ledgerDerived.totalOutflow)}) are higher than inflows (${money(ledgerDerived.totalInflow)}) by ${money(Math.abs(netFlow))}.`,
              tone: 'warning',
            });
          }
        }

        if (ledgerDerived.topCategory && ledgerDerived.totalOutflow > 0) {
          const [catName, catAmount] = ledgerDerived.topCategory;
          const share = catAmount / ledgerDerived.totalOutflow;
          if (share >= 0.35) {
            insights.push({
              title: `Spending concentrated in ${catName}`,
              body: `${catName} accounts for ${formatPercent(share, 0)} (${money(catAmount)}) of your recorded expenses. Reviewing recurring terms here could free up cash.`,
              tone: 'info',
            });
          }
        }

        if (data.metrics.overdue > 0) {
          insights.push({
            title: `${ledgerDerived.overdueCustomerCount} overdue customer invoice${ledgerDerived.overdueCustomerCount === 1 ? '' : 's'}`,
            body: `${money(data.metrics.overdue)} is past its due date. Following up on these receivables can directly boost your safety cushion.`,
            tone: 'danger',
          });
        }

        const anomalyCount = dashAdvanced?.anomalies?.anomalies?.length ?? 0;
        if (anomalyCount > 0) {
          insights.push({
            title: 'Unusual spending or cash activity spotted',
            body: `Our activity scan flagged ${anomalyCount} transaction${anomalyCount === 1 ? '' : 's'} whose amount or timing differs from your normal pattern.`,
            tone: 'warning',
          });
        }

        if (expectedScenario?.first_reserve_breach) {
          insights.push({
            title: `Cash cushion warning around ${expectedScenario.first_reserve_breach}`,
            body: 'Projected cash drops below your minimum reserve. Try shifting supplier bills in Payment Planner or stress-testing recovery delays.',
            tone: 'warning',
          });
        } else if (expectedPoints.length > 0 && reserveHealthy) {
          insights.push({
            title: '30-day reserve outlook is steady',
            body: 'Based on your current ledger and expected payments, your balance stays above your safety reserve over the next 30 days.',
            tone: 'positive',
          });
        }

        const reservePct =
          business.reserve > 0
            ? Math.min(200, Math.round((data.metrics.balance / business.reserve) * 100))
            : 100;
        const collectionPct =
          ledgerDerived.customerInvoiceCount > 0
            ? Math.round(
                (ledgerDerived.settledCustomerCount / ledgerDerived.customerInvoiceCount) * 100
              )
            : 0;
        const flowMax = Math.max(1, ledgerDerived.totalInflow, ledgerDerived.totalOutflow);

        return (
          <>
            {/* Welcome Hero */}
            <section className="cp-welcome-hero">
              <div className="cp-welcome-copy">
                <span className="eyebrow">
                  {business.industry} · {business.currency}
                </span>
                <h2>{greetingForTime(userEmail)}</h2>
                <p>
                  Here is the live financial pulse for <strong>{business.name}</strong> — safety
                  reserve {money(business.reserve)}, {business.horizon}-day planning window.
                </p>
              </div>
              <div className="cp-welcome-actions">
                <Badge tone={healthTone}>Status: {healthLabel}</Badge>
                <button
                  type="button"
                  className="secondary sm"
                  onClick={() => onTabChange('Invoices')}
                >
                  <IconPlus size={14} />
                  <span>Add invoice</span>
                </button>
                <button
                  type="button"
                  className="sm"
                  onClick={() => onTabChange('AI Predictions')}
                >
                  <IconSparkles size={14} />
                  <span>Payment predictions</span>
                </button>
              </div>
            </section>

            {/* Primary Financial Metrics */}
            <div className="metrics-grid-4">
              <MetricCard
                label="Available cash"
                value={money(data.metrics.balance)}
                tone={reserveHealthy ? 'mint' : 'danger'}
                delta={{
                  label:
                    business.reserve > 0
                      ? `${reserveHealthy ? '+' : ''}${money(data.metrics.balance - business.reserve)} vs reserve`
                      : 'No reserve set',
                  tone: reserveHealthy ? 'positive' : 'danger',
                }}
                hint={`Safety reserve target: ${money(business.reserve)}`}
              />
              <MetricCard
                label={
                  <TermTooltip
                    term="Money coming in"
                    definition="Total unpaid customer invoices (Accounts Receivable)."
                  />
                }
                value={money(data.metrics.receivable)}
                delta={
                  data.metrics.overdue > 0
                    ? { label: `${money(data.metrics.overdue)} overdue`, tone: 'warning' }
                    : ledgerDerived.openInvoiceCount > 0
                      ? { label: 'On schedule', tone: 'positive' }
                      : undefined
                }
                hint={`${ledgerDerived.customerInvoiceCount} customer invoice(s) recorded`}
              />
              <MetricCard
                label={
                  <TermTooltip
                    term="Bills to pay"
                    definition="Total unpaid supplier bills (Accounts Payable)."
                  />
                }
                value={money(data.metrics.payable)}
                hint="Open supplier obligations"
              />
              <MetricCard
                label="Projected cash (30 days)"
                value={
                  hasOperationalRecords && expectedClosing !== undefined
                    ? money(expectedClosing)
                    : '—'
                }
                tone={
                  expectedClosing !== undefined && expectedClosing < business.reserve
                    ? 'warning'
                    : 'default'
                }
                delta={
                  expectedDelta !== null
                    ? {
                        label: `${expectedDelta >= 0 ? '+' : ''}${money(expectedDelta)} in 30d`,
                        tone: expectedDelta >= 0 ? 'positive' : 'warning',
                      }
                    : undefined
                }
                hint={
                  hasOperationalRecords
                    ? dashModel
                      ? 'Includes AI payment timing estimate'
                      : 'Based on due dates & recorded cash flow'
                    : 'Add invoices or transactions first'
                }
              />
            </div>

            {/* Cash Balance Trend + Financial Health */}
            <div className="split-grid">
              <Card
                title="30-day cash balance outlook"
                subtitle="Projected balance compared against your safety reserve"
                actions={
                  expectedPoints.length > 0 && (
                    <button
                      type="button"
                      className="secondary sm"
                      onClick={() => setExpandChart((v) => !v)}
                    >
                      {expandChart ? 'Hide range bands' : 'Show optimistic & stress'}
                    </button>
                  )
                }
              >
                {!hasOperationalRecords ? (
                  <EmptyState
                    icon={<IconSparkles size={18} />}
                    title="No financial activity recorded yet"
                    description="Add customer invoices, supplier bills, or cash transactions (or load a sample demo business) to see your live 30-day cash outlook."
                    action={
                      <div className="controls-row">
                        <button type="button" className="sm" onClick={() => onTabChange('Invoices')}>
                          Add first invoice
                        </button>
                        <button type="button" className="secondary sm" onClick={onCreateDemo}>
                          Try sample demo
                        </button>
                      </div>
                    }
                  />
                ) : !expectedPoints.length ? (
                  <p role="status">Preparing 30-day projection…</p>
                ) : (
                  <div className="card-stack">
                    <svg
                      viewBox="0 0 720 220"
                      className="chart-svg"
                      role="img"
                      aria-label="30-day cash flow outlook"
                      onMouseLeave={() => setHoverDayIdx(null)}
                    >
                      <defs>
                        <linearGradient id="cpCashArea" x1="0" y1="0" x2="0" y2="1">
                          <stop offset="0%" stopColor="var(--primary)" stopOpacity="0.22" />
                          <stop offset="100%" stopColor="var(--primary)" stopOpacity="0.01" />
                        </linearGradient>
                      </defs>
                      {[0, 0.5, 1].map((t) => {
                        const val = cLo + (cHi - cLo) * t;
                        const py = cy(val);
                        return (
                          <g key={t}>
                            <line
                              x1="68"
                              x2="698"
                              y1={py}
                              y2={py}
                              stroke="var(--border)"
                              strokeWidth="1"
                            />
                            <text
                              x="60"
                              y={py + 4}
                              textAnchor="end"
                              fontSize="11"
                              fill="var(--text-muted)"
                              className="tabular"
                            >
                              {formatCompactNumber(val, business.currency)}
                            </text>
                          </g>
                        );
                      })}
                      {expectedAreaPath && <path d={expectedAreaPath} fill="url(#cpCashArea)" />}
                      <line
                        x1="68"
                        x2="698"
                        y1={cy(business.reserve)}
                        y2={cy(business.reserve)}
                        stroke="var(--warning)"
                        strokeDasharray="5 4"
                        strokeWidth="1.6"
                      />
                      {expandChart && optPoints.length > 0 && (
                        <polyline
                          fill="none"
                          stroke="var(--positive)"
                          strokeWidth="1.8"
                          strokeOpacity="0.85"
                          points={optPoints.map((pt, i) => `${cx(i)},${cy(pt.balance)}`).join(' ')}
                        />
                      )}
                      {expandChart && strPoints.length > 0 && (
                        <polyline
                          fill="none"
                          stroke="var(--danger)"
                          strokeWidth="1.8"
                          strokeOpacity="0.85"
                          points={strPoints.map((pt, i) => `${cx(i)},${cy(pt.balance)}`).join(' ')}
                        />
                      )}
                      <polyline
                        fill="none"
                        stroke="var(--primary)"
                        strokeWidth="2.6"
                        strokeLinejoin="round"
                        strokeLinecap="round"
                        points={expectedPoints.map((pt, i) => `${cx(i)},${cy(pt.balance)}`).join(' ')}
                      />
                      {hoverDayIdx !== null && expectedPoints[hoverDayIdx] && (
                        <g>
                          <line
                            x1={cx(hoverDayIdx)}
                            x2={cx(hoverDayIdx)}
                            y1="14"
                            y2="184"
                            stroke="var(--border-strong)"
                            strokeDasharray="3 3"
                          />
                          <circle
                            cx={cx(hoverDayIdx)}
                            cy={cy(expectedPoints[hoverDayIdx].balance)}
                            r="4.8"
                            fill="var(--primary)"
                            stroke="var(--surface)"
                            strokeWidth="2"
                          />
                        </g>
                      )}
                      {shortageDates.map((pt) => (
                        <circle
                          key={pt.date}
                          cx={cx(pt.idx)}
                          cy={cy(pt.balance)}
                          r="3.8"
                          fill="var(--danger)"
                        >
                          <title>{`Below safety reserve on ${pt.date}: ${money(pt.balance)}`}</title>
                        </circle>
                      ))}
                      {expectedPoints.map((pt, idx) => (
                        <rect
                          key={pt.date}
                          x={cx(idx) - 10}
                          y="12"
                          width="20"
                          height="176"
                          fill="transparent"
                          onMouseEnter={() => setHoverDayIdx(idx)}
                        >
                          <title>{`${pt.date}: ${money(pt.balance)}`}</title>
                        </rect>
                      ))}
                      <text x="68" y="206" fontSize="11" fill="var(--text-muted)">
                        {expectedPoints[0]?.date}
                      </text>
                      <text x="698" y="206" textAnchor="end" fontSize="11" fill="var(--text-muted)">
                        {expectedPoints[expectedPoints.length - 1]?.date}
                      </text>
                    </svg>

                    <div className="chart-legend" style={{ justifyContent: 'space-between' }}>
                      <div className="controls-row">
                        <span className="legend-item">
                          <span className="legend-swatch" style={{ background: 'var(--primary)' }} />
                          Expected cash
                        </span>
                        <span className="legend-item">
                          <span className="legend-swatch dashed" style={{ color: 'var(--warning)' }} />
                          Safety reserve ({money(business.reserve)})
                        </span>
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
                      {hoverDayIdx !== null && expectedPoints[hoverDayIdx] && (
                        <small className="tabular">
                          <strong>{expectedPoints[hoverDayIdx].date}:</strong>{' '}
                          {money(expectedPoints[hoverDayIdx].balance)}
                        </small>
                      )}
                    </div>
                  </div>
                )}
              </Card>

              {/* Financial Health & Goal Progress */}
              <Card
                title="Financial health & goals"
                subtitle="Live liquidity cushion, collection progress, and 30-day resilience"
                actions={<Badge tone={healthTone}>{healthLabel}</Badge>}
              >
                <div className="card-stack">
                  <p>{healthExplanation}</p>

                  <div className="cp-progress-list">
                    <ProgressBar
                      label="Safety reserve goal"
                      value={Math.min(100, reservePct)}
                      displayValue={business.reserve > 0 ? `${reservePct}% of target` : 'No target'}
                      tone={reserveHealthy ? 'positive' : 'danger'}
                      hint={`Target: ${money(business.reserve)} · Current: ${money(data.metrics.balance)}`}
                    />
                    <ProgressBar
                      label="Customer invoices collected"
                      value={collectionPct}
                      displayValue={
                        ledgerDerived.customerInvoiceCount > 0
                          ? `${ledgerDerived.settledCustomerCount}/${ledgerDerived.customerInvoiceCount} settled (${collectionPct}%)`
                          : 'No customer invoices'
                      }
                      tone={collectionPct >= 70 ? 'positive' : collectionPct >= 40 ? 'primary' : 'warning'}
                    />
                    {dashHealth && (
                      <ProgressBar
                        label="30-day cash resilience"
                        value={dashHealth.score}
                        displayValue={`${Math.round(dashHealth.score)} / 100`}
                        tone={dashHealth.score >= 75 ? 'positive' : dashHealth.score >= 50 ? 'warning' : 'danger'}
                        hint="Combines current cash buffer with expected and stressed 30-day balances"
                      />
                    )}
                  </div>
                </div>
              </Card>
            </div>

            {/* Income vs Expenditure + Category Breakdown Donut */}
            <div className="split-grid">
              <Card
                title="Income vs. spending overview"
                subtitle="Comparison of recorded inflows and outflows from your ledger"
                actions={
                  <button
                    type="button"
                    className="ghost sm"
                    onClick={() => onTabChange('Transactions')}
                  >
                    Manage transactions
                  </button>
                }
              >
                {data.transactions.length === 0 ? (
                  <EmptyState
                    icon={<IconTransactions size={18} />}
                    title="No transactions recorded yet"
                    description="Record operating income or expenses (or import a CSV ledger) to track income vs. spending."
                    action={
                      <button
                        type="button"
                        className="secondary sm"
                        onClick={() => onTabChange('Transactions')}
                      >
                        Add transaction
                      </button>
                    }
                  />
                ) : (
                  <div className="card-stack">
                    <div className="cp-progress-list">
                      <ProgressBar
                        label="Total recorded inflows"
                        value={ledgerDerived.totalInflow}
                        max={flowMax}
                        displayValue={money(ledgerDerived.totalInflow)}
                        tone="positive"
                      />
                      <ProgressBar
                        label="Total recorded outflows"
                        value={ledgerDerived.totalOutflow}
                        max={flowMax}
                        displayValue={money(ledgerDerived.totalOutflow)}
                        tone="warning"
                      />
                    </div>
                    <dl className="kv-list">
                      <dt>Net recorded cash movement</dt>
                      <dd>{money(ledgerDerived.totalInflow - ledgerDerived.totalOutflow)}</dd>
                      <dt>Total posted entries</dt>
                      <dd>{data.transactions.length}</dd>
                    </dl>
                  </div>
                )}
              </Card>

              <Card
                title="Spending by category"
                subtitle="Breakdown of recorded outflows across categories"
              >
                {ledgerDerived.expenseSegments.length === 0 ? (
                  <EmptyState
                    icon={<IconTransactions size={18} />}
                    title="No expense categories yet"
                    description="Outflow transactions with categories like Payroll, Rent, or Utilities will appear here automatically."
                  />
                ) : (
                  <DonutChart
                    segments={ledgerDerived.expenseSegments}
                    centerLabel="Total spending"
                    centerValue={formatMoney(ledgerDerived.totalOutflow, business.currency, 0)}
                  />
                )}
              </Card>
            </div>

            {/* AI Insights & Recommendations */}
            <Card
              title="Smart financial insights"
              subtitle="Plain-English observations grounded in your live ledger and forecasts"
              actions={
                <Badge tone={dashModel ? 'mint' : 'neutral'}>
                  {dashModel ? 'AI predictions active' : 'Ledger-based guidance'}
                </Badge>
              }
            >
              {insights.length === 0 && !(dashHealth?.actions?.length > 0) ? (
                <EmptyState
                  icon={<IconSparkles size={18} />}
                  title="Insights appear as you add data"
                  description="Once you record invoices or transactions, CashPilot AI will surface overdue alerts, spending concentration, and reserve warnings here."
                />
              ) : (
                <div className="cp-insights-grid">
                  {insights.map((ins, i) => (
                    <div key={i} className={`cp-insight-card tone-${ins.tone}`}>
                      <span className="cp-insight-icon">
                        {ins.tone === 'positive' ? (
                          <IconCheck size={15} />
                        ) : ins.tone === 'info' ? (
                          <IconSparkles size={15} />
                        ) : (
                          <IconAlert size={15} />
                        )}
                      </span>
                      <div className="cp-insight-body">
                        <strong>{ins.title}</strong>
                        <p>{ins.body}</p>
                      </div>
                    </div>
                  ))}
                  {dashHealth?.actions?.map((act: any, idx: number) => (
                    <div
                      key={`act-${idx}`}
                      className={`cp-insight-card tone-${
                        act.priority === 'high'
                          ? 'danger'
                          : act.priority === 'warning'
                            ? 'warning'
                            : 'info'
                      }`}
                    >
                      <span className="cp-insight-icon">
                        <IconShield size={15} />
                      </span>
                      <div className="cp-insight-body">
                        <strong>
                          Recommended next step{act.amount > 0 ? ` (${money(act.amount)})` : ''}
                        </strong>
                        <p>{act.message}</p>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </Card>

            {/* Open Invoices & Recent Financial Activity */}
            <div className="split-grid">
              <Card
                title="Open invoices requiring attention"
                subtitle="Earliest due customer receivables and supplier bills"
                actions={
                  <button
                    type="button"
                    className="ghost sm"
                    onClick={() => onTabChange('Invoices')}
                  >
                    View all
                  </button>
                }
              >
                {ledgerDerived.openInvoices.length === 0 ? (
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
                        {ledgerDerived.openInvoices.map((item) => (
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
                title="Recent financial activity"
                subtitle="Latest posted inflows and outflows"
                actions={
                  <button
                    type="button"
                    className="ghost sm"
                    onClick={() => onTabChange('Transactions')}
                  >
                    View ledger
                  </button>
                }
              >
                {ledgerDerived.recentTransactions.length === 0 ? (
                  <EmptyState
                    icon={<IconTransactions size={18} />}
                    title="No recent transactions"
                    description="New payments, income, and expense entries will appear here."
                    action={
                      <button
                        type="button"
                        className="secondary sm"
                        onClick={() => onTabChange('Transactions')}
                      >
                        Record entry
                      </button>
                    }
                  />
                ) : (
                  <div className="table-scroll">
                    <table>
                      <thead>
                        <tr>
                          <th>Date</th>
                          <th>Reference</th>
                          <th>Category</th>
                          <th className="num">Amount</th>
                        </tr>
                      </thead>
                      <tbody>
                        {ledgerDerived.recentTransactions.map((item) => (
                          <tr key={item.id}>
                            <td>{item.day}</td>
                            <td>{item.reference}</td>
                            <td>{item.category}</td>
                            <td className="num">
                              <span
                                style={{
                                  display: 'inline-flex',
                                  alignItems: 'center',
                                  gap: '4px',
                                  color:
                                    item.direction === 'inflow'
                                      ? 'var(--positive)'
                                      : 'var(--text-primary)',
                                  fontWeight: 600,
                                }}
                              >
                                {item.direction === 'inflow' ? (
                                  <IconArrowDownRight size={13} />
                                ) : (
                                  <IconArrowUpRight size={13} />
                                )}
                                {item.direction === 'inflow' ? '+' : '−'}
                                {money(item.amount)}
                              </span>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </Card>
            </div>

            {/* Quick Navigation & Optional Advanced Insights */}
            <div className="split-grid">
              <Card title="Quick actions" subtitle="Jump straight to your next financial decision">
                <div className="quick-links-list">
                  <button
                    type="button"
                    className="quick-link-row"
                    onClick={() => onTabChange('AI Predictions')}
                  >
                    <span className="quick-link-copy">
                      <strong>Check payment risk</strong>
                      <small>See which open customer invoices may arrive late</small>
                    </span>
                    <small>Open →</small>
                  </button>
                  <button
                    type="button"
                    className="quick-link-row"
                    onClick={() => onTabChange('Optimization')}
                  >
                    <span className="quick-link-copy">
                      <strong>Plan supplier bills</strong>
                      <small>Build a bill payment schedule that protects your cash reserve</small>
                    </span>
                    <small>Open →</small>
                  </button>
                  <button
                    type="button"
                    className="quick-link-row"
                    onClick={() => onTabChange('Digital Twin')}
                  >
                    <span className="quick-link-copy">
                      <strong>Run a What-If scenario</strong>
                      <small>Test delayed customer payments or unexpected expenses safely</small>
                    </span>
                    <small>Open →</small>
                  </button>
                </div>
              </Card>

              <Card
                title="Working capital summary"
                subtitle="Snapshot derived directly from your ledger"
              >
                <dl className="kv-list">
                  <dt>Net cash + receivables − bills</dt>
                  <dd>{money(netWorkingPosition)}</dd>
                  <dt>Cash above/below reserve</dt>
                  <dd>{money(data.metrics.balance - business.reserve)}</dd>
                  <dt>Opening cash ({business.opening_date})</dt>
                  <dd>{money(business.opening_balance)}</dd>
                  <dt>Customers / Suppliers</dt>
                  <dd>
                    {ledgerDerived.customerCount} / {ledgerDerived.supplierCount}
                  </dd>
                  <dt>Open / Settled invoices</dt>
                  <dd>
                    {ledgerDerived.openInvoiceCount} / {ledgerDerived.settledInvoiceCount}
                  </dd>
                </dl>
              </Card>
            </div>

            <AdvancedDisclosure
              title="Advanced Insights & Technical Summary"
              subtitle="Active AI prediction engine, forecast method selection, and ledger footprint"
              badge={
                dashModel ? (
                  <Badge tone="mint">Version #{dashModel.version}</Badge>
                ) : (
                  <Badge tone="neutral">Heuristic mode</Badge>
                )
              }
            >
              <dl className="kv-list">
                <dt>Active payment model</dt>
                <dd>
                  {dashModel
                    ? `${dashModel.selected_classifier} (v${dashModel.version})`
                    : 'Not trained yet — using due dates'}
                </dd>
                <dt>Operating inflow forecast method</dt>
                <dd>{dashForecast?.models?.inflow?.selected ?? '—'}</dd>
                <dt>Operating outflow forecast method</dt>
                <dd>{dashForecast?.models?.outflow?.selected ?? '—'}</dd>
                <dt>Unusual activity scan</dt>
                <dd>
                  {dashAdvanced
                    ? `${anomalyCount} unusual transaction(s) flagged`
                    : 'Requires 10+ posted transactions'}
                </dd>
              </dl>
            </AdvancedDisclosure>
          </>
        );
      })()}

      {tab === 'Business Settings' && (
        <>
          <PageHeader
            eyebrow="Workspace Settings"
            title="Business Settings"
            subtitle="Inspect your active business profile, create a sample demo business, or switch workspace modes."
          />
          <div className="split-grid">
            <Card title="Active business profile" subtitle={`Business ID #${business.id}`}>
              <dl className="kv-list">
                <dt>Name</dt><dd>{business.name}</dd>
                <dt>Industry</dt><dd>{business.industry}</dd>
                <dt>Size</dt><dd>{business.size}</dd>
                <dt>Currency</dt><dd>{business.currency}</dd>
                <dt>Opening balance</dt><dd>{money(business.opening_balance)}</dd>
                <dt>Opening date</dt><dd>{business.opening_date}</dd>
                <dt>
                  <TermTooltip
                    term="Minimum cash reserve"
                    definition="Safety cushion you want to keep available at all times."
                  />
                </dt>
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
                  Create separate sample demo business
                </button>
                <button type="button" className="secondary" onClick={onToggleMode}>
                  {mode === 'simple' ? 'Switch to Research Mode' : 'Switch to Standard Mode'}
                </button>
              </div>
            </Card>
          </div>
        </>
      )}

      {(tab === 'Customers' || tab === 'Suppliers') && (() => {
        const pagedParties = ledgerDerived.filteredParties.slice(
          page * pageSize,
          (page + 1) * pageSize
        );
        return (
          <>
            <PageHeader
              eyebrow="Operations & Directory"
              title={tab}
              subtitle={
                tab === 'Customers'
                  ? 'Manage customer payment terms and follow-up priority.'
                  : 'Manage supplier payment terms and importance for bill scheduling.'
              }
            />

            <Card title={`Add ${tab === 'Customers' ? 'customer' : 'supplier'}`}>
              <form
                key={`${tab}-add`}
                className="form-stack"
                onSubmit={(e) => submit(e, 'parties', false)}
              >
                <div className="form-grid">
                  <label>
                    Name
                    <input
                      name="name"
                      required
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
                      defaultValue={30}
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
                      defaultValue={3}
                      required
                    />
                  </label>
                </div>
                <div className="controls-row">
                  <button type="submit" disabled={busy}>
                    {busy ? 'Saving…' : 'Save'}
                  </button>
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
              <small className="tabular">{ledgerDerived.filteredParties.length} records</small>
            </div>

            {ledgerDerived.filteredParties.length === 0 ? (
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
                      {pagedParties.map((row) => (
                        <tr key={row.id}>
                          <td>{row.name}</td>
                          <td className="num">{row.terms}</td>
                          <td className="num">
                            <Badge tone={row.priority >= 4 ? 'mint' : 'neutral'}>
                              P{row.priority}
                            </Badge>
                          </td>
                          <td>
                            <div className="controls-row">{renderRowActions('parties', row)}</div>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <div style={{ padding: '0 14px 12px' }}>
                  <Pagination
                    page={page}
                    totalItems={ledgerDerived.filteredParties.length}
                    pageSize={pageSize}
                    onPageChange={setPage}
                  />
                </div>
              </div>
            )}
          </>
        );
      })()}

      {tab === 'Invoices' && (() => {
        const pagedInvoices = ledgerDerived.filteredInvoices.slice(
          page * pageSize,
          (page + 1) * pageSize
        );
        return (
          <>
            <PageHeader
              eyebrow="Operations & Ledger"
              title="Invoices"
              subtitle="Track customer receivables, supplier bills, and recorded payments."
            />

            <Card title="Add invoice">
              <form
                key="invoice-add"
                className="form-stack"
                onSubmit={(e) => submit(e, 'invoices', false)}
              >
                <div className="form-grid">
                  <label>
                    Customer / supplier
                    <select name="party_id" required defaultValue="">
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
                    <input name="reference" required placeholder="INV-1001" />
                  </label>
                  <label>
                    Amount
                    <input name="amount" inputMode="decimal" required placeholder="0.00" />
                  </label>
                  <label>
                    Issue date
                    <input name="issue_date" type="date" defaultValue={today} required />
                  </label>
                  <label>
                    Due date
                    <input name="due_date" type="date" defaultValue={today} required />
                  </label>
                </div>
                <div className="controls-row">
                  <button type="submit" disabled={busy || !data.parties.length}>
                    {busy ? 'Saving…' : 'Save invoice'}
                  </button>
                  {!data.parties.length && (
                    <small>Add a customer or supplier first to create an invoice.</small>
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
                  placeholder="Filter by reference, party, or status…"
                />
              </label>
              <small className="tabular">{ledgerDerived.filteredInvoices.length} invoices</small>
            </div>

            {ledgerDerived.filteredInvoices.length === 0 ? (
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
                      {pagedInvoices.map((row) => (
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
                          <td>
                            <div className="controls-row">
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
                            </div>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <div style={{ padding: '0 14px 12px' }}>
                  <Pagination
                    page={page}
                    totalItems={ledgerDerived.filteredInvoices.length}
                    pageSize={pageSize}
                    onPageChange={setPage}
                  />
                </div>
              </div>
            )}
          </>
        );
      })()}

      {tab === 'Transactions' && (() => {
        const pagedTransactions = ledgerDerived.filteredTransactions.slice(
          page * pageSize,
          (page + 1) * pageSize
        );
        return (
          <>
            <PageHeader
              eyebrow="Operations & Ledger"
              title="Transactions"
              subtitle="Record operating inflows and outflows, or import and export CSV ledgers."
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
              <Card title="Add transaction">
                <form
                  key="tx-add"
                  className="form-stack"
                  onSubmit={(e) => submit(e, 'transactions', false)}
                >
                  <div className="form-grid">
                    <label>
                      Reference
                      <input name="reference" required placeholder="TXN-001" />
                    </label>
                    <label>
                      Direction
                      <select name="direction" defaultValue="inflow">
                        <option value="inflow">Inflow</option>
                        <option value="outflow">Outflow</option>
                      </select>
                    </label>
                    <label>
                      Amount
                      <input name="amount" required inputMode="decimal" placeholder="0.00" />
                    </label>
                    <label>
                      Date
                      <input name="day" type="date" required defaultValue={today} />
                    </label>
                    <label>
                      Category
                      <input name="category" required placeholder="Payroll, Rent, Sales…" />
                    </label>
                  </div>
                  <div className="controls-row">
                    <button type="submit" disabled={busy}>
                      {busy ? 'Saving…' : 'Save transaction'}
                    </button>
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
                          }, 'CSV imported.');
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
              <small className="tabular">
                {ledgerDerived.filteredTransactions.length} transactions
              </small>
            </div>

            {ledgerDerived.filteredTransactions.length === 0 ? (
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
                      {pagedTransactions.map((row) => (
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
                          <td>
                            <div className="controls-row">
                              {renderRowActions('transactions', row, row.invoice_id !== null)}
                            </div>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <div style={{ padding: '0 14px 12px' }}>
                  <Pagination
                    page={page}
                    totalItems={ledgerDerived.filteredTransactions.length}
                    pageSize={pageSize}
                    onPageChange={setPage}
                  />
                </div>
              </div>
            )}
          </>
        );
      })()}
      {/* Modal Dialog for Record Payment */}
      {pay && (
        <div
          className="cp-modal-backdrop"
          role="dialog"
          aria-modal="true"
          aria-label={`Record payment for ${pay.reference}`}
          onClick={(e) => {
            if (e.target === e.currentTarget && !busy) setPay(null);
          }}
        >
          <div className="cp-modal">
            <div className="cp-modal-header">
              <div>
                <h3>Record payment · {pay.reference}</h3>
                <small>
                  {pay.party_name} · Outstanding {money(pay.outstanding)}
                </small>
              </div>
              <button
                type="button"
                className="icon-btn sm"
                disabled={busy}
                aria-label="Close modal"
                onClick={() => setPay(null)}
              >
                <IconClose size={16} />
              </button>
            </div>
            {error && (
              <Banner tone="danger" role="alert">
                {error}
              </Banner>
            )}
            <form
              key={`pay-modal-${pay.id}`}
              className="form-stack"
              onSubmit={(e) => submit(e, 'payments')}
            >
              <div className="form-grid">
                <label>
                  Payment reference
                  <input
                    name="reference"
                    required
                    defaultValue={`PAY-${pay.reference}-${String(Date.now()).slice(-4)}`}
                    autoFocus
                  />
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
                  {busy ? 'Recording…' : 'Save payment'}
                </button>
                <button
                  type="button"
                  className="secondary"
                  disabled={busy}
                  onClick={() => setPay(null)}
                >
                  Cancel
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Modal Dialog for Edit Party / Invoice / Transaction */}
      {edit && editCollection && (
        <div
          className="cp-modal-backdrop"
          role="dialog"
          aria-modal="true"
          aria-label="Edit record"
          onClick={(e) => {
            if (e.target === e.currentTarget && !busy) {
              setEdit(null);
              setEditCollection(null);
            }
          }}
        >
          <div className="cp-modal">
            <div className="cp-modal-header">
              <div>
                <h3>
                  Edit{' '}
                  {editCollection === 'parties'
                    ? p?.kind === 'customer'
                      ? 'customer'
                      : 'supplier'
                    : editCollection === 'invoices'
                      ? `invoice · ${inv?.reference}`
                      : `transaction · ${tx?.reference}`}
                </h3>
                <small>Changes save directly to your ledger.</small>
              </div>
              <button
                type="button"
                className="icon-btn sm"
                disabled={busy}
                aria-label="Close modal"
                onClick={() => {
                  setEdit(null);
                  setEditCollection(null);
                }}
              >
                <IconClose size={16} />
              </button>
            </div>
            {error && (
              <Banner tone="danger" role="alert">
                {error}
              </Banner>
            )}
            <form
              key={`edit-modal-${editCollection}-${edit.id}`}
              className="form-stack"
              onSubmit={(e) => submit(e, editCollection, true)}
            >
              {editCollection === 'parties' && p && (
                <div className="form-grid">
                  <label>
                    Name
                    <input name="name" required defaultValue={p.name} autoFocus />
                  </label>
                  <label>
                    Payment terms (days)
                    <input name="terms" type="number" min="0" max="365" defaultValue={p.terms} required />
                  </label>
                  <label>
                    Priority (5 highest)
                    <input name="priority" type="number" min="1" max="5" defaultValue={p.priority} required />
                  </label>
                </div>
              )}

              {editCollection === 'invoices' && inv && (
                <div className="form-grid">
                  <label>
                    Customer / supplier
                    <select name="party_id" required defaultValue={inv.party_id}>
                      {data.parties.map((party) => (
                        <option key={party.id} value={party.id}>
                          {party.name} ({party.kind})
                        </option>
                      ))}
                    </select>
                  </label>
                  <label>
                    Reference
                    <input name="reference" required defaultValue={inv.reference} autoFocus />
                  </label>
                  <label>
                    Amount
                    <input name="amount" inputMode="decimal" required defaultValue={toDecimalInput(inv.amount)} />
                  </label>
                  <label>
                    Issue date
                    <input name="issue_date" type="date" defaultValue={inv.issue_date} required />
                  </label>
                  <label>
                    Due date
                    <input name="due_date" type="date" defaultValue={inv.due_date} required />
                  </label>
                </div>
              )}

              {editCollection === 'transactions' && tx && (
                <div className="form-grid">
                  <label>
                    Reference
                    <input name="reference" required defaultValue={tx.reference} autoFocus />
                  </label>
                  <label>
                    Direction
                    <select name="direction" defaultValue={tx.direction}>
                      <option value="inflow">Inflow</option>
                      <option value="outflow">Outflow</option>
                    </select>
                  </label>
                  <label>
                    Amount
                    <input name="amount" required inputMode="decimal" defaultValue={toDecimalInput(tx.amount)} />
                  </label>
                  <label>
                    Date
                    <input name="day" type="date" required defaultValue={tx.day} />
                  </label>
                  <label>
                    Category
                    <input name="category" required defaultValue={tx.category} />
                  </label>
                </div>
              )}

              <div className="controls-row">
                <button type="submit" disabled={busy}>
                  {busy ? 'Saving…' : 'Save changes'}
                </button>
                <button
                  type="button"
                  className="secondary"
                  disabled={busy}
                  onClick={() => {
                    setEdit(null);
                    setEditCollection(null);
                  }}
                >
                  Cancel
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </section>
  );
}
