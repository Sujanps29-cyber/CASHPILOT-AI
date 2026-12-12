export type User = {
  id: number;
  email: string;
};

export type Business = {
  id: number;
  name: string;
  industry: string;
  size: string;
  currency: string;
  opening_balance: number;
  opening_date: string;
  reserve: number;
  horizon: number;
};

export type Party = {
  id: number;
  kind: string;
  name: string;
  terms: number;
  priority: number;
};

export type Invoice = {
  id: number;
  party_id: number;
  reference: string;
  amount: number;
  issue_date: string;
  due_date: string;
  kind: string;
  party_name: string;
  paid: number;
  outstanding: number;
  status: string;
};

export type Entry = {
  id: number;
  reference: string;
  direction: string;
  amount: number;
  day: string;
  category: string;
  invoice_id: number | null;
};

export type FinanceData = {
  parties: Party[];
  invoices: Invoice[];
  transactions: Entry[];
  metrics: Record<string, number>;
};

export type AppMode = 'simple' | 'research';

export type TabId =
  | 'Overview'
  | 'Analytics'
  | 'Data Science'
  | 'AI Predictions'
  | 'Forecasting'
  | 'Optimization'
  | 'Digital Twin'
  | 'Advanced'
  | 'Maintenance'
  | 'Review 2'
  | 'Business Settings'
  | 'Customers'
  | 'Suppliers'
  | 'Invoices'
  | 'Transactions';
