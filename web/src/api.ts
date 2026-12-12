import type {
  AdSpendItem,
  CohortMetric,
  CohortsResponse,
  CostSettings,
  ForecastResponse,
  HealthResponse,
  OverviewResponse,
  PaybackResponse,
  PnlResponse,
  ProductJourneyResponse,
  RepurchaseResponse,
  SettingsResponse,
  SkuCostItem,
  SubscriptionsResponse,
} from './types';

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, init);
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const data = await res.json();
      if (typeof data?.detail === 'string') {
        detail = data.detail;
      } else if (Array.isArray(data?.detail)) {
        detail = data.detail
          .map((d: { msg?: string; loc?: string[] }) => `${d.loc?.slice(-1)[0] ?? 'field'}: ${d.msg ?? 'invalid'}`)
          .join('; ');
      }
    } catch {
      const txt = await res.text().catch(() => '');
      if (txt) detail = txt.slice(0, 240);
    }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

export const api = {
  health: () => request<HealthResponse>('/api/health'),
  overview: () => request<OverviewResponse>('/api/overview'),

  cohorts: (metric: CohortMetric, channel: string, orderType: 'all' | 'subscription' | 'one_time') => {
    const qs = new URLSearchParams({ metric, order_type: orderType });
    if (channel && channel !== 'all') qs.set('channel', channel);
    return request<CohortsResponse>(`/api/cohorts?${qs.toString()}`);
  },

  payback: (groupBy: 'channel' | 'cohort') =>
    request<PaybackResponse>(`/api/payback?group_by=${encodeURIComponent(groupBy)}`),

  listAdSpend: (channel?: string) => {
    const qs = new URLSearchParams({ limit: '250' });
    if (channel && channel !== 'all') qs.set('channel', channel);
    return request<{ items: AdSpendItem[]; count: number }>(`/api/ad-spend?${qs.toString()}`);
  },

  createAdSpend: (payload: { spend_date: string; channel: string; spend: number; notes: string }) =>
    request<{ status: string; item: AdSpendItem }>('/api/ad-spend', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),

  updateAdSpend: (id: string, payload: { spend_date: string; channel: string; spend: number; notes: string }) =>
    request<{ status: string; item: AdSpendItem }>(`/api/ad-spend/${encodeURIComponent(id)}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),

  deleteAdSpend: (id: string) =>
    request<{ status: string; deleted: string }>(`/api/ad-spend/${encodeURIComponent(id)}`, {
      method: 'DELETE',
    }),

  repurchase: () => request<RepurchaseResponse>('/api/repurchase'),

  productJourney: (minCustomers = 1) =>
    request<ProductJourneyResponse>(`/api/product-journey?min_customers=${minCustomers}`),

  subscriptions: () => request<SubscriptionsResponse>('/api/subscriptions'),

  pnl: (granularity: 'daily' | 'monthly', startDate?: string, endDate?: string) => {
    const qs = new URLSearchParams({ granularity });
    if (startDate) qs.set('start_date', startDate);
    if (endDate) qs.set('end_date', endDate);
    return request<PnlResponse>(`/api/pnl?${qs.toString()}`);
  },

  listSkuCosts: () => request<{ items: SkuCostItem[]; count: number }>('/api/sku-costs'),

  createSkuCost: (payload: {
    sku: string;
    product_name: string;
    category: string;
    unit_price: number;
    cogs: number;
  }) =>
    request<{ status: string; item: SkuCostItem }>('/api/sku-costs', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),

  updateSkuCost: (
    sku: string,
    payload: { product_name: string; category: string; unit_price: number; cogs: number }
  ) =>
    request<{ status: string; item: SkuCostItem }>(`/api/sku-costs/${encodeURIComponent(sku)}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),

  deleteSkuCost: (sku: string) =>
    request<{ status: string; deleted: string }>(`/api/sku-costs/${encodeURIComponent(sku)}`, {
      method: 'DELETE',
    }),

  updateCostSettings: (payload: Partial<CostSettings>) =>
    request<{ status: string; cost_settings: CostSettings }>('/api/cost-settings', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),

  forecast: (horizonDays = 90) =>
    request<ForecastResponse>(`/api/forecast?horizon_days=${horizonDays}`),

  uploadShopifyCsv: async (file: File, mode: 'replace' | 'append') => {
    const form = new FormData();
    form.append('file', file);
    form.append('mode', mode);
    return request<{
      status: string;
      mode: string;
      orders_imported: number;
      line_items_imported: number;
      customers_imported: number;
    }>('/api/data/upload-csv', {
      method: 'POST',
      body: form,
    });
  },

  syncShopify: (mode: 'replace' | 'append', maxPages = 10) =>
    request<{
      status: string;
      orders_imported: number;
      line_items_imported: number;
      customers_imported: number;
      pages_fetched: number;
    }>('/api/data/sync-shopify', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ mode, max_pages: maxPages }),
    }),

  resetDemo: () =>
    request<{ status: string; orders: number; customers: number }>('/api/data/reset-demo', {
      method: 'POST',
    }),

  settings: () => request<SettingsResponse>('/api/settings'),

  saveSettings: (values: Record<string, string>) =>
    request<SettingsResponse & { status: string; updated_keys: string[]; count: number }>('/api/settings', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ values }),
    }),
};
