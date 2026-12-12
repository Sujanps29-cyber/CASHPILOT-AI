import React, { type FormEvent } from 'react';
import { Card, PageHeader } from './ui';
import { localTodayISO } from '../utils/format';

type BusinessSetupFormProps = {
  busy: boolean;
  canCancel: boolean;
  onCancel: () => void;
  onSubmit: (e: FormEvent<HTMLFormElement>) => void;
};

export default function BusinessSetupForm({
  busy,
  canCancel,
  onCancel,
  onSubmit,
}: BusinessSetupFormProps) {
  return (
    <div className="onboarding-wrap">
      <div className="card-stack">
        <PageHeader
          eyebrow="Business Onboarding"
          title="Set up your financial workspace"
          subtitle="Configure your opening cash position, minimum reserve threshold, and default forecast horizon."
        />
        <Card>
          <form className="form-stack" onSubmit={onSubmit}>
            <div className="form-grid">
              <label>
                Business name
                <input
                  name="name"
                  placeholder="Acme Manufacturing Pvt Ltd"
                  required
                  maxLength={120}
                />
              </label>

              <label>
                Industry
                <input
                  name="industry"
                  placeholder="Manufacturing, SaaS, Retail…"
                  required
                  maxLength={100}
                />
              </label>

              <label>
                Business size
                <select name="size" defaultValue="small">
                  <option value="micro">Micro</option>
                  <option value="small">Small</option>
                  <option value="medium">Medium</option>
                </select>
              </label>

              <label>
                Currency
                <select name="currency" defaultValue="INR">
                  <option value="INR">INR (Indian Rupee)</option>
                  <option value="USD">USD (US Dollar)</option>
                  <option value="EUR">EUR (Euro)</option>
                  <option value="GBP">GBP (British Pound)</option>
                  <option value="CAD">CAD (Canadian Dollar)</option>
                </select>
              </label>

              <label>
                Opening balance
                <input
                  name="opening"
                  inputMode="decimal"
                  defaultValue="0"
                  required
                />
              </label>

              <label>
                Opening date
                <input
                  type="date"
                  name="date"
                  defaultValue={localTodayISO()}
                  required
                />
              </label>

              <label>
                Minimum cash reserve
                <input
                  name="reserve"
                  inputMode="decimal"
                  defaultValue="0"
                  required
                />
              </label>

              <label>
                Default forecast horizon
                <select name="horizon" defaultValue="30">
                  {[7, 14, 30, 60, 90].map((n) => (
                    <option key={n} value={n}>
                      {n} days
                    </option>
                  ))}
                </select>
              </label>
            </div>

            <div className="controls-row">
              <button type="submit" disabled={busy}>
                {busy ? 'Creating workspace…' : 'Create business'}
              </button>
              {canCancel && (
                <button
                  type="button"
                  className="secondary"
                  disabled={busy}
                  onClick={onCancel}
                >
                  Cancel
                </button>
              )}
            </div>
          </form>
        </Card>
      </div>
    </div>
  );
}
