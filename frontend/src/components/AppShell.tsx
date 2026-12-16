import React from 'react';
import type { AppMode, Business, TabId, User } from '../types';
import type { Theme } from '../utils/theme';
import {
  BrandMark,
  IconAdvanced,
  IconAnalytics,
  IconChevronLeft,
  IconChevronRight,
  IconClose,
  IconCustomers,
  IconDataScience,
  IconForecast,
  IconInvoices,
  IconLogOut,
  IconMaintenance,
  IconMenu,
  IconMoon,
  IconOptimization,
  IconOverview,
  IconPlus,
  IconPredictions,
  IconSun,
  IconSuppliers,
  IconTransactions,
  IconTwin,
} from './Icons';
import { Badge } from './ui';

type NavGroup = {
  label: string;
  items: { id: TabId; label: string; icon: React.ReactNode }[];
};

const SIMPLE_NAV_GROUPS: NavGroup[] = [
  {
    label: 'WORKSPACE',
    items: [
      { id: 'Overview', label: 'Dashboard', icon: <IconOverview size={16} /> },
    ],
  },
  {
    label: 'FINANCIAL INTELLIGENCE',
    items: [
      { id: 'AI Predictions', label: 'Payment Predictions', icon: <IconPredictions size={16} /> },
      { id: 'Forecasting', label: 'Cash Flow Forecast', icon: <IconForecast size={16} /> },
      { id: 'Optimization', label: 'Payment Planner', icon: <IconOptimization size={16} /> },
      { id: 'Digital Twin', label: 'What-If Simulator', icon: <IconTwin size={16} /> },
    ],
  },
  {
    label: 'BUSINESS MANAGEMENT',
    items: [
      { id: 'Customers', label: 'Customers', icon: <IconCustomers size={16} /> },
      { id: 'Suppliers', label: 'Suppliers', icon: <IconSuppliers size={16} /> },
      { id: 'Invoices', label: 'Invoices', icon: <IconInvoices size={16} /> },
      { id: 'Transactions', label: 'Transactions', icon: <IconTransactions size={16} /> },
    ],
  },
  {
    label: 'SETTINGS',
    items: [
      { id: 'Business Settings', label: 'Business Settings', icon: <IconMaintenance size={16} /> },
    ],
  },
];

const RESEARCH_NAV_GROUPS: NavGroup[] = [
  {
    label: 'DATA SCIENCE',
    items: [
      { id: 'Data Science', label: 'Data Science Studio', icon: <IconDataScience size={16} /> },
    ],
  },
  {
    label: 'ARTIFICIAL INTELLIGENCE',
    items: [
      { id: 'AI Predictions', label: 'AI Predictions & Models', icon: <IconPredictions size={16} /> },
    ],
  },
  {
    label: 'ADVANCED ANALYTICS',
    items: [
      { id: 'Analytics', label: 'Financial Analytics', icon: <IconAnalytics size={16} /> },
      { id: 'Advanced', label: 'Segmentation & Anomalies', icon: <IconAdvanced size={16} /> },
    ],
  },
  {
    label: 'OPTIMIZATION RESEARCH',
    items: [
      { id: 'Forecasting', label: 'Cash Flow Forecasting', icon: <IconForecast size={16} /> },
      { id: 'Optimization', label: 'FIFO / Greedy / CBC MILP', icon: <IconOptimization size={16} /> },
      { id: 'Digital Twin', label: 'Financial Digital Twin', icon: <IconTwin size={16} /> },
    ],
  },
  {
    label: 'KNOWLEDGE & GOVERNANCE',
    items: [
      { id: 'Maintenance', label: 'Knowledge, Rules & Models', icon: <IconMaintenance size={16} /> },
      { id: 'Review 2', label: 'Academic Review', icon: <IconAnalytics size={16} /> },
    ],
  },
  {
    label: 'OPERATIONS & SETTINGS',
    items: [
      { id: 'Overview', label: 'Dashboard', icon: <IconOverview size={16} /> },
      { id: 'Customers', label: 'Customers', icon: <IconCustomers size={16} /> },
      { id: 'Suppliers', label: 'Suppliers', icon: <IconSuppliers size={16} /> },
      { id: 'Invoices', label: 'Invoices', icon: <IconInvoices size={16} /> },
      { id: 'Transactions', label: 'Transactions', icon: <IconTransactions size={16} /> },
      { id: 'Business Settings', label: 'Business Settings', icon: <IconMaintenance size={16} /> },
    ],
  },
];

