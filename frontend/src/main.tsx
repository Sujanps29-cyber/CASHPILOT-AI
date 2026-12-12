import React, { useEffect, useState, type FormEvent } from 'react';
import { createRoot } from 'react-dom/client';
import './style.css';
import Finance from './Finance';
import { apiRequest } from './api';
import { AppHeader, WorkspaceSidebar } from './components/AppShell';
import AuthView from './components/AuthView';
import BusinessSetupForm from './components/BusinessSetupForm';
import { Banner, Card } from './components/ui';
import type { Business, TabId, User } from './types';
import { parseMinorUnits } from './utils/format';
import { useAppMode } from './utils/mode';
import { useTheme } from './utils/theme';

function App() {
  const { theme, toggleTheme } = useTheme();
  const { mode, setMode, toggleMode } = useAppMode();
  const [user, setUser] = useState<User | null>(null);
  const [businesses, setBusinesses] = useState<Business[]>([]);
  const [selected, setSelected] = useState<number | null>(null);
  const [tab, setTab] = useState<TabId>('Overview');
  const [register, setRegister] = useState(false);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [adding, setAdding] = useState(false);
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);

  const active = businesses.find((b) => b.id === selected);

  async function loadBusinesses() {
    const rows = await apiRequest<Business[]>('/business');
    setBusinesses(rows);
    setSelected(rows[0]?.id ?? null);
  }

  useEffect(() => {
    apiRequest<User>('/auth/me')
      .then(async (u) => {
        setUser(u);
        await loadBusinesses();
      })
      .catch((e) => {
        if (e.message !== 'Authentication required') {
          setError(e.message);
        }
      })
      .finally(() => setLoading(false));
  }, []);

  async function perform(fn: () => Promise<void>) {
    setBusy(true);
    setError('');
    try {
      await fn();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Request failed');
    } finally {
      setBusy(false);
    }
  }

  function handleAuth(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    void perform(async () => {
      const u = await apiRequest<User>(
        `/auth/${register ? 'register' : 'login'}`,
        'POST',
        {
          email: form.get('email'),
          password: form.get('password'),
        }
      );
      setUser(u);
      await loadBusinesses();
    });
  }

  function handleOnboard(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    void perform(async () => {
      const created = await apiRequest<Business>('/business', 'POST', {
        name: form.get('name'),
        industry: form.get('industry'),
        size: form.get('size'),
        currency: form.get('currency'),
        opening_balance: parseMinorUnits(String(form.get('opening'))),
        reserve: parseMinorUnits(String(form.get('reserve'))),
        opening_date: form.get('date'),
        horizon: Number(form.get('horizon')),
      });
      setBusinesses((old) => [...old, created]);
      setSelected(created.id);
      setAdding(false);
      setTab('Overview');
    });
  }

  function handleSignOut() {
    void perform(async () => {
      await apiRequest('/auth/logout', 'POST');
      setUser(null);
      setBusinesses([]);
      setSelected(null);
      setAdding(false);
      setMobileNavOpen(false);
    });
  }

  function handleCreateDemo() {
    if (!active) return;
    if (
      window.confirm(
        'Create a separate synthetic demo business? Your current records will not change.'
      )
    ) {
      void perform(async () => {
        const created = await apiRequest<{ id: number }>(
          `/business/${active.id}/demo`,
          'POST'
        );
        await loadBusinesses();
        setSelected(created.id);
        setAdding(false);
        setTab('Overview');
      });
    }
  }

  return (
    <>
      <AppHeader
        user={user}
        activeBusiness={active}
        theme={theme}
        mode={mode}
        busy={busy}
        mobileNavOpen={mobileNavOpen}
        onToggleMobileNav={() => setMobileNavOpen((prev) => !prev)}
        onToggleTheme={toggleTheme}
        onSetMode={setMode}
        onSignOut={handleSignOut}
      />

      {error && (
        <div style={{ padding: '14px 24px 0' }}>
          <Banner tone="danger" role="alert">
            {error}
          </Banner>
        </div>
      )}

      {loading ? (
        <main className="workspace-main">
          <div className="workspace-container">
            <Card>
              <p role="status">Loading financial workspace…</p>
            </Card>
          </div>
        </main>
      ) : !user ? (
        <AuthView
          register={register}
          busy={busy}
          onToggleMode={(mode) => {
            setRegister(mode);
            setError('');
          }}
          onSubmit={handleAuth}
        />
      ) : (
        <div className={`workspace-shell ${sidebarCollapsed ? 'sidebar-collapsed' : ''}`}>
          <WorkspaceSidebar
            businesses={businesses}
            selectedId={selected}
            activeBusiness={active}
            activeTab={tab}
            mode={mode}
            addingBusiness={adding}
            busy={busy}
            collapsed={sidebarCollapsed}
            mobileOpen={mobileNavOpen}
            onToggleCollapse={() => setSidebarCollapsed((prev) => !prev)}
            onCloseMobile={() => setMobileNavOpen(false)}
            onSelectBusiness={(id) => {
              setSelected(id);
              setAdding(false);
            }}
            onSelectTab={(nextTab) => {
              setTab(nextTab);
              setAdding(false);
            }}
            onToggleMode={toggleMode}
            onAddBusiness={() => setAdding(true)}
            onCreateDemo={handleCreateDemo}
          />

          <main className="workspace-main">
            <div className="workspace-container">
              {!active || adding ? (
                <BusinessSetupForm
                  busy={busy}
                  canCancel={Boolean(active)}
                  onCancel={() => setAdding(false)}
                  onSubmit={handleOnboard}
                />
              ) : (
                <Finance
                  key={active.id}
                  business={active}
                  tab={tab}
                  mode={mode}
                  onTabChange={setTab}
                  onToggleMode={toggleMode}
                  onAddBusiness={() => setAdding(true)}
                  onCreateDemo={handleCreateDemo}
                  request={apiRequest}
                  minor={(v) => parseMinorUnits(v)}
                />
              )}
            </div>
          </main>
        </div>
      )}
    </>
  );
}

createRoot(document.getElementById('root')!).render(<App />);
