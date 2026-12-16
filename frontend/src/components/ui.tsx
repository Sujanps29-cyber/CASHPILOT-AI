import React, { useState } from 'react';
import { IconAlert, IconCheck, IconChevronDown, IconClose, IconInfo, IconSparkles } from './Icons';

export function PageHeader({
  eyebrow,
  title,
  subtitle,
  actions,
}: {
  eyebrow?: string;
  title: string;
  subtitle?: string;
  actions?: React.ReactNode;
}) {
  return (
    <div className="page-header">
      <div className="page-header-copy">
        {eyebrow && <span className="eyebrow">{eyebrow}</span>}
        <h2>{title}</h2>
        {subtitle && <p>{subtitle}</p>}
      </div>
      {actions && <div className="page-header-actions">{actions}</div>}
    </div>
  );
}

export function Card({
  title,
  subtitle,
  actions,
  children,
  className = '',
}: {
  title?: React.ReactNode;
  subtitle?: string;
  actions?: React.ReactNode;
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <article className={`cp-card ${className}`.trim()}>
      {(title || subtitle || actions) && (
        <div className="card-header">
          <div className="card-header-text">
            {title && <h3>{title}</h3>}
            {subtitle && <p>{subtitle}</p>}
          </div>
          {actions && <div className="controls-row">{actions}</div>}
        </div>
      )}
      {children}
    </article>
  );
}

export function MetricCard({
  label,
  value,
  hint,
  badge,
  delta,
  tone = 'default',
}: {
  label: React.ReactNode;
  value: string;
  hint?: string;
  badge?: React.ReactNode;
  delta?: { label: string; tone?: 'positive' | 'warning' | 'danger' | 'neutral' };
  tone?: 'default' | 'mint' | 'warning' | 'danger';
}) {
  const toneClass = tone === 'default' ? '' : `tone-${tone}`;
  return (
    <article className={`metric-card ${toneClass}`.trim()}>
      <div className="metric-label">
        <span>{label}</span>
        {badge}
      </div>
      <div className="metric-value-row">
        <div className="metric-value">{value}</div>
        {delta && (
          <span className={`metric-delta delta-${delta.tone ?? 'neutral'}`}>
            {delta.label}
          </span>
        )}
      </div>
      {hint && <div className="metric-hint">{hint}</div>}
    </article>
  );
}

export function TermTooltip({
  term,
  definition,
}: {
  term: string;
  definition: string;
}) {
  return (
    <span className="term-tip-wrap">
      <span>{term}</span>
      <span
        className="term-tip-badge"
        tabIndex={0}
        role="note"
        aria-label={`${term}: ${definition}`}
        title={definition}
      >
        ?
        <span className="term-tip-popover">{definition}</span>
      </span>
    </span>
  );
}

export function HelpBox({
  title = 'How this helps',
  children,
}: {
  title?: string;
  children: React.ReactNode;
}) {
  return (
    <div className="help-box" role="note">
      <IconInfo size={16} className="banner-icon" />
      <div>
        <strong>{title}</strong>{' '}
        <span>{children}</span>
      </div>
    </div>
  );
}

export function Badge({
  children,
  tone = 'neutral',
}: {
  children: React.ReactNode;
  tone?: 'neutral' | 'mint' | 'positive' | 'warning' | 'danger';
}) {
  return <span className={`badge badge-${tone}`}>{children}</span>;
}

export function Banner({
  tone = 'neutral',
  children,
  role,
}: {
  tone?: 'neutral' | 'mint' | 'warning' | 'danger' | 'positive';
  children: React.ReactNode;
  role?: 'alert' | 'status';
}) {
  const icon =
    tone === 'danger' || tone === 'warning' ? (
      <IconAlert size={16} className="banner-icon" />
    ) : tone === 'positive' || tone === 'mint' ? (
      <IconCheck size={16} className="banner-icon" />
    ) : (
      <IconInfo size={16} className="banner-icon" />
    );

  const className =
    tone === 'danger'
      ? 'banner error-banner'
      : tone === 'neutral'
        ? 'banner'
        : `banner banner-${tone}`;

  return (
    <div className={className} role={role}>
      {icon}
      <div>{children}</div>
    </div>
  );
}

export function EmptyState({
  icon,
  title,
  description,
  action,
}: {
  icon?: React.ReactNode;
  title: string;
  description: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="empty-state">
      {icon && <div className="empty-state-icon">{icon}</div>}
      <h3>{title}</h3>
      <p>{description}</p>
      {action}
    </div>
  );
}

