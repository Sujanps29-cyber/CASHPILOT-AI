import React from 'react';
import { IconAlert, IconCheck, IconInfo } from './Icons';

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
  tone = 'default',
}: {
  label: React.ReactNode;
  value: string;
  hint?: string;
  badge?: React.ReactNode;
  tone?: 'default' | 'mint' | 'warning' | 'danger';
}) {
  const toneClass = tone === 'default' ? '' : `tone-${tone}`;
  return (
    <article className={`metric-card ${toneClass}`.trim()}>
      <div className="metric-label">
        <span>{label}</span>
        {badge}
      </div>
      <div className="metric-value">{value}</div>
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
  title = 'What does this do?',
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
