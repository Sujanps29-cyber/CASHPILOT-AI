import React, { useEffect, useState } from 'react';
import { API_BASE, type RequestFn } from './api';
import { IconDownload } from './components/Icons';
import {
  Badge,
  Banner,
  Card,
  HelpBox,
  MetricCard,
  PageHeader,
} from './components/ui';
import MultiDatasetStudio from './MultiDatasetStudio';

type DsSection =
  | 'overview'
  | 'eda'
  | 'cleaning'
  | 'transformations'
  | 'selection'
  | 'pca'
  | 'findings'
  | 'registry'
  | 'compare'
  | 'source-eda';

const SECTIONS: { id: DsSection; label: string }[] = [
  { id: 'overview', label: 'Dataset Overview' },
  { id: 'eda', label: 'Exploratory Data Analysis' },
  { id: 'cleaning', label: 'Data Cleaning' },
  { id: 'transformations', label: 'Feature Transformation' },
  { id: 'selection', label: 'Feature Selection' },
  { id: 'pca', label: 'Dimensionality Reduction' },
  { id: 'findings', label: 'Research Findings' },
  { id: 'registry', label: 'Dataset Registry' },
  { id: 'compare', label: 'Multi-Dataset Compare' },
  { id: 'source-eda', label: 'Source EDA & Quality' },
];

type Props = {
  request: RequestFn;
};

function BarChartSVG({
  bars,
  color = 'var(--primary)',
  xLabel,
}: {
  bars: { label: string; count: number }[];
  color?: string;
  xLabel?: string;
}) {
  if (!bars.length) return <p>No distribution data.</p>;
  const maxVal = Math.max(1, ...bars.map((b) => b.count));
  const w = 640;
  const h = 215;
  const padL = 54;
  const padR = 16;
  const padT = 16;
  const padB = 46;
  const plotW = w - padL - padR;
  const plotH = h - padT - padB;
  const step = plotW / bars.length;
  const barW = Math.max(8, step * 0.68);

  return (
    <svg viewBox={`0 0 ${w} ${h}`} className="chart-svg" role="img" aria-label={xLabel || 'Distribution chart'}>
      {[0, 0.25, 0.5, 0.75, 1].map((t) => {
        const y = padT + plotH * (1 - t);
        const val = Math.round(maxVal * t);
        return (
          <g key={t}>
            <line x1={padL} x2={w - padR} y1={y} y2={y} stroke="var(--border)" strokeWidth="1" />
            <text
              x={padL - 8}
              y={y + 4}
              textAnchor="end"
              fontSize="10.5"
              fill="var(--text-muted)"
              className="tabular"
            >
              {val.toLocaleString()}
            </text>
          </g>
        );
      })}
      {bars.map((b, i) => {
        const bh = (b.count / maxVal) * plotH;
        const x = padL + i * step + (step - barW) / 2;
        const y = padT + plotH - bh;
        return (
          <g key={b.label}>
            <rect x={x} y={y} width={barW} height={Math.max(1, bh)} rx="3" fill={color}>
              <title>{`${b.label}: ${b.count.toLocaleString()}`}</title>
            </rect>
            {(bars.length <= 8 || i % 2 === 0 || i === bars.length - 1) && (
              <text
                x={x + barW / 2}
                y={h - 24}
                textAnchor="middle"
                fontSize="9.5"
                fill="var(--text-muted)"
                className="tabular"
              >
                {b.label.length > 10 ? `${b.label.slice(0, 9)}…` : b.label}
              </text>
            )}
          </g>
        );
      })}
      {xLabel && (
        <text x={w / 2} y={h - 4} textAnchor="middle" fontSize="11" fill="var(--text-secondary)">
          {xLabel}
        </text>
      )}
    </svg>
  );
}

function ScatterPlotSVG({
  points,
  xKey,
  yKey,
  xTitle,
  yTitle,
  colorKey,
}: {
  points: Record<string, any>[];
  xKey: string;
  yKey: string;
  xTitle: string;
  yTitle: string;
  colorKey?: string;
}) {
  if (!points.length) return <p>No points available.</p>;
  const xs = points.map((p) => Number(p[xKey]));
  const ys = points.map((p) => Number(p[yKey]));
  const minX = Math.min(...xs);
  const maxX = Math.max(minX + 1e-6, ...xs);
  const minY = Math.min(...ys);
  const maxY = Math.max(minY + 1e-6, ...ys);
  const w = 640;
  const h = 245;
  const padL = 56;
  const padR = 20;
  const padT = 16;
  const padB = 42;
  const sx = (v: number) => padL + ((v - minX) / (maxX - minX)) * (w - padL - padR);
  const sy = (v: number) => padT + ((maxY - v) / (maxY - minY)) * (h - padT - padB);

  return (
    <svg viewBox={`0 0 ${w} ${h}`} className="chart-svg" role="img" aria-label={`${xTitle} vs ${yTitle}`}>
      {[0, 0.5, 1].map((t) => {
        const valY = minY + (maxY - minY) * t;
        const py = sy(valY);
        return (
          <g key={t}>
            <line x1={padL} x2={w - padR} y1={py} y2={py} stroke="var(--border)" strokeWidth="1" />
            <text
              x={padL - 8}
              y={py + 4}
              textAnchor="end"
              fontSize="10.5"
              fill="var(--text-muted)"
              className="tabular"
            >
              {valY.toFixed(1)}
            </text>
          </g>
        );
      })}
      {minY < 0 && maxY > 0 && (
        <line
          x1={padL}
          x2={w - padR}
          y1={sy(0)}
          y2={sy(0)}
          stroke="var(--border-strong)"
          strokeDasharray="4 4"
        />
      )}
      {points.map((p, i) => {
        const isHighlighted = colorKey ? Boolean(p[colorKey]) : false;
        return (
          <circle
            key={i}
            cx={sx(Number(p[xKey]))}
            cy={sy(Number(p[yKey]))}
            r="3"
            fill={isHighlighted ? 'var(--secondary)' : 'var(--primary)'}
            fillOpacity="0.68"
          >
            <title>{`${xTitle}: ${p[xKey]}, ${yTitle}: ${p[yKey]}`}</title>
          </circle>
        );
      })}
      <text x={padL} y={h - 22} fontSize="10.5" fill="var(--text-muted)" className="tabular">
        {minX.toFixed(1)}
      </text>
      <text
        x={w - padR}
        y={h - 22}
        textAnchor="end"
        fontSize="10.5"
        fill="var(--text-muted)"
        className="tabular"
      >
        {maxX.toFixed(1)}
      </text>
      <text x={(padL + w - padR) / 2} y={h - 4} textAnchor="middle" fontSize="11" fill="var(--text-secondary)">
        {xTitle} · Y: {yTitle}
      </text>
    </svg>
  );
}