export function Pagination({
  page,
  totalItems,
  pageSize = 25,
  onPageChange,
}: {
  page: number;
  totalItems: number;
  pageSize?: number;
  onPageChange: (nextPage: number) => void;
}) {
  const totalPages = Math.max(1, Math.ceil(totalItems / pageSize));
  if (totalItems <= pageSize) return null;
  return (
    <div className="pagination">
      <small className="tabular">
        Showing {page * pageSize + 1}–{Math.min((page + 1) * pageSize, totalItems)} of {totalItems}
      </small>
      <div className="controls-row">
        <button
          type="button"
          className="secondary sm"
          disabled={page === 0}
          onClick={() => onPageChange(page - 1)}
        >
          Previous
        </button>
        <small className="tabular">
          Page {page + 1} of {totalPages}
        </small>
        <button
          type="button"
          className="secondary sm"
          disabled={(page + 1) * pageSize >= totalItems}
          onClick={() => onPageChange(page + 1)}
        >
          Next
        </button>
      </div>
    </div>
  );
}

export function SkeletonCard({ lines = 3 }: { lines?: number }) {
  return (
    <div className="cp-card cp-skeleton-card" aria-busy="true" aria-label="Loading section">
      <div className="cp-skeleton cp-skeleton-title" />
      {Array.from({ length: lines }).map((_, idx) => (
        <div
          key={idx}
          className="cp-skeleton cp-skeleton-line"
          style={{ width: idx === lines - 1 ? '62%' : '100%' }}
        />
      ))}
    </div>
  );
}

export function SkeletonDashboard() {
  return (
    <div className="card-stack cp-page-enter" aria-busy="true" aria-label="Loading workspace">
      <div className="cp-skeleton-header">
        <div className="cp-skeleton cp-skeleton-title" style={{ width: '240px', height: '28px' }} />
        <div className="cp-skeleton cp-skeleton-line" style={{ width: '360px' }} />
      </div>
      <div className="metrics-grid">
        <SkeletonCard lines={2} />
        <SkeletonCard lines={2} />
        <SkeletonCard lines={2} />
      </div>
      <div className="split-grid">
        <SkeletonCard lines={5} />
        <SkeletonCard lines={5} />
      </div>
    </div>
  );
}

export function AdvancedDisclosure({
  title = 'Advanced Insights',
  subtitle = 'Detailed technical metrics and model diagnostics',
  defaultOpen = false,
  badge,
  children,
}: {
  title?: string;
  subtitle?: string;
  defaultOpen?: boolean;
  badge?: React.ReactNode;
  children: React.ReactNode;
}) {
  const [open, setOpen] = useState(defaultOpen);
  return (
    <section className={`cp-accordion ${open ? 'open' : ''}`}>
      <button
        type="button"
        className="cp-accordion-trigger"
        aria-expanded={open}
        onClick={() => setOpen((v) => !v)}
      >
        <div className="cp-accordion-copy">
          <span className="cp-accordion-title">
            <IconSparkles size={15} />
            <span>{title}</span>
            {badge}
          </span>
          {subtitle && <small>{subtitle}</small>}
        </div>
        <IconChevronDown size={17} className="cp-accordion-chevron" />
      </button>
      {open && <div className="cp-accordion-body">{children}</div>}
    </section>
  );
}

export function ProgressBar({
  label,
  value,
  max = 100,
  displayValue,
  tone = 'primary',
  hint,
}: {
  label: string;
  value: number;
  max?: number;
  displayValue?: string;
  tone?: 'primary' | 'positive' | 'warning' | 'danger';
  hint?: string;
}) {
  const pct = max > 0 ? Math.max(0, Math.min(100, (value / max) * 100)) : 0;
  return (
    <div className="cp-progress-item">
      <div className="cp-progress-row">
        <span className="cp-progress-label">{label}</span>
        <strong className="tabular">{displayValue ?? `${Math.round(pct)}%`}</strong>
      </div>
      <div className="cp-progress-track" role="progressbar" aria-valuenow={Math.round(pct)} aria-valuemin={0} aria-valuemax={100}>
        <div className={`cp-progress-fill tone-${tone}`} style={{ width: `${pct}%` }} />
      </div>
      {hint && <small>{hint}</small>}
    </div>
  );
}

export type DonutSegment = {
  label: string;
  value: number;
  color: string;
  formattedValue?: string;
};

