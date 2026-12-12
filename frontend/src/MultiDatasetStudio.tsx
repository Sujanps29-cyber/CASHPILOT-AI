import React, { useEffect, useState } from 'react';
import type { RequestFn } from './api';
import { Badge, Banner, Card, EmptyState, MetricCard } from './components/ui';

type Props = {
  mode: 'registry' | 'compare' | 'source-eda';
  request: RequestFn;
};

function MiniBarSVG({
  bars,
  color = 'var(--primary)',
  label,
}: {
  bars: { label: string; count: number }[];
  color?: string;
  label: string;
}) {
  if (!bars.length) return <p>No distribution data.</p>;
  const maxVal = Math.max(1, ...bars.map((b) => b.count));
  const w = 620;
  const h = 195;
  const padL = 50;
  const padR = 14;
  const padT = 14;
  const padB = 40;
  const plotW = w - padL - padR;
  const plotH = h - padT - padB;
  const step = plotW / bars.length;
  const barW = Math.max(8, step * 0.68);

  return (
    <svg viewBox={`0 0 ${w} ${h}`} className="chart-svg" role="img" aria-label={label}>
      {[0, 0.5, 1].map((t) => {
        const y = padT + plotH * (1 - t);
        return (
          <g key={t}>
            <line x1={padL} x2={w - padR} y1={y} y2={y} stroke="var(--border)" strokeWidth="1" />
            <text x={padL - 8} y={y + 4} textAnchor="end" fontSize="10" fill="var(--text-muted)" className="tabular">
              {Math.round(maxVal * t).toLocaleString()}
            </text>
          </g>
        );
      })}
      {bars.map((b, i) => {
        const bh = (b.count / maxVal) * plotH;
        const x = padL + i * step + (step - barW) / 2;
        const y = padT + plotH - bh;
        return (
          <g key={`${b.label}-${i}`}>
            <rect x={x} y={y} width={barW} height={Math.max(1, bh)} rx="3" fill={color}>
              <title>{`${b.label}: ${b.count.toLocaleString()}`}</title>
            </rect>
            {(bars.length <= 8 || i % 2 === 0 || i === bars.length - 1) && (
              <text x={x + barW / 2} y={h - 18} textAnchor="middle" fontSize="9" fill="var(--text-muted)" className="tabular">
                {b.label.length > 10 ? `${b.label.slice(0, 9)}…` : b.label}
              </text>
            )}
          </g>
        );
      })}
    </svg>
  );
}

