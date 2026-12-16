import React, { type FormEvent } from 'react';
import { IconForecast, IconOptimization, IconTwin } from './Icons';

type AuthViewProps = {
  register: boolean;
  busy: boolean;
  onToggleMode: (register: boolean) => void;
  onSubmit: (e: FormEvent<HTMLFormElement>) => void;
};

export default function AuthView({
  register,
  busy,
  onToggleMode,
  onSubmit,
}: AuthViewProps) {
  return (
    <main className="auth-page">
      <div className="auth-grid">
        <section className="auth-editorial">
          <span className="eyebrow">Intelligent Cash Management</span>
          <h1 className="auth-headline">Clarity over every dollar, before it moves.</h1>
          <p className="auth-lead">
            Anticipate late customer payments, spot cash shortfalls weeks ahead, and plan
            supplier payments safely—grounded in your real business ledger.
          </p>

          <div className="auth-pillars">
            <div className="auth-pillar">
              <span className="auth-pillar-icon">
                <IconForecast size={17} />
              </span>
              <div>
                <strong>Cash Flow Forecasting</strong>
                <small>
                  30-to-90 day cash projections built directly from your bank balance, recurring
                  expenses, and open invoices.
                </small>
              </div>
            </div>

            <div className="auth-pillar">
              <span className="auth-pillar-icon">
                <IconOptimization size={17} />
              </span>
              <div>
                <strong>Smart Payment Planning</strong>
                <small>
                  Prioritize supplier bills automatically to capture early discounts, avoid late
                  fees, and protect your cash cushion.
                </small>
              </div>
            </div>

            <div className="auth-pillar">
              <span className="auth-pillar-icon">
                <IconTwin size={17} />
              </span>
              <div>
                <strong>What-If Cash Simulator</strong>
                <small>
                  Test slower collections, revenue dips, or unexpected bills safely without altering
                  your live ledger.
                </small>
              </div>
            </div>
          </div>
        </section>

        <section className="auth-card" aria-label={register ? 'Create an account' : 'Sign in'}>
          <div className="segmented" role="tablist" aria-label="Authentication mode">
            <button
              type="button"
              role="tab"
              aria-selected={!register}
              className={!register ? 'active' : ''}
              onClick={() => onToggleMode(false)}
            >
              Sign in
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={register}
              className={register ? 'active' : ''}
              onClick={() => onToggleMode(true)}
            >
              Create account
            </button>
          </div>

          <div>
            <h2>{register ? 'Create your workspace account' : 'Welcome back'}</h2>
            <small>
              {register
                ? 'Set up secure credentials to manage your business ledger.'
                : 'Sign in with your registered email and password.'}
            </small>
          </div>

          <form className="form-stack" onSubmit={onSubmit}>
            <label>
              Work email
              <input
                name="email"
                type="email"
                placeholder="finance@company.com"
                required
                autoComplete="email"
              />
            </label>

            <label>
              Password
              <input
                name="password"
                type="password"
                minLength={12}
                maxLength={128}
                placeholder="12–128 characters"
                required
                autoComplete={register ? 'new-password' : 'current-password'}
              />
            </label>

            <small>Passwords require 12 to 128 characters.</small>

            <button type="submit" disabled={busy}>
              {busy
                ? register
                  ? 'Creating account…'
                  : 'Signing in…'
                : register
                  ? 'Create account'
                  : 'Sign in'}
            </button>
          </form>
        </section>
      </div>
    </main>
  );
}