export function DonutChart({
  segments,
  centerLabel,
  centerValue,
  size = 168,
}: {
  segments: DonutSegment[];
  centerLabel: string;
  centerValue: string;
  size?: number;
}) {
  const [hovered, setHovered] = useState<number | null>(null);
  const valid = segments.filter((s) => s.value > 0);
  const total = valid.reduce((sum, s) => sum + s.value, 0);
  const strokeWidth = 22;
  const radius = (size - strokeWidth) / 2;
  const circumference = 2 * Math.PI * radius;

  let offset = 0;
  return (
    <div className="cp-donut-wrap">
      <div className="cp-donut-svg-box" style={{ width: size, height: size }}>
        <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} role="img" aria-label={centerLabel}>
          <circle
            cx={size / 2}
            cy={size / 2}
            r={radius}
            fill="none"
            stroke="var(--surface-secondary)"
            strokeWidth={strokeWidth}
          />
          {total > 0 &&
            valid.map((seg, idx) => {
              const frac = seg.value / total;
              const len = Math.max(0, frac * circumference);
              const dashArray = `${len} ${circumference - len}`;
              const dashOffset = -offset;
              offset += len;
              return (
                <circle
                  key={seg.label}
                  cx={size / 2}
                  cy={size / 2}
                  r={radius}
                  fill="none"
                  stroke={seg.color}
                  strokeWidth={hovered === idx ? strokeWidth + 4 : strokeWidth}
                  strokeDasharray={dashArray}
                  strokeDashoffset={dashOffset}
                  transform={`rotate(-90 ${size / 2} ${size / 2})`}
                  style={{ transition: 'stroke-width 150ms ease, opacity 150ms ease', opacity: hovered === null || hovered === idx ? 1 : 0.45, cursor: 'pointer' }}
                  onMouseEnter={() => setHovered(idx)}
                  onMouseLeave={() => setHovered(null)}
                >
                  <title>{`${seg.label}: ${seg.formattedValue ?? seg.value} (${(frac * 100).toFixed(1)}%)`}</title>
                </circle>
              );
            })}
        </svg>
        <div className="cp-donut-center">
          <small>{hovered !== null && valid[hovered] ? valid[hovered].label : centerLabel}</small>
          <strong className="tabular">
            {hovered !== null && valid[hovered]
              ? (valid[hovered].formattedValue ?? String(valid[hovered].value))
              : centerValue}
          </strong>
        </div>
      </div>

      <div className="cp-donut-legend">
        {valid.length === 0 ? (
          <small>No breakdown data yet.</small>
        ) : (
          valid.map((seg, idx) => {
            const pct = total > 0 ? ((seg.value / total) * 100).toFixed(1) : '0.0';
            return (
              <div
                key={seg.label}
                className={`cp-donut-legend-row ${hovered === idx ? 'active' : ''}`}
                onMouseEnter={() => setHovered(idx)}
                onMouseLeave={() => setHovered(null)}
              >
                <span className="cp-donut-dot" style={{ backgroundColor: seg.color }} />
                <span className="cp-donut-legend-label">{seg.label}</span>
                <span className="tabular cp-donut-legend-val">{seg.formattedValue ?? seg.value}</span>
                <small className="tabular">{pct}%</small>
              </div>
            );
          })
        )}
      </div>
    </div>
  );
}

export type ToastMessage = {
  id: number;
  title: string;
  tone: 'positive' | 'warning' | 'danger' | 'info';
};

export function ToastContainer({
  toasts,
  onDismiss,
}: {
  toasts: ToastMessage[];
  onDismiss: (id: number) => void;
}) {
  if (toasts.length === 0) return null;
  return (
    <div className="cp-toast-stack" role="region" aria-label="Notifications" aria-live="polite">
      {toasts.map((t) => (
        <div key={t.id} className={`cp-toast tone-${t.tone}`}>
          <span className="cp-toast-icon">
            {t.tone === 'positive' ? (
              <IconCheck size={15} />
            ) : t.tone === 'warning' || t.tone === 'danger' ? (
              <IconAlert size={15} />
            ) : (
              <IconInfo size={15} />
            )}
          </span>
          <span className="cp-toast-text">{t.title}</span>
          <button
            type="button"
            className="ghost sm cp-toast-close"
            aria-label="Dismiss notification"
            onClick={() => onDismiss(t.id)}
          >
            <IconClose size={14} />
          </button>
        </div>
      ))}
    </div>
  );
}
