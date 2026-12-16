const CURRENCY_LOCALE: Record<string, string> = {
  INR: 'en-IN',
  USD: 'en-US',
  EUR: 'en-IE',
  GBP: 'en-GB',
  CAD: 'en-CA',
};

export function localeForCurrency(currency?: string): string {
  return (currency && CURRENCY_LOCALE[currency.toUpperCase()]) || 'en-US';
}

export function formatMoney(
  minorAmount: number | null | undefined,
  currency: string,
  maximumFractionDigits = 2
): string {
  if (minorAmount === null || minorAmount === undefined || Number.isNaN(minorAmount)) {
    return '—';
  }
  return new Intl.NumberFormat(localeForCurrency(currency), {
    style: 'currency',
    currency,
    maximumFractionDigits,
  }).format(minorAmount / 100);
}

export function formatCompactNumber(minorAmount: number, currency?: string): string {
  return (minorAmount / 100).toLocaleString(localeForCurrency(currency), {
    notation: 'compact',
    maximumFractionDigits: 1,
  });
}

export function formatPercent(ratio: number, digits = 1): string {
  return `${(ratio * 100).toFixed(digits)}%`;
}

export function formatNumber(value: number, digits = 3): string {
  return value.toFixed(digits);
}

export function formatLabel(key: string): string {
  return key.replaceAll('_', ' ');
}

export function parseMinorUnits(value: string, allowZero = true): number {
  const trimmed = value.trim();
  if (!/^\d{1,13}(\.\d{1,2})?$/.test(trimmed)) {
    throw new Error('Enter a valid monetary amount with up to two decimal places');
  }
  const [whole, frac = ''] = trimmed.split('.');
  const result = Number(whole) * 100 + Number(frac.padEnd(2, '0'));
  if (!Number.isSafeInteger(result)) {
    throw new Error('Amount is too large');
  }
  if (!allowZero && result <= 0) {
    throw new Error('Amount must be greater than zero');
  }
  return result;
}

export function toDecimalInput(minorAmount?: number | null): string {
  if (minorAmount === undefined || minorAmount === null) {
    return '';
  }
  return (minorAmount / 100).toFixed(2);
}

export function localTodayISO(): string {
  return new Date(Date.now() - new Date().getTimezoneOffset() * 60000)
    .toISOString()
    .slice(0, 10);
}

export function addDaysISO(baseISO: string, days: number): string {
  const d = new Date(`${baseISO}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() + days);
  return d.toISOString().slice(0, 10);
}