type AppHeaderProps = {
  user: User | null;
  activeBusiness?: Business;
  theme: Theme;
  mode: AppMode;
  busy: boolean;
  mobileNavOpen?: boolean;
  onToggleMobileNav?: () => void;
  onToggleTheme: () => void;
  onSetMode: (mode: AppMode) => void;
  onSignOut: () => void;
};

export function AppHeader({
  user,
  activeBusiness,
  theme,
  mode,
  busy,
  mobileNavOpen,
  onToggleMobileNav,
  onToggleTheme,
  onSetMode,
  onSignOut,
}: AppHeaderProps) {
  return (
    <header className="app-header">
      <div className="header-left">
        {user && onToggleMobileNav && (
          <button
            type="button"
            className="icon-btn mobile-menu-btn"
            aria-label={mobileNavOpen ? 'Close navigation menu' : 'Open navigation menu'}
            aria-expanded={mobileNavOpen}
            onClick={onToggleMobileNav}
          >
            {mobileNavOpen ? <IconClose size={18} /> : <IconMenu size={18} />}
          </button>
        )}

        <div className="brand-lockup">
          <BrandMark size={26} />
          <span>
            CashPilot <span className="brand-accent">AI</span>
          </span>
        </div>

        {activeBusiness && (
          <>
            <span className="header-divider" aria-hidden="true" />
            <div className="header-context">
              <span className="header-business-name">{activeBusiness.name}</span>
              <Badge tone="neutral">{activeBusiness.currency}</Badge>
            </div>
          </>
        )}
      </div>

      <div className="header-right">
        {user && (
          <div className="mode-switch" role="group" aria-label="Workspace view mode">
            <button
              type="button"
              className={`mode-btn ${mode === 'simple' ? 'active' : ''}`}
              aria-pressed={mode === 'simple'}
              onClick={() => onSetMode('simple')}
            >
              Standard
            </button>
            <button
              type="button"
              className={`mode-btn ${mode === 'research' ? 'active' : ''}`}
              aria-pressed={mode === 'research'}
              onClick={() => onSetMode('research')}
            >
              Research
            </button>
          </div>
        )}

        <button
          type="button"
          className="secondary sm"
          onClick={onToggleTheme}
          aria-label={`Switch to ${theme === 'light' ? 'dark' : 'light'} theme`}
          title={`Switch to ${theme === 'light' ? 'dark' : 'light'} theme`}
        >
          {theme === 'light' ? <IconMoon size={14} /> : <IconSun size={14} />}
          <span className="hide-xs">{theme === 'light' ? 'Dark' : 'Light'}</span>
        </button>

        {user && (
          <>
            <span className="user-chip" title={user.email}>
              {user.email}
            </span>
            <button
              type="button"
              className="secondary sm"
              disabled={busy}
              onClick={onSignOut}
              aria-label="Sign out"
            >
              <IconLogOut size={14} />
              <span className="hide-xs">Sign out</span>
            </button>
          </>
        )}
      </div>
    </header>
  );
}

type WorkspaceSidebarProps = {
  businesses: Business[];
  selectedId: number | null;
  activeBusiness?: Business;
  activeTab: TabId;
  mode: AppMode;
  addingBusiness: boolean;
  busy: boolean;
  collapsed: boolean;
  mobileOpen: boolean;
  onToggleCollapse: () => void;
  onCloseMobile: () => void;
  onSelectBusiness: (id: number) => void;
  onSelectTab: (tab: TabId) => void;
  onToggleMode: () => void;
  onAddBusiness: () => void;
  onCreateDemo: () => void;
};

