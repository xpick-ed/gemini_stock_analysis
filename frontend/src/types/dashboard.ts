export interface StockMention {
  code: string;
  name: string;
  sector: string;
  reason: string;
  episode_count?: number;
}

export interface AnalystFeedItem {
  source_id: string;
  source_name: string;
  source_role: string;
  category: "gooaye" | "kol" | "analyst_interview" | "tv_analyst" | "institutional_news";
  avatar_badge: string;
  platform: string;
  title: string;
  published_at: string;
  link: string;
  audio_url?: string;
  duration?: string;
  thumbnail?: string;
  ptt_note_url?: string;
  highlights: string[];
  summary_text: string;
  themes: string[];
  mentioned_stocks: StockMention[];
  sentiment: "偏多看旺" | "中性偏多" | "震盪審慎" | string;
  is_foreign_report?: boolean;
}

export interface ConsensusPick {
  code: string;
  name: string;
  sector: string;
  themes: string[];
  us_peers: string[];
  consensus_score: number;
  voice_score: number;
  chip_score: number;
  tech_score: number;
  action_tag: string;
  gooaye_mentioned: boolean;
  mentioned_by: string[];
  catalysts: string[];
  latest_price: number | null;
  daily_change_pct: number | null;
  return_20d_pct: number | null;
  above_20ma: boolean;
  above_60ma: boolean;
  foreign_net_lots: number;
  trust_net_lots: number;
  total_net_lots: number;
}

export interface CurvePoint {
  date: string;
  equity: number;
  drawdown: number;
}

export interface BacktestMetrics {
  total_return_pct: number;
  cagr_pct: number;
  annual_volatility_pct: number;
  sharpe_ratio: number;
  sortino_ratio: number;
  max_drawdown_pct: number;
  calmar_ratio: number;
  monthly_win_rate_pct: number;
  profit_factor: number;
  alpha_pct: number;
  beta: number;
  r_squared: number;
  rebalance_trades: number;
  final_1m_twd: number;
  yearly_returns: Record<string, number>;
}

export interface StrategyHolding {
  code: string;
  name: string;
  sector: string;
  weight_pct: number;
  latest_price: number;
  return_20d_pct: number;
  themes: string[];
}

export interface StrategyReport {
  id: string;
  name: string;
  short_name: string;
  badge: string;
  risk_level: string;
  rebalance_freq: string;
  philosophy: string;
  entry_rule: string;
  exit_rule: string;
  suitable_for: string;
  metrics: BacktestMetrics;
  equity_curve: CurvePoint[];
  current_holdings: StrategyHolding[];
  last_rebalance_date: string;
}

export interface InstitutionalRow {
  code: string;
  name: string;
  foreign_net_lots: number;
  trust_net_lots: number;
  dealer_net_lots: number;
  total_net_lots: number;
}

export interface BellwetherQuote {
  code: string;
  name: string;
  sector: string;
  themes: string[];
  latest_price: number;
  prev_close: number;
  daily_change_pct: number;
  return_20d_pct: number;
  above_20ma: boolean;
  above_60ma: boolean;
  vol_ratio: number;
  last_date: string;
}

export interface DashboardPayload {
  updated_at: string;
  refreshing: boolean;
  last_refresh_duration_sec: number;
  market_info: {
    taiex_close: number | null;
    taiex_change: number | null;
    taiex_change_pct: number | null;
    trading_date: string;
    institutional_date?: string;
  };
  bellwethers: BellwetherQuote[];
  hot_themes: { theme: string; mentions: number }[];
  gooaye: {
    channel_title: string;
    core_style: string;
    ai_executive_summary: string | null;
    hot_themes: { theme: string; count: number }[];
    tracked_supply_chain_stocks: StockMention[];
    episodes: AnalystFeedItem[];
  };
  analysts: {
    total_items: number;
    tv_analysts: AnalystFeedItem[];
    kol_and_interviews: AnalystFeedItem[];
    institutional_news: AnalystFeedItem[];
    all_feeds: AnalystFeedItem[];
  };
  institutional: {
    trading_date: string;
    top_investment_trust: InstitutionalRow[];
    top_foreign_buy: InstitutionalRow[];
  };
  consensus_picks: ConsensusPick[];
  backtest: {
    period: {
      start_date: string;
      end_date: string;
      trading_days: number;
      universe_count: number;
      transaction_cost_note: string;
    };
    benchmark: {
      id: string;
      name: string;
      short_name: string;
      metrics: BacktestMetrics;
      equity_curve: CurvePoint[];
    };
    strategies: StrategyReport[];
  };
  universe: {
    code: string;
    name: string;
    sector: string;
    tier: string;
    themes: string[];
  }[];
}

export interface CustomBacktestResponse {
  stock: {
    code: string;
    name: string;
    sector: string;
    themes: string[];
    latest_price: number;
    latest_rsi14: number;
    above_20ma: boolean;
    above_60ma: boolean;
    live_signal: string;
  };
  strategy_id: string;
  period: {
    start_date: string;
    end_date: string;
    trading_days: number;
  };
  strategy_metrics: BacktestMetrics;
  buy_hold_metrics: BacktestMetrics;
  strategy_curve: CurvePoint[];
  buy_hold_curve: CurvePoint[];
  recent_trades: {
    entry_date: string;
    exit_date: string;
    entry_price: number;
    exit_price: number;
    return_pct: number;
    holding_days: number;
    status: string;
  }[];
}