export default function MultiDatasetStudio({ mode, request }: Props) {
  const [registry, setRegistry] = useState<any>(null);
  const [comparison, setComparison] = useState<any>(null);
  const [selectedKey, setSelectedKey] = useState('dataset_project');
  const [sourceCurrency, setSourceCurrency] = useState('USD');
  const [sourceEda, setSourceEda] = useState<any>(null);
  const [dupSha, setDupSha] = useState('');
  const [dupMsg, setDupMsg] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    let active = true;
    setError('');
    setBusy(true);
    async function load() {
      if (mode === 'registry') {
        const res = await request<any>('/data-science/registry');
        if (active) setRegistry(res);
      } else if (mode === 'compare') {
        const res = await request<any>('/data-science/compare');
        if (active) setComparison(res);
      } else if (mode === 'source-eda') {
        const curParam = selectedKey === 'dataset_project' ? sourceCurrency : 'UNKNOWN';
        const res = await request<any>(`/data-science/datasets/${selectedKey}/eda?currency=${curParam}`);
        if (active) setSourceEda(res);
      }
    }
    load()
      .catch((e) => {
        if (active) setError(e instanceof Error ? e.message : 'Failed to load multi-dataset view');
      })
      .finally(() => {
        if (active) setBusy(false);
      });
    return () => {
      active = false;
    };
  }, [mode, selectedKey, sourceCurrency]);

  async function verifyFingerprint() {
    if (!dupSha.trim()) return;
    setDupMsg('');
    setError('');
    try {
      const res = await request<any>('/data-science/registry/check-duplicate', 'POST', {
        dataset_key: 'candidate_check',
        sha256: dupSha.trim(),
      });
      setDupMsg(`No duplicate collision found for SHA-256 ${res.sha256}.`);
    } catch (e) {
      setDupMsg(e instanceof Error ? e.message : 'Duplicate check rejected');
    }
  }

  return (
    <div className="card-stack">
      {busy && (
        <Banner tone="mint" role="status">
          Loading multi-dataset intelligence…
        </Banner>
      )}
      {error && (
        <Banner tone="danger" role="alert">
          {error}
        </Banner>
      )}

      {mode === 'registry' && registry && (
        <>
          <Banner tone="warning">
            <strong>Provenance & Governance:</strong> {registry.duplicate_exclusion_note} Unverified and synthetic datasets are never classified as production-ready financial data and are never imported into operational business ledgers.
          </Banner>

          <div className="metrics-grid">
            <MetricCard
              label="Registered independent datasets"
              value={String(registry.datasets.length)}
              tone="mint"
              hint="SHA-256 deduplication enforced"
            />
            <MetricCard
              label="Cross-dataset record overlaps"
              value={`${registry.cross_dataset_overlaps.exact_record_hash_overlaps}`}
              hint={`Normalized sig overlaps: ${registry.cross_dataset_overlaps.normalized_signature_overlaps}`}
            />
            <MetricCard
              label="Missing catalog files"
              value={String(registry.missing_datasets.length)}
              hint={registry.missing_datasets.length ? registry.missing_datasets.map((m: any) => m.expected_path).join(', ') : 'All catalog files located'}
            />
          </div>

          <Card
            title="SHA-256 duplicate fingerprint guard"
            subtitle="Verify whether a candidate dataset fingerprint collides with an already-registered source."
          >
            <div className="controls-row">
              <input
                style={{ flex: '1 1 320px' }}
                value={dupSha}
                onChange={(e) => setDupSha(e.target.value)}
                placeholder="Paste 64-character SHA-256 hex (e.g. 3409441a8ecc48438a0fd42421ce3230d95305f7afcefb732bf232a948b6cf88)"
              />
              <button type="button" className="secondary sm" onClick={() => void verifyFingerprint()}>
                Check duplicate SHA-256
              </button>
            </div>
            {dupMsg && <small style={{ marginTop: 8, display: 'block' }}>{dupMsg}</small>}
          </Card>

          {registry.datasets.map((ds: any) => (
            <Card
              key={ds.dataset_key}
              title={ds.name}
              subtitle={`${ds.source_filename} · Schema ${ds.schema_version} · Registered ${new Date(ds.registered_at).toLocaleString()}`}
              actions={
                <div className="controls-row">
                  <Badge tone={ds.is_synthetic ? 'warning' : 'neutral'}>
                    {ds.is_synthetic ? 'Synthetic' : 'External / Unverified'}
                  </Badge>
                  <Badge tone={ds.is_production_ready ? 'positive' : 'danger'}>
                    {ds.is_production_ready ? 'Production Ready' : 'Research Only'}
                  </Badge>
                  <Badge tone={ds.currency_availability.known ? 'mint' : 'warning'}>
                    {ds.currency_availability.known
                      ? ds.currency_availability.currencies.join(' / ')
                      : 'Currency Unknown'}
                  </Badge>
                </div>
              }
            >
              <div className="card-stack">
                <div className="metrics-grid">
                  <MetricCard label="Raw / Usable rows" value={`${ds.record_count.toLocaleString()} / ${ds.usable_count.toLocaleString()}`} hint={`${ds.column_count} columns`} />
                  <MetricCard label="Customers" value={ds.customer_count.toLocaleString()} hint={`Duplicates: ${ds.duplicate_stats.exact_row_duplicates.toLocaleString()}`} />
                  <MetricCard label="Settled / Unsettled" value={`${ds.settlement_availability.settled_count.toLocaleString()} / ${ds.settlement_availability.unsettled_count.toLocaleString()}`} hint={`Survival censoring: ${ds.settlement_availability.survival_censoring_supported ? 'Supported' : 'Blocked'}`} />
                </div>
                <small>
                  <strong>SHA-256:</strong> <code style={{ overflowWrap: 'anywhere' }}>{ds.sha256}</code>
                </small>
                <small>
                  <strong>Provenance & License:</strong> {ds.provenance} ({ds.license_status})
                </small>
                <small>
                  <strong>Date span:</strong> Issue {ds.historical_date_range.issue_min} → {ds.historical_date_range.issue_max} · Settlement {ds.historical_date_range.settlement_min} → {ds.historical_date_range.settlement_max}
                </small>
                {ds.warnings?.length > 0 && (
                  <ul style={{ margin: 0, paddingLeft: 18, color: 'var(--text-secondary)', fontSize: '0.85rem' }}>
                    {ds.warnings.map((w: string) => (
                      <li key={w}>{w}</li>
                    ))}
                  </ul>
                )}
              </div>
            </Card>
          ))}
        </>
      )}

      {mode === 'compare' && comparison && (
        <>
          <Banner tone="warning">{comparison.currency_warning}</Banner>

          <Card
            title="Multi-dataset statistical & quality comparison"
            subtitle="Side-by-side validation across all registered invoice datasets using common target definitions (late iff settlement_date > due_date)."
          >
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>Dataset</th>
                    <th>Currency</th>
                    <th className="num">Raw</th>
                    <th className="num">Usable</th>
                    <th className="num">Customers</th>
                    <th className="num">Missing</th>
                    <th className="num">Dups</th>
                    <th className="num">Late %</th>
                    <th className="num">Median Delay</th>
                    <th className="num">P90 Delay</th>
                    <th className="num">Delays &gt; 365d</th>
                  </tr>
                </thead>
                <tbody>
                  {comparison.datasets.map((d: any) => (
                    <tr key={d.dataset_key}>
                      <td><strong>{d.dataset_key}</strong></td>
                      <td><Badge tone={d.currency_known ? 'mint' : 'warning'}>{d.currencies.join(', ')}</Badge></td>
                      <td className="num">{d.raw_rows.toLocaleString()}</td>
                      <td className="num">{d.usable_rows.toLocaleString()}</td>
                      <td className="num">{d.customers.toLocaleString()}</td>
                      <td className="num">{d.raw_missing.toLocaleString()}</td>
                      <td className="num">{d.exact_duplicates.toLocaleString()}</td>
                      <td className="num">{d.late_rate_pct}%</td>
                      <td className="num">{d.median_delay_days}d</td>
                      <td className="num">{d.p90_delay_days}d</td>
                      <td className="num">{d.extreme_delays_gt_365d}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>

          <Card
            title="Target label reconstruction & leakage audit"
            subtitle="Explicit corrections applied during schema harmonization"
          >
            <div className="card-stack">
              {comparison.datasets.map((d: any) => (
                <div key={d.dataset_key} className="entity-node">
                  <strong>{d.name}</strong>
                  <small><strong>Date span:</strong> {d.date_range.issue_min} → {d.date_range.issue_max}</small>
                  <small><strong>Target audit:</strong> {JSON.stringify(d.target_corrections)}</small>
                  <small><strong>Excluded leakage columns:</strong> {d.schema_mapping.excluded_leaks.join(', ')}</small>
                </div>
              ))}
            </div>
          </Card>
        </>
      )}

      {mode === 'source-eda' && (
        <>
          <Card
            title="Source-specific EDA & schema mapping"
            subtitle="Inspect harmonized distributions, leakage exclusions, and customer identity audits per source dataset."
            actions={
              <div className="controls-row">
                <select value={selectedKey} onChange={(e) => setSelectedKey(e.target.value)}>
                  <option value="dataset_project">Dataset A · dataset_project.csv</option>
                  <option value="ibm_accounts_receivable">Dataset B · IBM Accounts Receivable</option>
                  <option value="b2b_invoice_payment">Dataset C · B2B Invoice Payment</option>
                </select>
                {selectedKey === 'dataset_project' && (
                  <select value={sourceCurrency} onChange={(e) => setSourceCurrency(e.target.value)}>
                    <option value="USD">USD</option>
                    <option value="CAD">CAD</option>
                  </select>
                )}
              </div>
            }
          >
            {!sourceEda ? (
              <EmptyState title="Select a dataset" description="Choose a dataset above to inspect harmonized distributions and data quality." />
            ) : (
              <div className="card-stack">
                <div className="metrics-grid">
                  <MetricCard label="Usable invoices" value={sourceEda.usable_count.toLocaleString()} tone="mint" hint={`${sourceEda.customer_count.toLocaleString()} namespaced customers`} />
                  <MetricCard label="Late rate (delay > 0)" value={`${sourceEda.summary.late_rate_pct}%`} hint={`Early (< 0d): ${sourceEda.summary.early_rate_pct}%`} />
                  <MetricCard label="Delay median / P90" value={`${sourceEda.summary.delay_median_days}d / ${sourceEda.summary.delay_p90_days}d`} hint={`Mean: ${sourceEda.summary.delay_mean_days}d`} />
                </div>

                <div className="split-grid">
                  <Card title="Signed payment delay distribution (clipped -35..90d)">
                    <MiniBarSVG bars={sourceEda.delay_histogram} color="var(--secondary)" label="Signed delay histogram" />
                  </Card>
                  <Card title="Log invoice amount distribution">
                    <MiniBarSVG bars={sourceEda.log_amount_histogram} color="var(--primary)" label="Log amount histogram" />
                  </Card>
                </div>

                <div className="split-grid">
                  <Card title="Schema mapping & leakage exclusions">
                    <dl className="kv-list">
                      <dt>Source invoice ID</dt><dd>{sourceEda.schema_mapping.source_invoice_id}</dd>
                      <dt>Source customer ID</dt><dd>{sourceEda.schema_mapping.source_customer_id}</dd>
                      <dt>Issue date field</dt><dd>{sourceEda.schema_mapping.issue_date}</dd>
                      <dt>Due date field</dt><dd>{sourceEda.schema_mapping.due_date}</dd>
                      <dt>Settlement field</dt><dd>{sourceEda.schema_mapping.settlement_date}</dd>
                      <dt>Currency</dt><dd>{sourceEda.schema_mapping.currency}</dd>
                    </dl>
                    <small style={{ marginTop: 10, display: 'block' }}>
                      <strong>Excluded leaks:</strong> {sourceEda.schema_mapping.excluded_leaks.join(', ')}
                    </small>
                  </Card>

                  <Card title="Validation & identity audit">
                    <div className="card-stack">
                      <small><strong>Extreme delays (&gt; 365d / &gt; 1000d):</strong> {sourceEda.validation_report.extreme_delays.gt_365_days} / {sourceEda.validation_report.extreme_delays.gt_1000_days}</small>
                      <small><strong>Coverage if &gt;365d excluded:</strong> {sourceEda.validation_report.extreme_delays.policy_impact.coverage_retained_if_excluded_pct}%</small>
                      <small><strong>Customer identity audit:</strong> {JSON.stringify(sourceEda.validation_report.customer_identity_audit)}</small>
                      <small><strong>Leakage audit:</strong> {sourceEda.validation_report.leakage_audit.note}</small>
                    </div>
                  </Card>
                </div>
              </div>
            )}
          </Card>
        </>
      )}
    </div>
  );
}