export function WorkspaceSidebar({
  businesses,
  selectedId,
  activeBusiness,
  activeTab,
  mode,
  addingBusiness,
  busy,
  collapsed,
  mobileOpen,
  onToggleCollapse,
  onCloseMobile,
  onSelectBusiness,
  onSelectTab,
  onToggleMode,
  onAddBusiness,
  onCreateDemo,
}: WorkspaceSidebarProps) {
  const groups = mode === 'simple' ? SIMPLE_NAV_GROUPS : RESEARCH_NAV_GROUPS;
  return (
    <>
      <div
        className={`sidebar-backdrop ${mobileOpen ? 'open' : ''}`}
        onClick={onCloseMobile}
        aria-hidden="true"
      />
      <aside
        className={`sidebar ${mobileOpen ? 'open' : ''}`}
        aria-label="Workspace navigation"
      >
        <div className="sidebar-top-row">
          {!collapsed && <span className="sidebar-label">ENTITY</span>}
          <button
            type="button"
            className="icon-btn sm"
            onClick={onToggleCollapse}
            aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
            title={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
          >
            {collapsed ? <IconChevronRight size={15} /> : <IconChevronLeft size={15} />}
          </button>
        </div>

        <div className="sidebar-section">
          <div className="sidebar-business-box">
            {businesses.length > 0 ? (
              <label>
                Active entity
                <select
                  value={selectedId ?? ''}
                  onChange={(e) => {
                    onSelectBusiness(Number(e.target.value));
                    onCloseMobile();
                  }}
                >
                  {businesses.map((b) => (
                    <option key={b.id} value={b.id}>
                      {b.name} ({b.currency} · #{b.id})
                    </option>
                  ))}
                </select>
              </label>
            ) : (
              <small>No business configured yet.</small>
            )}

            {activeBusiness && (
              <div className="sidebar-business-meta">
                <span>{activeBusiness.industry}</span>
                <span className="tabular">{activeBusiness.horizon}d</span>
              </div>
            )}

            <div className="sidebar-actions">
              <button
                type="button"
                className="secondary sm"
                disabled={busy}
                onClick={() => {
                  onAddBusiness();
                  onCloseMobile();
                }}
              >
                <IconPlus size={14} />
                <span>Add business</span>
              </button>

              {activeBusiness && (
                <button
                  type="button"
                  className="ghost sm"
                  style={{ justifyContent: 'flex-start' }}
                  disabled={busy}
                  onClick={() => {
                    onCreateDemo();
                    onCloseMobile();
                  }}
                >
                  <span>Create synthetic demo</span>
                </button>
              )}
            </div>
          </div>
        </div>

        {activeBusiness && !addingBusiness && (
          <>
            {groups.map((group) => (
              <nav
                key={group.label}
                className="sidebar-section"
                aria-label={group.label}
              >
                <span className="sidebar-label">{group.label}</span>
                <div className="nav-list">
                  {group.items.map((item) => {
                    const isActive = activeTab === item.id;
                    return (
                      <button
                        key={item.id}
                        type="button"
                        title={collapsed ? item.label : undefined}
                        className={`nav-item ${isActive ? 'active' : ''}`}
                        aria-current={isActive ? 'page' : undefined}
                        onClick={() => {
                          onSelectTab(item.id);
                          onCloseMobile();
                        }}
                      >
                        {item.icon}
                        <span>{item.label}</span>
                      </button>
                    );
                  })}
                </div>
              </nav>
            ))}
            <div className="sidebar-section">
              <button
                type="button"
                className="secondary sm sidebar-mode-btn"
                style={{ width: '100%', justifyContent: 'center' }}
                onClick={() => {
                  onToggleMode();
                  onCloseMobile();
                }}
              >
                {mode === 'simple' ? 'Switch to Research Mode' : 'Switch to Standard Mode'}
              </button>
            </div>
          </>
        )}
      </aside>
    </>
  );
}