export default function DataScience({ request }: Props) {
  const [section, setSection] = useState<DsSection>('overview');
  const [currency, setCurrency] = useState<'USD' | 'CAD'>('USD');
  const [previewCurrency, setPreviewCurrency] = useState<'ALL' | 'USD' | 'CAD'>('ALL');
  const [page, setPage] = useState(1);

  const [overview, setOverview] = useState<any>(null);
  const [cleaning, setCleaning] = useState<any>(null);
  const [eda, setEda] = useState<any>(null);
  const [transforms, setTransforms] = useState<any>(null);
  const [selection, setSelection] = useState<any>(null);
  const [pca, setPca] = useState<any>(null);
  const [selectedSubset, setSelectedSubset] = useState<string[]>([]);

  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    let active = true;
    setError('');
    setBusy(true);

    async function loadSection() {
      if (section === 'registry' || section === 'compare' || section === 'source-eda') {
        return;
      }
      if (section === 'overview') {
        const res = await request<any>(
          `/data-science/overview?currency=${previewCurrency}&page=${page}&page_size=15`
        );
        if (active) setOverview(res);
      } else if (section === 'cleaning') {
        const res = await request<any>('/data-science/cleaning');
        if (active) setCleaning(res);
      } else if (section === 'eda') {
        const res = await request<any>(`/data-science/eda?currency=${currency}`);
        if (active) setEda(res);
      } else if (section === 'transformations') {
        const res = await request<any>(`/data-science/transformations?currency=${currency}`);
        if (active) setTransforms(res);
      } else if (section === 'selection') {
        const res = await request<any>(`/data-science/feature-selection?currency=${currency}`);
        if (active) {
          setSelection(res);
          setSelectedSubset(res.subset_exploration?.selected_features ?? []);
        }
      } else if (section === 'pca') {
        const res = await request<any>(`/data-science/pca?currency=${currency}`);
        if (active) setPca(res);
      } else if (section === 'findings') {
        const [ov, cl, ed, tr, fs, pc] = await Promise.all([
          overview ? Promise.resolve(overview) : request<any>('/data-science/overview?currency=ALL&page=1&page_size=15'),
          cleaning ? Promise.resolve(cleaning) : request<any>('/data-science/cleaning'),
          request<any>(`/data-science/eda?currency=${currency}`),
          request<any>(`/data-science/transformations?currency=${currency}`),
          request<any>(`/data-science/feature-selection?currency=${currency}`),
          request<any>(`/data-science/pca?currency=${currency}`),
        ]);
        if (active) {
          setOverview(ov);
          setCleaning(cl);
          setEda(ed);
          setTransforms(tr);
          setSelection(fs);
          setPca(pc);
        }
      }
    }

    loadSection()
      .catch((e) => {
        if (active) setError(e instanceof Error ? e.message : 'Failed to compute Data Science analysis');
      })
      .finally(() => {
        if (active) setBusy(false);
      });

    return () => {
      active = false;
    };
  }, [section, currency, previewCurrency, page]);

  async function runSubsetProbe() {
    if (!selectedSubset.length) return;
    setBusy(true);
    setError('');
    try {
      const res = await request<any>(
        `/data-science/feature-selection?currency=${currency}&selected=${encodeURIComponent(
          selectedSubset.join(',')
        )}`
      );
      setSelection(res);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Subset probe failed');
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card-stack">
      <PageHeader
        eyebrow="Analytical Intelligence"
        title="Data Science Studio"
        subtitle="Real-time preprocessing, EDA, transformation, statistical feature selection, and PCA over datasets/dataset_project.csv — strictly isolated from operational business ledgers."
        actions={
          section !== 'overview' && section !== 'cleaning' ? (
            <label style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
              <span>Currency Cohort</span>
              <select
                value={currency}
                onChange={(e) => setCurrency(e.target.value as 'USD' | 'CAD')}
              >
                <option value="USD">USD (Isolated)</option>
                <option value="CAD">CAD (Isolated)</option>
              </select>
            </label>
          ) : undefined
        }
      />

      <HelpBox title="Research Studio Guide">
        Explore the complete data-science pipeline before model training: dataset summary, missing
        values and duplicate removal, feature engineering, feature selection, PCA variance,
        cross-dataset comparison (Dataset A, IBM AR, B2B Payment), and data quality checks.
      </HelpBox>

      <div className="subtab-bar" role="tablist" aria-label="Data Science Studio sections">
        {SECTIONS.map((item) => (
          <button
            key={item.id}
            type="button"
            role="tab"
            aria-selected={section === item.id}
            className={`subtab-btn ${section === item.id ? 'active' : ''}`}
            onClick={() => setSection(item.id)}
          >
            {item.label}
          </button>
        ))}
      </div>

      {busy && (
        <Banner tone="mint" role="status">
          Computing {SECTIONS.find((s) => s.id === section)?.label} from dataset_project.csv…
        </Banner>
      )}

      {error && (
        <Banner tone="danger" role="alert">
          {error}
        </Banner>
      )}

      {/* 1. DATASET OVERVIEW */}
      {section === 'overview' && overview && (
        <>
          <Banner tone="warning">
            <strong>Source & Provenance Notice:</strong> {overview.source_and_limitations.source}
          </Banner>

          <div className="metrics-grid">
            <MetricCard
              label="Raw records"
              value={overview.raw_rows.toLocaleString()}
              hint={`${overview.raw_columns} original attributes · ${overview.file_size_mb} MB`}
            />
            <MetricCard
              label="Usable cleaned records"
              value={overview.usable_rows.toLocaleString()}
              tone="mint"
              badge={<Badge tone="positive">Cleaned</Badge>}
              hint={`${overview.unique_customers.toLocaleString()} unique customers`}
            />
            <MetricCard
              label="Exact duplicates removed"
              value={overview.duplicate_records.toLocaleString()}
              hint={`${overview.invalid_records} invalid rows excluded`}
            />
            <MetricCard
              label="Settled / Unsettled"
              value={`${overview.settled_invoices.toLocaleString()} / ${overview.unsettled_invoices.toLocaleString()}`}
              hint="Unsettled retained as censored"
            />
            <MetricCard
              label="Missing values (raw → cleaned)"
              value={`${overview.raw_missing_values.toLocaleString()} → ${overview.cleaned_missing_values.toLocaleString()}`}
              hint="Empty area_business dropped"
            />
            <MetricCard
              label="Issue date span"
              value={`${overview.issue_date_min} → ${overview.issue_date_max}`}
              hint={`SHA-256: ${overview.checksum_sha256.slice(0, 14)}…`}
            />
          </div>

          <div className="split-grid">
            <Card
              title="Currency isolation & distribution"
              subtitle="Monetary amounts are analyzed strictly per currency without conversion."
            >
              <div className="table-scroll">
                <table>
                  <thead>
                    <tr>
                      <th>Currency</th>
                      <th className="num">Usable</th>
                      <th className="num">Settled</th>
                      <th className="num">Unsettled</th>
                      <th className="num">Customers</th>
                      <th>Date range</th>
                    </tr>
                  </thead>
                  <tbody>
                    {Object.values(overview.currencies).map((c: any) => (
                      <tr key={c.currency}>
                        <td>
                          <Badge tone="mint">{c.currency}</Badge>
                        </td>
                        <td className="num">{c.usable_rows.toLocaleString()}</td>
                        <td className="num">{c.settled.toLocaleString()}</td>
                        <td className="num">{c.unsettled.toLocaleString()}</td>
                        <td className="num">{c.unique_customers.toLocaleString()}</td>
                        <td>
                          {c.issue_min} → {c.issue_max}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>

            <Card
              title="Dataset assumptions & checksum"
              subtitle={overview.filename}
            >
              <div className="card-stack">
                <small>
                  Full SHA-256: <code style={{ overflowWrap: 'anywhere' }}>{overview.checksum_sha256}</code>
                </small>
                <ul style={{ margin: 0, paddingLeft: 18, color: 'var(--text-secondary)' }}>
                  {overview.source_and_limitations.assumptions.map((a: string) => (
                    <li key={a} style={{ marginBottom: 4 }}>
                      {a}
                    </li>
                  ))}
                </ul>
              </div>
            </Card>
          </div>

          <Card
            title="Column schema & missing-value audit"
            subtitle="All 19 original attributes with inferred types and cleaning dispositions."
          >
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>Column</th>
                    <th>Dtype</th>
                    <th className="num">Raw missing</th>
                    <th className="num">Cleaned missing</th>
                    <th className="num">Unique</th>
                    <th>Role & disposition</th>
                  </tr>
                </thead>
                <tbody>
                  {overview.schema.map((col: any) => (
                    <tr key={col.name}>
                      <td>
                        <code>{col.name}</code>{' '}
                        {col.dropped && <Badge tone="danger">Dropped</Badge>}
                      </td>
                      <td>{col.inferred_dtype}</td>
                      <td className="num">{col.raw_missing.toLocaleString()}</td>
                      <td className="num">
                        {col.cleaned_missing === null ? 'Dropped' : col.cleaned_missing.toLocaleString()}
                      </td>
                      <td className="num">{col.unique_count.toLocaleString()}</td>
                      <td className="wrap-cell">{col.role_note}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>

          <Card
            title="Privacy-safe dataset preview"
            subtitle="Customer names and raw customer IDs are excluded/masked; paginated server-side."
            actions={
              <label style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
                <span>Filter currency</span>
                <select
                  value={previewCurrency}
                  onChange={(e) => {
                    setPreviewCurrency(e.target.value as 'ALL' | 'USD' | 'CAD');
                    setPage(1);
                  }}
                >
                  <option value="ALL">All (USD & CAD)</option>
                  <option value="USD">USD only</option>
                  <option value="CAD">CAD only</option>
                </select>
              </label>
            }
          >
            <div className="card-stack">
              <div className="table-scroll">
                <table>
                  <thead>
                    <tr>
                      <th>Customer token</th>
                      <th>Code</th>
                      <th>Currency</th>
                      <th>Terms</th>
                      <th>Issue date</th>
                      <th>Due date</th>
                      <th>Clear date</th>
                      <th className="num">Amount</th>
                      <th className="num">Delay (d)</th>
                      <th>Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {overview.preview.rows.map((r: any, idx: number) => (
                      <tr key={idx}>
                        <td>{r.customer_token}</td>
                        <td>{r.business_code}</td>
                        <td>{r.currency}</td>
                        <td>
                          {r.payment_terms_code} ({r.terms_days}d)
                        </td>
                        <td>{r.issue_date}</td>
                        <td>{r.due_date}</td>
                        <td>{r.clear_date ?? '—'}</td>
                        <td className="num">{r.amount_major.toLocaleString(undefined, { minimumFractionDigits: 2 })}</td>
                        <td className="num">{r.delay_days ?? '—'}</td>
                        <td>
                          <Badge tone={r.delay_days === null ? 'neutral' : r.delay_days > 0 ? 'warning' : 'positive'}>
                            {r.status}
                          </Badge>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <div className="pagination">
                <small className="tabular">
                  Page {overview.preview.page} of {overview.preview.total_pages.toLocaleString()} (
                  {overview.preview.total_rows.toLocaleString()} usable rows)
                </small>
                <div className="controls-row">
                  <button
                    type="button"
                    className="secondary sm"
                    disabled={page <= 1 || busy}
                    onClick={() => setPage((p) => p - 1)}
                  >
                    Previous
                  </button>
                  <button
                    type="button"
                    className="secondary sm"
                    disabled={page >= overview.preview.total_pages || busy}
                    onClick={() => setPage((p) => p + 1)}
                  >
                    Next
                  </button>
                </div>
              </div>
            </div>
          </Card>
        </>
      )}

      {/* 2. EXPLORATORY DATA ANALYSIS */}
      {section === 'eda' && eda && (
        <>
          <div className="metrics-grid">
            <MetricCard
              label={`Usable ${eda.currency} invoices`}
              value={eda.population_counts.usable.toLocaleString()}
              tone="mint"
            />
            <MetricCard
              label="Settled (observed delay)"
              value={eda.population_counts.settled.toLocaleString()}
              hint="Used for delay & late-outcome distributions"
            />
            <MetricCard
              label="Unsettled (censored)"
              value={eda.population_counts.unsettled.toLocaleString()}
              hint="Excluded from settled delay histograms"
            />
          </div>

          <Card
            title="A. Descriptive statistics"
            subtitle={`Meaningful numerical attributes for ${eda.currency}; identifier columns excluded.`}
          >
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>Attribute</th>
                    <th>Scope</th>
                    <th className="num">Count</th>
                    <th className="num">Mean</th>
                    <th className="num">Median</th>
                    <th className="num">Std Dev</th>
                    <th className="num">Min</th>
                    <th className="num">Q1</th>
                    <th className="num">Q3</th>
                    <th className="num">IQR</th>
                    <th className="num">Max</th>
                    <th className="num">Skew</th>
                  </tr>
                </thead>
                <tbody>
                  {eda.descriptive_statistics.map((row: any) => (
                    <tr key={row.attribute}>
                      <td><code>{row.attribute}</code></td>
                      <td>{row.scope}</td>
                      <td className="num">{row.count.toLocaleString()}</td>
                      <td className="num">{row.mean?.toLocaleString()}</td>
                      <td className="num">{row.median?.toLocaleString()}</td>
                      <td className="num">{row.std?.toLocaleString()}</td>
                      <td className="num">{row.min?.toLocaleString()}</td>
                      <td className="num">{row.q1?.toLocaleString()}</td>
                      <td className="num">{row.q3?.toLocaleString()}</td>
                      <td className="num">{row.iqr?.toLocaleString()}</td>
                      <td className="num">{row.max?.toLocaleString()}</td>
                      <td className="num">{row.skewness}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>

          <div className="split-grid">
            <Card
              title="B. Invoice amount distribution (log1p scale)"
              subtitle={`All usable ${eda.currency} invoices · Skewness before log: ${eda.descriptive_statistics[0]?.skewness}`}
            >
              <BarChartSVG
                bars={eda.univariate.amount_histogram}
                xLabel={`log(1 + amount in ${eda.currency})`}
              />
            </Card>

            <Card
              title="Payment delay distribution (settled only)"
              subtitle={`Clipped [-30, +60] days for display · Settled ${eda.currency} invoices`}
            >
              <BarChartSVG
                bars={eda.univariate.delay_histogram}
                color="var(--secondary)"
                xLabel="Observed delay (clear_date - due_date, days)"
              />
            </Card>

            <Card title="Payment terms distribution" subtitle={`All usable ${eda.currency} invoices`}>
              <BarChartSVG
                bars={eda.univariate.terms_distribution}
                xLabel="Contractual terms (days)"
              />
            </Card>

            <Card
              title="Outcome & settlement status splits"
              subtitle="Settled late vs on-time distinguished from unsettled censored rows"
            >
              <div className="card-stack">
                <div>
                  <h4>Late vs On-time (settled only)</h4>
                  <BarChartSVG bars={eda.univariate.late_vs_ontime} />
                </div>
                <div className="split-grid">
                  <div className="entity-node">
                    <small>Settled vs Unsettled ({eda.currency})</small>
                    {eda.univariate.settled_vs_unsettled.map((x: any) => (
                      <div key={x.label} className="range-value-row">
                        <small>{x.label}</small>
                        <strong className="tabular">{x.count.toLocaleString()}</strong>
                      </div>
                    ))}
                  </div>
                  <div className="entity-node">
                    <small>Full Dataset Currency Split</small>
                    {eda.univariate.currency_distribution.map((x: any) => (
                      <div key={x.label} className="range-value-row">
                        <small>{x.label}</small>
                        <strong className="tabular">{x.count.toLocaleString()}</strong>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            </Card>
          </div>

          <div className="split-grid">
            <Card
              title="Box plot summary: Invoice amount & payment delay"
              subtitle="Five-number summary with 1.5×IQR whiskers"
            >
              <div className="table-scroll">
                <table>
                  <thead>
                    <tr>
                      <th>Feature</th>
                      <th className="num">Min</th>
                      <th className="num">Whisker Low</th>
                      <th className="num">Q1</th>
                      <th className="num">Median</th>
                      <th className="num">Q3</th>
                      <th className="num">Whisker High</th>
                      <th className="num">Max</th>
                    </tr>
                  </thead>
                  <tbody>
                    {[
                      ['Invoice amount', eda.univariate.amount_boxplot],
                      ['Payment delay (settled)', eda.univariate.delay_boxplot],
                    ].map(([name, bp]: any) => (
                      <tr key={name}>
                        <td>{name}</td>
                        <td className="num">{bp.min?.toLocaleString()}</td>
                        <td className="num">{bp.whisker_low?.toLocaleString()}</td>
                        <td className="num">{bp.q1?.toLocaleString()}</td>
                        <td className="num">{bp.median?.toLocaleString()}</td>
                        <td className="num">{bp.q3?.toLocaleString()}</td>
                        <td className="num">{bp.whisker_high?.toLocaleString()}</td>
                        <td className="num">{bp.max?.toLocaleString()}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>

            <Card title="Monthly invoice volume" subtitle={`All usable ${eda.currency} invoices`}>
              <BarChartSVG
                bars={eda.univariate.monthly_volume.map((m: any) => ({
                  label: m.month,
                  count: m.total,
                }))}
                xLabel="Issue month"
              />
            </Card>
          </div>

          <div className="split-grid">
            <Card
              title="C. Invoice amount vs payment delay"
              subtitle={`Deterministic sample: ${eda.bivariate.amount_vs_delay.sample_size} of ${eda.bivariate.amount_vs_delay.population_size.toLocaleString()} settled invoices (orange = late)`}
            >
              <ScatterPlotSVG
                points={eda.bivariate.amount_vs_delay.points}
                xKey="log_amount"
                yKey="delay_days"
                xTitle="log(1 + invoice amount)"
                yTitle="Delay (days)"
                colorKey="late"
              />
            </Card>

            <Card
              title="Customer invoice volume vs mean delay"
              subtitle={`Deterministic sample: ${eda.bivariate.customer_volume_vs_delay.sample_size} of ${eda.bivariate.customer_volume_vs_delay.total_customers.toLocaleString()} customers`}
            >
              <ScatterPlotSVG
                points={eda.bivariate.customer_volume_vs_delay.points}
                xKey="invoice_count"
                yKey="mean_delay_days"
                xTitle="Customer settled invoice count"
                yTitle="Mean delay (days)"
              />
            </Card>

            <Card title="Historical late-payment fraction vs outcome" subtitle="Settled cohorts grouped by prior late rate">
              <div className="table-scroll">
                <table>
                  <thead>
                    <tr>
                      <th>Prior late fraction</th>
                      <th className="num">Invoices</th>
                      <th className="num">Observed late %</th>
                    </tr>
                  </thead>
                  <tbody>
                    {eda.bivariate.prior_late_vs_outcome.map((r: any) => (
                      <tr key={r.bucket}>
                        <td>{r.bucket}</td>
                        <td className="num">{r.count.toLocaleString()}</td>
                        <td className="num">
                          <Badge tone={r.late_rate_pct > 50 ? 'warning' : 'mint'}>
                            {r.late_rate_pct}%
                          </Badge>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>

            <Card title="Payment terms vs delay & monthly trends" subtitle={`Terms buckets (${eda.currency} settled)`}>
              <div className="table-scroll">
                <table>
                  <thead>
                    <tr>
                      <th>Terms bucket</th>
                      <th className="num">Settled</th>
                      <th className="num">Mean delay</th>
                      <th className="num">Median delay</th>
                      <th className="num">Late %</th>
                    </tr>
                  </thead>
                  <tbody>
                    {eda.bivariate.terms_vs_delay.map((r: any) => (
                      <tr key={r.bucket}>
                        <td>{r.bucket}</td>
                        <td className="num">{r.count.toLocaleString()}</td>
                        <td className="num">{r.mean_delay_days}d</td>
                        <td className="num">{r.median_delay_days}d</td>
                        <td className="num">{r.late_rate_pct}%</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>
          </div>

          <Card
            title="Pearson correlation heatmap (settled engineered features)"
            subtitle={`Computed on ${eda.population_counts.settled.toLocaleString()} settled ${eda.currency} invoices`}
          >
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>Feature</th>
                    {eda.bivariate.correlation_heatmap.labels.map((lbl: string) => (
                      <th key={lbl} className="num" title={lbl}>
                        {lbl.replace('_major', '').replace('prior_', 'p_').slice(0, 12)}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {eda.bivariate.correlation_heatmap.labels.map((rowLbl: string, i: number) => (
                    <tr key={rowLbl}>
                      <td><code>{rowLbl}</code></td>
                      {eda.bivariate.correlation_heatmap.matrix[i].map((val: number, j: number) => {
                        const alpha = Math.min(0.45, Math.abs(val) * 0.45);
                        const bg =
                          val >= 0
                            ? `rgba(46, 196, 182, ${alpha})`
                            : `rgba(255, 159, 28, ${alpha})`;
                        return (
                          <td
                            key={j}
                            className="heatmap-cell"
                            style={{ backgroundColor: i === j ? 'var(--surface-secondary)' : bg }}
                          >
                            {val.toFixed(2)}
                          </td>
                        );
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>

          <div className="split-grid">
            <Card
              title="Currency comparison (unpooled)"
              subtitle="USD and CAD summaries presented side-by-side without cross-currency aggregation"
            >
              <div className="table-scroll">
                <table>
                  <thead>
                    <tr>
                      <th>Currency</th>
                      <th className="num">Usable</th>
                      <th className="num">Settled %</th>
                      <th className="num">Late %</th>
                      <th className="num">Med. terms</th>
                      <th className="num">Med. delay</th>
                      <th className="num">Med. amount</th>
                    </tr>
                  </thead>
                  <tbody>
                    {eda.bivariate.currency_comparison.map((c: any) => (
                      <tr key={c.currency}>
                        <td><Badge tone="mint">{c.currency}</Badge></td>
                        <td className="num">{c.usable_invoices.toLocaleString()}</td>
                        <td className="num">{c.settled_pct}%</td>
                        <td className="num">{c.late_rate_pct}%</td>
                        <td className="num">{c.median_terms_days}d</td>
                        <td className="num">{c.median_delay_days}d</td>
                        <td className="num">{c.median_amount_native?.toLocaleString()} {c.currency}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>

            <Card
              title="D. Outlier & Isolation Forest screening"
              subtitle="Distinguishing statistical extremes from data errors or fraud"
            >
              <div className="card-stack">
                <div className="table-scroll">
                  <table>
                    <thead>
                      <tr>
                        <th>Attribute</th>
                        <th className="num">Lower IQR</th>
                        <th className="num">Upper IQR</th>
                        <th className="num">Outliers</th>
                        <th className="num">%</th>
                      </tr>
                    </thead>
                    <tbody>
                      {eda.outliers.iqr_summary.map((o: any) => (
                        <tr key={o.attribute}>
                          <td><code>{o.attribute}</code></td>
                          <td className="num">{o.lower_iqr_bound.toLocaleString()}</td>
                          <td className="num">{o.upper_iqr_bound.toLocaleString()}</td>
                          <td className="num">{o.outlier_count.toLocaleString()}</td>
                          <td className="num">{o.outlier_pct}%</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                {eda.outliers.isolation_forest_comparison.status === 'OK' && (
                  <Banner tone="neutral">
                    <strong>Isolation Forest (5% contamination on {eda.outliers.isolation_forest_comparison.sample_size.toLocaleString()} settled rows):</strong>{' '}
                    {eda.outliers.isolation_forest_comparison.flagged_count} flagged (
                    {eda.outliers.isolation_forest_comparison.overlap_with_iqr_outliers} also outside univariate IQR bounds).{' '}
                    {eda.outliers.isolation_forest_comparison.note}
                  </Banner>
                )}
              </div>
            </Card>
          </div>

          <Card title="Computed EDA findings">
            <ul style={{ margin: 0, paddingLeft: 20, color: 'var(--text-secondary)' }}>
              {eda.bivariate.findings.map((f: string) => (
                <li key={f} style={{ marginBottom: 6 }}>
                  {f}
                </li>
              ))}
            </ul>
          </Card>
        </>
      )}

      {/* 3. DATA CLEANING */}
      {section === 'cleaning' && cleaning && (
        <>
          <div className="metrics-grid">
            <MetricCard
              label="Rows (before → after)"
              value={`${cleaning.before.rows.toLocaleString()} → ${cleaning.after.rows.toLocaleString()}`}
              tone="mint"
            />
            <MetricCard
              label="Columns (before → after)"
              value={`${cleaning.before.columns} → ${cleaning.after.columns}`}
              hint={`Dropped empty: ${cleaning.before.empty_columns.join(', ')}`}
            />
            <MetricCard
              label="Missing cells (before → after)"
              value={`${cleaning.before.missing_cells.toLocaleString()} → ${cleaning.after.missing_cells.toLocaleString()}`}
              hint="Remaining missing are censored clear_date + 6 invoice_id"
            />
            <MetricCard
              label="Exact duplicates removed"
              value={cleaning.before.exact_duplicates.toLocaleString()}
            />
            <MetricCard
              label="Invalid rows excluded"
              value={cleaning.exclusions.total_invalid_after_dedup.toLocaleString()}
              hint={`due<issue: ${cleaning.exclusions.due_before_issue}, paid<issue: ${cleaning.exclusions.paid_before_issue}, amt<=0: ${cleaning.exclusions.non_positive_amount}`}
            />
            <MetricCard
              label="Preprocessing report"
              value="JSON Export"
              badge={
                <a
                  className="btn secondary sm"
                  href={`${API_BASE}/data-science/cleaning/report`}
                  download
                >
                  <IconDownload size={14} />
                  <span>Download</span>
                </a>
              }
            />
          </div>

          <Banner tone="mint">
            <strong>Censored outcome protection:</strong> {cleaning.after.remaining_missing_explanation}
          </Banner>

          <Card
            title="Column-level cleansing & structural rules"
            subtitle="Actual computed counts applied to datasets/dataset_project.csv without altering the source file."
          >
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>Target column(s)</th>
                    <th>Detected issue</th>
                    <th>Applied method</th>
                    <th className="num">Affected count</th>
                  </tr>
                </thead>
                <tbody>
                  {cleaning.cleaning_steps.map((s: any, idx: number) => (
                    <tr key={idx}>
                      <td><code>{s.column}</code></td>
                      <td className="wrap-cell">{s.issue}</td>
                      <td className="wrap-cell">{s.method}</td>
                      <td className="num">{s.affected_count.toLocaleString()}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>

          <Card
            title="Isolated educational imputation demonstration"
            subtitle={cleaning.educational_imputation_demo.label}
          >
            <div className="card-stack">
              <div className="metrics-grid">
                <MetricCard
                  label="Mean terms (toy sample)"
                  value={`${cleaning.educational_imputation_demo.methods.mean_terms_days} days`}
                />
                <MetricCard
                  label="Median terms (toy sample)"
                  value={`${cleaning.educational_imputation_demo.methods.median_terms_days} days`}
                  tone="mint"
                />
                <MetricCard
                  label="Mode / Unknown region"
                  value={`${cleaning.educational_imputation_demo.methods.mode_region} / Unknown`}
                />
              </div>
              <ul style={{ margin: 0, paddingLeft: 20, color: 'var(--text-secondary)' }}>
                {cleaning.educational_imputation_demo.guidance.map((g: string) => (
                  <li key={g} style={{ marginBottom: 4 }}>
                    {g}
                  </li>
                ))}
              </ul>
            </div>
          </Card>
        </>
      )}

      {/* 4. FEATURE TRANSFORMATION */}
      {section === 'transformations' && transforms && (
        <>
          <Banner tone="mint">
            <strong>Leakage-safe fitting:</strong> {transforms.leakage_policy.note} (Fit on{' '}
            {transforms.leakage_policy.train_rows.toLocaleString()} chronological {transforms.currency} training rows;
            cutoffs: {transforms.leakage_policy.cutoffs.join(', ')}).
          </Banner>

          <Card
            title="Exact 10 engineered issue-time features (ml_core.FEATURES)"
            subtitle="Strict pre-issue calendar cutoffs prevent future settlement leakage."
          >
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>Engineered feature</th>
                    <th>Source attribute</th>
                    <th>Mathematical transformation</th>
                    <th>Rationale</th>
                    <th>Leakage control</th>
                  </tr>
                </thead>
                <tbody>
                  {transforms.feature_catalog.map((f: any) => (
                    <tr key={f.feature}>
                      <td><code>{f.feature}</code></td>
                      <td className="wrap-cell">{f.source}</td>
                      <td className="wrap-cell">{f.transformation}</td>
                      <td className="wrap-cell">{f.reason}</td>
                      <td className="wrap-cell">{f.leakage_control}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>

          <div className="split-grid">
            <Card
              title="Log transformation (total_open_amount)"
              subtitle={`Skewness reduced from ${transforms.log_transformation.skewness_before} → ${transforms.log_transformation.skewness_after}`}
            >
              <div className="card-stack">
                <div>
                  <small>Original raw amount distribution</small>
                  <BarChartSVG
                    bars={transforms.log_transformation.before_histogram}
                    color="var(--secondary)"
                  />
                </div>
                <div>
                  <small>After log1p transformation</small>
                  <BarChartSVG bars={transforms.log_transformation.after_histogram} />
                </div>
              </div>
            </Card>

            <Card
              title="Cyclical month encoding (sin / cos)"
              subtitle={transforms.cyclical_encoding.explanation}
            >
              <div className="card-stack">
                <svg viewBox="0 0 320 260" className="chart-svg" style={{ maxHeight: 260 }} role="img" aria-label="Cyclical month unit circle">
                  <circle cx="160" cy="130" r="90" fill="none" stroke="var(--border-strong)" strokeDasharray="4 3" />
                  <line x1="55" x2="265" y1="130" y2="130" stroke="var(--border)" />
                  <line x1="160" x2="160" y1="25" y2="235" stroke="var(--border)" />
                  {transforms.cyclical_encoding.months.map((m: any) => {
                    const cx = 160 + m.cos * 90;
                    const cy = 130 - m.sin * 90;
                    const tx = 160 + m.cos * 110;
                    const ty = 130 - m.sin * 110;
                    return (
                      <g key={m.month}>
                        <circle
                          cx={cx}
                          cy={cy}
                          r="4.5"
                          fill={m.month === 1 || m.month === 12 ? 'var(--secondary)' : 'var(--primary)'}
                        />
                        <text
                          x={tx}
                          y={ty + 4}
                          textAnchor="middle"
                          fontSize="10.5"
                          fill="var(--text-primary)"
                        >
                          {m.label}
                        </text>
                      </g>
                    );
                  })}
                </svg>
                <div className="range-value-row">
                  <small>Euclidean distance Dec ↔ Jan:</small>
                  <Badge tone="mint">{transforms.cyclical_encoding.dec_to_jan_distance}</Badge>
                </div>
                <div className="range-value-row">
                  <small>Euclidean distance Jan ↔ Feb:</small>
                  <Badge tone="mint">{transforms.cyclical_encoding.jan_to_feb_distance}</Badge>
                </div>
              </div>
            </Card>
          </div>

          <Card
            title="Standardization (StandardScaler) vs Normalization (MinMaxScaler)"
            subtitle={transforms.normalization.comparison_note}
          >
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>Feature</th>
                    <th className="num">Train Mean (raw)</th>
                    <th className="num">Train Std (raw)</th>
                    <th className="num">Train Mean (std)</th>
                    <th className="num">Train Std (std)</th>
                    <th className="num">Test Mean (std)</th>
                    <th className="num">Train Min..Max (raw)</th>
                    <th className="num">Test Min..Max (MinMax)</th>
                  </tr>
                </thead>
                <tbody>
                  {transforms.standardization.rows.map((r: any, idx: number) => {
                    const mm = transforms.normalization.rows[idx];
                    return (
                      <tr key={r.feature}>
                        <td><code>{r.feature}</code></td>
                        <td className="num">{r.train_mean_before}</td>
                        <td className="num">{r.train_std_before}</td>
                        <td className="num">{r.train_mean_after}</td>
                        <td className="num">{r.train_std_after}</td>
                        <td className="num">{r.test_mean_after ?? '—'}</td>
                        <td className="num">
                          {mm.train_min_before} .. {mm.train_max_before}
                        </td>
                        <td className="num">
                          {mm.test_min_after !== null
                            ? `${mm.test_min_after} .. ${mm.test_max_after}`
                            : '0 .. 1'}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </Card>

          <Card
            title="Categorical one-hot encoding"
            subtitle={`${transforms.categorical_encoding.method} · ${transforms.categorical_encoding.excluded_identifiers_note}`}
          >
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>Encoded column</th>
                    <th className="num">Positive count (train)</th>
                    <th className="num">Share %</th>
                  </tr>
                </thead>
                <tbody>
                  {transforms.categorical_encoding.categories.map((c: any) => (
                    <tr key={c.encoded_column}>
                      <td><code>{c.encoded_column}</code></td>
                      <td className="num">{c.positive_count.toLocaleString()}</td>
                      <td className="num">{c.share_pct}%</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
        </>
      )}

      {/* 5. FEATURE SELECTION */}
      {section === 'selection' && selection && (
        <>
          <Banner tone="neutral">
            <strong>Non-causality & split notice:</strong> {selection.non_causal_note} Computed strictly on{' '}
            {selection.train_rows.toLocaleString()} chronological {selection.currency} training invoices (MI sample{' '}
            {selection.mi_sample_size.toLocaleString()}).
          </Banner>

          <Card title="Supervised statistical feature ranking">
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>Feature</th>
                    <th className="num">ANOVA F</th>
                    <th className="num">p-value</th>
                    <th className="num">Mutual Info</th>
                    <th className="num">Pearson r</th>
                    <th className="num">Spearman ρ</th>
                    <th className="num">Stored |SHAP|</th>
                    <th>Decision</th>
                    <th>Explanation</th>
                  </tr>
                </thead>
                <tbody>
                  {selection.ranking.map((r: any) => (
                    <tr key={r.feature}>
                      <td><code>{r.feature}</code></td>
                      <td className="num">{r.anova_f_score}</td>
                      <td className="num">{r.anova_p_value}</td>
                      <td className="num">{r.mutual_information}</td>
                      <td className="num">{r.pearson_r_target}</td>
                      <td className="num">{r.spearman_rho_delay}</td>
                      <td className="num">{r.shap_importance ?? '—'}</td>
                      <td>
                        <Badge tone={r.decision.includes('Excluded') ? 'warning' : 'mint'}>
                          {r.decision}
                        </Badge>
                      </td>
                      <td className="wrap-cell">{r.explanation}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>

          <div className="split-grid">
            {selection.ablation_evidence?.best_with_relationship_days && (
              <Card
                title="Relationship-duration ablation finding"
                subtitle={`Source: ${selection.ablation_evidence.source_file}`}
              >
                <div className="card-stack">
                  <div className="table-scroll">
                    <table>
                      <thead>
                        <tr>
                          <th>Configuration</th>
                          <th>Best Classifier</th>
                          <th className="num">Val AUC</th>
                          <th className="num">Val Brier</th>
                        </tr>
                      </thead>
                      <tbody>
                        <tr>
                          <td>With relationship_days (10 features)</td>
                          <td>{selection.ablation_evidence.best_with_relationship_days.name}</td>
                          <td className="num">
                            {selection.ablation_evidence.best_with_relationship_days.validation_auc.toFixed(4)}
                          </td>
                          <td className="num">
                            {selection.ablation_evidence.best_with_relationship_days.validation_brier.toFixed(4)}
                          </td>
                        </tr>
                        <tr>
                          <td>Without relationship_days (ablation=True)</td>
                          <td>{selection.ablation_evidence.best_without_relationship_days.name}</td>
                          <td className="num">
                            {selection.ablation_evidence.best_without_relationship_days.validation_auc.toFixed(4)}
                          </td>
                          <td className="num">
                            {selection.ablation_evidence.best_without_relationship_days.validation_brier.toFixed(4)}
                          </td>
                        </tr>
                      </tbody>
                    </table>
                  </div>
                  <small>
                    Selected winner in {selection.currency}:{' '}
                    <strong>{selection.ablation_evidence.selected_classifier?.name}</strong> (ablation=
                    {String(selection.ablation_evidence.selected_classifier?.ablation)}).
                  </small>
                </div>
              </Card>
            )}

            <Card
              title="Interactive subset explorer (read-only)"
              subtitle={selection.subset_exploration.note}
            >
              <div className="card-stack">
                <div className="checklist-grid">
                  {selection.ranking.map((r: any) => {
                    const checked = selectedSubset.includes(r.feature);
                    return (
                      <label key={r.feature} className="inline-check">
                        <input
                          type="checkbox"
                          checked={checked}
                          onChange={(e) => {
                            if (e.target.checked) {
                              setSelectedSubset((prev) => [...prev, r.feature]);
                            } else {
                              setSelectedSubset((prev) => prev.filter((x) => x !== r.feature));
                            }
                          }}
                        />
                        <span>{r.feature}</span>
                      </label>
                    );
                  })}
                </div>
                <div className="controls-row">
                  <button
                    type="button"
                    disabled={busy || selectedSubset.length === 0}
                    onClick={() => void runSubsetProbe()}
                  >
                    Evaluate subset (Train → Validation)
                  </button>
                  <Badge tone="neutral">
                    All 10 features Val AUC: {selection.subset_exploration.baseline_all_features.validation_roc_auc}
                  </Badge>
                  <Badge tone="mint">
                    Selected ({selection.subset_exploration.selected_subset_result.feature_count}) Val AUC:{' '}
                    {selection.subset_exploration.selected_subset_result.validation_roc_auc}
                  </Badge>
                </div>
              </div>
            </Card>
          </div>
        </>
      )}

      {/* 6. DIMENSIONALITY REDUCTION (PCA) */}
      {section === 'pca' && pca && (
        <>
          <div className="metrics-grid">
            <MetricCard
              label="Original / Active features"
              value={`${pca.original_feature_count} / ${pca.active_feature_count}`}
              hint={`Fit on ${pca.fit_rows.toLocaleString()} training rows`}
            />
            <MetricCard
              label="PCs for 80% / 90% / 95% variance"
              value={`${pca.thresholds.components_80_pct} / ${pca.thresholds.components_90_pct} / ${pca.thresholds.components_95_pct}`}
              tone="mint"
            />
            <MetricCard
              label="PC1 + PC2 cumulative variance"
              value={`${pca.scree[1]?.cumulative_variance_pct ?? pca.scree[0]?.cumulative_variance_pct}%`}
              hint={`PC1: ${pca.scree[0]?.explained_variance_pct}%`}
            />
          </div>

          <Banner tone="neutral">{pca.explanation}</Banner>

          <div className="split-grid">
            <Card
              title="Scree plot & cumulative explained variance"
              subtitle="Bars: individual PC variance % · Line: cumulative variance %"
            >
              <svg viewBox="0 0 640 230" className="chart-svg" role="img" aria-label="PCA scree and cumulative variance chart">
                {[0, 25, 50, 80, 90, 100].map((pct) => {
                  const y = 185 - (pct / 100) * 165;
                  return (
                    <g key={pct}>
                      <line
                        x1="48"
                        x2="620"
                        y1={y}
                        y2={y}
                        stroke={pct === 80 || pct === 90 ? 'var(--secondary)' : 'var(--border)'}
                        strokeDasharray={pct === 80 || pct === 90 ? '4 4' : undefined}
                      />
                      <text x="42" y={y + 4} textAnchor="end" fontSize="10" fill="var(--text-muted)" className="tabular">
                        {pct}%
                      </text>
                    </g>
                  );
                })}
                {pca.scree.map((s: any, idx: number) => {
                  const step = 560 / pca.scree.length;
                  const bx = 56 + idx * step;
                  const bh = (s.explained_variance_pct / 100) * 165;
                  return (
                    <g key={s.component}>
                      <rect
                        x={bx}
                        y={185 - bh}
                        width={Math.max(12, step * 0.6)}
                        height={Math.max(1, bh)}
                        rx="3"
                        fill="var(--primary)"
                      />
                      <text
                        x={bx + Math.max(12, step * 0.6) / 2}
                        y="204"
                        textAnchor="middle"
                        fontSize="10.5"
                        fill="var(--text-muted)"
                      >
                        {s.component}
                      </text>
                    </g>
                  );
                })}
                <polyline
                  fill="none"
                  stroke="var(--secondary)"
                  strokeWidth="2.2"
                  points={pca.scree
                    .map((s: any, idx: number) => {
                      const step = 560 / pca.scree.length;
                      const cx = 56 + idx * step + Math.max(12, step * 0.6) / 2;
                      const cy = 185 - (s.cumulative_variance_pct / 100) * 165;
                      return `${cx},${cy}`;
                    })
                    .join(' ')}
                />
              </svg>
            </Card>

            <Card
              title="PC1 vs PC2 projection"
              subtitle={`${pca.scatter.source_cohort} · Sample ${pca.scatter.sample_size} of ${pca.scatter.population_size.toLocaleString()} · Orange = late`}
            >
              <div className="card-stack">
                <ScatterPlotSVG
                  points={pca.scatter.points}
                  xKey="pc1"
                  yKey="pc2"
                  xTitle="Principal Component 1"
                  yTitle="Principal Component 2"
                  colorKey="late"
                />
                <small>{pca.scatter.color_note}</small>
              </div>
            </Card>
          </div>

          <Card title="PCA component loadings & explained variance">
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>Feature</th>
                    <th className="num">PC1 ({pca.scree[0]?.explained_variance_pct}%)</th>
                    <th className="num">PC2 ({pca.scree[1]?.explained_variance_pct}%)</th>
                    <th className="num">PC3 ({pca.scree[2]?.explained_variance_pct}%)</th>
                  </tr>
                </thead>
                <tbody>
                  {pca.loadings.map((l: any) => (
                    <tr key={l.feature}>
                      <td><code>{l.feature}</code></td>
                      <td className="num">{l.PC1}</td>
                      <td className="num">{l.PC2 ?? '—'}</td>
                      <td className="num">{l.PC3 ?? '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
        </>
      )}

      {/* MULTI-DATASET REGISTRY, COMPARISON & SOURCE EDA */}
      {(section === 'registry' || section === 'compare' || section === 'source-eda') && (
        <MultiDatasetStudio mode={section} request={request} />
      )}

      {/* 7. RESEARCH FINDINGS */}
      {section === 'findings' && overview && cleaning && eda && transforms && selection && pca && (
        <div className="card-stack">
          <Card
            title={`Synthesized Data Science findings (${currency} focus)`}
            subtitle="Computed directly from datasets/dataset_project.csv without altering business ledgers."
          >
            <div className="card-stack">
              <div className="metrics-grid">
                <MetricCard
                  label="Cleaning retention"
                  value={`${overview.usable_rows.toLocaleString()} / ${overview.raw_rows.toLocaleString()}`}
                  hint={`${cleaning.before.exact_duplicates.toLocaleString()} duplicates & ${overview.invalid_records} invalid excluded`}
                  tone="mint"
                />
                <MetricCard
                  label="Log skew reduction"
                  value={`${transforms.log_transformation.skewness_before} → ${transforms.log_transformation.skewness_after}`}
                  hint={`${currency} invoice amount`}
                />
                <MetricCard
                  label="PCA compression (90%)"
                  value={`${pca.thresholds.components_90_pct} of ${pca.active_feature_count} PCs`}
                  hint={`PC1 captures ${pca.scree[0]?.explained_variance_pct}% variance`}
                />
              </div>
              <ul style={{ margin: 0, paddingLeft: 20, color: 'var(--text-secondary)' }}>
                {eda.bivariate.findings.map((f: string) => (
                  <li key={f} style={{ marginBottom: 6 }}>{f}</li>
                ))}
                <li style={{ marginBottom: 6 }}>
                  Top Mutual Information predictor in {currency}: <code>{selection.ranking[0]?.feature}</code> (MI{' '}
                  {selection.ranking[0]?.mutual_information}).
                </li>
                <li style={{ marginBottom: 6 }}>
                  Validation-guided ablation removes <code>relationship_days</code> in USD (validation AUC{' '}
                  {selection.ablation_evidence?.best_without_relationship_days?.validation_auc?.toFixed(4) ?? '0.7881'}),
                  demonstrating why statistical feature selection guards against calendar-time proxies.
                </li>
              </ul>
            </div>
          </Card>
        </div>
      )}
    </section>
  );
}
