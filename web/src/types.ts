export interface HealthResponse {
  status: string;
  service: string;
  version: string;
  port: number;
  brand_name: string;
  live_keys_configured: boolean;
  is_demo_data: boolean;
  data_source: 'demo' | 'csv' | 'shopify' | string;
  order_count: number;
  customer_count: number;
  min_date: string | null;
  max_date: string | null;
}

export interface StoreSummary {
  order_count: number;
  customer_count: number;
  min_date: string | null;
  max_date: string | null;
  channels: string[];
  data_source: string;
  last_synced_at: string;
}

export interface PnlRow {
  period: string;
  orders: number;
  new_customers: number;
  repeat_orders: number;
  gross_revenue: number;
  discounts: number;
  refunds: number;
  net_revenue: number;
  shipping_revenue: number;
  cogs: number;
  shipping_cost: number;
  payment_fees: number;
  handling_cost: number;
  gross_profit: number;
  ad_spend: number;
  contribution_margin: number;
  contribution_margin_pct: number;
  mer: number | null;
}

export interface CostSettings {
  shipping_cost_per_order: number;
  payment_fee_pct: number;
  payment_fee_fixed: number;
  handling_cost_per_order: number;
  default_cogs_pct: number;
}

export interface OverviewResponse {
  store: StoreSummary;
  kpis: {
    gross_revenue: number;
    net_revenue: number;
    gross_profit: number;
    ad_spend: number;
    contribution_margin: number;
    contribution_margin_pct: number;
    mer: number | null;
    orders: number;
    customers: number;
    aov: number;
    repeat_rate_pct: number;
    median_days_1_to_2: number | null;
    blended_cac: number;
    blended_breakeven_day: number | null;
    blended_rev_ltv_90d: number | null;
    blended_margin_ltv_90d: number | null;
    blended_rev_ltv_365d: number | null;
    subscription_share_pct: number;
  };
  monthly_pnl: PnlRow[];
  channel_payback: Array<{
    channel: string;
    customers: number;
    cac: number;
    margin_ltv_90d: number | null;
    margin_ltv_180d: number | null;
    breakeven_day: number | null;
    ltv_cac_180d: number | null;
  }>;
  subscription_split: SubscriptionSegment[];
}

export type CohortMetric = 'revenue_ltv' | 'margin_ltv' | 'retention_pct';

export interface CohortRow {
  cohort_month: string;
  customers: number;
  mature_counts: Record<string, number>;
  revenue_ltv: Record<string, number | null>;
  margin_ltv: Record<string, number | null>;
  retention_pct: Record<string, number | null>;
}

export interface CohortsResponse {
  metric: CohortMetric;
  channel: string;
  order_type: 'all' | 'subscription' | 'one_time';
  horizons: number[];
  cohorts: CohortRow[];
  summary: {
    cohort_month: string;
    customers: number;
    revenue_ltv: Record<string, number | null>;
    margin_ltv: Record<string, number | null>;
    retention_pct: Record<string, number | null>;
  } | null;
  channels: string[];
  max_date: string | null;
}

export interface PaybackPoint {
  day: number;
  mature_customers: number;
  revenue_ltv: number | null;
  margin_ltv: number | null;
  net_profit_vs_cac: number | null;
}

export interface PaybackGroup {
  group: string;
  customers: number;
  total_ad_spend: number;
  cac: number;
  breakeven_day: number | null;
  revenue_ltv_90d: number | null;
  margin_ltv_90d: number | null;
  margin_ltv_180d: number | null;
  margin_ltv_365d: number | null;
  ltv_cac_90d: number | null;
  ltv_cac_180d: number | null;
  ltv_cac_365d: number | null;
  curve: PaybackPoint[];
}

export interface PaybackResponse {
  group_by: 'channel' | 'cohort';
  days: number[];
  groups: PaybackGroup[];
  blended: PaybackGroup | null;
}

export interface AdSpendItem {
  id: string;
  spend_date: string;
  channel: string;
  spend: number;
  notes: string;
  data_source: string;
}

export interface RepurchaseResponse {
  summary: {
    total_customers: number;
    repeat_customers: number;
    repeat_rate_pct: number;
    second_to_third_rate_pct: number;
    third_to_fourth_rate_pct: number;
    avg_orders_per_customer: number;
    median_days_1_to_2: number | null;
    mean_days_1_to_2: number | null;
    p75_days_1_to_2: number | null;
    median_days_2_to_3: number | null;
    mean_days_2_to_3: number | null;
    p75_days_2_to_3: number | null;
  };
  histogram: Array<{
    bucket: string;
    min_days: number;
    max_days: number | null;
    first_to_second_count: number;
    first_to_second_pct: number;
    second_to_third_count: number;
    second_to_third_pct: number;
  }>;
}

export interface ProductTransition {
  first_sku: string;
  first_product: string;
  second_sku: string;
  second_product: string;
  customers: number;
  transition_pct: number;
  avg_days_between: number;
  avg_second_order_rev: number;
}

export interface ProductJourneyResponse {
  summary: {
    total_repeat_journeys: number;
    unique_paths: number;
    same_sku_reorder_pct: number;
    cross_sell_pct: number;
    top_path: ProductTransition | null;
  };
  sankey: {
    nodes: Array<{ name: string; side: 'source' | 'target' }>;
    links: Array<{
      source: number;
      target: number;
      source_label: string;
      target_label: string;
      value: number;
      transition_pct: number;
      avg_days_between: number;
    }>;
  };
  transitions: ProductTransition[];
}

export interface SubscriptionSegment {
  segment: 'subscription' | 'one_time' | string;
  label: string;
  customers: number;
  customer_share_pct: number;
  first_order_aov: number | null;
  avg_orders_per_customer: number | null;
  repeat_rate_pct: number | null;
  revenue_ltv: Record<string, number | null>;
  margin_ltv: Record<string, number | null>;
  retention_pct: Record<string, number | null>;
}

export interface SubscriptionsResponse {
  segments: SubscriptionSegment[];
  curve: Array<{
    day: number;
    subscription_rev_ltv: number | null;
    one_time_rev_ltv: number | null;
    subscription_margin_ltv: number | null;
    one_time_margin_ltv: number | null;
  }>;
  monthly_cohorts: Array<{
    cohort_month: string;
    sub_customers: number;
    onetime_customers: number;
    sub_share_pct: number;
    sub_rev_ltv_90d: number | null;
    onetime_rev_ltv_90d: number | null;
    sub_margin_ltv_90d: number | null;
    onetime_margin_ltv_90d: number | null;
  }>;
}

export interface PnlResponse {
  granularity: 'daily' | 'monthly';
  start_date: string | null;
  end_date: string | null;
  cost_settings: CostSettings;
  rows: PnlRow[];
  totals: Omit<PnlRow, 'period'>;
}

export interface SkuCostItem {
  sku: string;
  product_name: string;
  category: string;
  unit_price: number;
  cogs: number;
  gross_margin_pct: number;
  units_sold: number;
  total_revenue: number;
  has_custom_cogs: boolean;
}

export interface ForecastResponse {
  is_estimate: boolean;
  estimate_disclaimer: string;
  horizon_days: number;
  history_days: number;
  history_warning: string | null;
  optional_pymc_available: boolean;
  revenue_forecast: {
    method: string;
    params: Record<string, number>;
    summary: {
      hist_last_90d_revenue: number;
      forecast_total_revenue: number;
      forecast_lower_80_total: number;
      forecast_upper_80_total: number;
      forecast_lower_95_total: number;
      forecast_upper_95_total: number;
      projected_change_pct: number;
      mape_pct: number | null;
    };
    series: Array<{
      date: string;
      is_forecast: boolean;
      actual_revenue: number | null;
      forecast_revenue: number | null;
      lower_80: number | null;
      upper_80: number | null;
      lower_95: number | null;
      upper_95: number | null;
    }>;
  };
  clv_model: {
    method: string;
    params: Record<string, number>;
    summary: {
      customers_modeled?: number;
      avg_predicted_aov?: number;
      existing_base_next_90d_revenue?: number;
      existing_base_next_90d_p10?: number;
      existing_base_next_90d_p90?: number;
      existing_base_next_180d_revenue?: number;
      existing_base_next_365d_revenue?: number;
      avg_predicted_365d_ltv?: number;
      avg_predicted_365d_margin_ltv?: number;
    };
    cohorts: Array<{
      cohort_month: string;
      customers: number;
      historical_ltv: number;
      predicted_incremental_90d: number;
      predicted_ltv_90d: number;
      predicted_ltv_90d_p10: number;
      predicted_ltv_90d_p90: number;
      predicted_ltv_365d: number;
      predicted_ltv_365d_p10: number;
      predicted_ltv_365d_p90: number;
      predicted_margin_ltv_365d: number;
      expected_orders_next_90d: number;
    }>;
  };
}

export interface SettingRow {
  key: string;
  group: string;
  label: string;
  secret: boolean;
  placeholder: string;
  help: string;
  configured: boolean;
  masked_value: string;
}

export interface IntegrationStatus {
  id: string;
  name: string;
  category: string;
  configured: boolean;
  status: string;
  detail: string;
  docs_hint: string;
}

export interface SettingsResponse {
  settings: SettingRow[];
  integrations: IntegrationStatus[];
  cost_settings: CostSettings;
  live_keys_configured: boolean;
}
