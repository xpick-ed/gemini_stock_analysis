"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  Activity,
  AlertCircle,
  ArrowUpRight,
  BarChart3,
  CheckCircle2,
  ChevronRight,
  ExternalLink,
  Flame,
  Headphones,
  LineChart,
  PlayCircle,
  Radio,
  RefreshCw,
  Search,
  Settings2,
  ShieldCheck,
  Sparkles,
  TrendingUp,
  Users,
  Zap,
} from "lucide-react";
import EquityChart from "@/components/EquityChart";
import type {
  AnalystFeedItem,
  ConsensusPick,
  CustomBacktestResponse,
  DashboardPayload,
  StrategyReport,
} from "@/types/dashboard";

type TabId = "overview" | "gooaye" | "analysts" | "strategies" | "custom";

// Taiwan market convention: Red = Up (紅漲), Green = Down (綠跌)
function twColor(val: number | null | undefined): string {
  if (val === null || val === undefined || val === 0) return "text-slate-300";
  return val > 0 ? "text-rose-400" : "text-emerald-400";
}

function twBgBadge(val: number | null | undefined): string {
  if (val === null || val === undefined || val === 0)
    return "bg-slate-800 text-slate-300 border-slate-700";
  return val > 0
    ? "bg-rose-500/15 text-rose-400 border-rose-500/30"
    : "bg-emerald-500/15 text-emerald-400 border-emerald-500/30";
}

function sentimentBadge(s: string): string {
  if (s.includes("偏多") || s.includes("看旺"))
    return "bg-rose-500/15 text-rose-300 border-rose-500/30";
  if (s.includes("審慎") || s.includes("震盪"))
    return "bg-amber-500/15 text-amber-300 border-amber-500/30";
  return "bg-sky-500/15 text-sky-300 border-sky-500/30";
}

const IS_STATIC_SITE = process.env.NEXT_PUBLIC_STATIC_MODE === "true";
const BASE_PATH = process.env.NEXT_PUBLIC_BASE_PATH || "";
const GITHUB_REPO = process.env.NEXT_PUBLIC_GITHUB_REPO || "xpick-ed/gemini_stock_analysis";

export default function HomePage() {
  const [data, setData] = useState<DashboardPayload | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState<TabId>("overview");

  // Live refresh controls
  const [isRefreshing, setIsRefreshing] = useState<boolean>(false);
  const [refreshToast, setRefreshToast] = useState<string | null>(null);
  const [showSettings, setShowSettings] = useState<boolean>(false);
  const [geminiKey, setGeminiKey] = useState<string>("");
  const [forcePriceSync, setForcePriceSync] = useState<boolean>(false);

  // Overview filter state
  const [selectedTheme, setSelectedTheme] = useState<string>("ALL");
  const [instSubTab, setInstSubTab] = useState<"trust" | "foreign">("trust");

  // Analysts filter state
  const [analystCategory, setAnalystCategory] = useState<string>("all");
  const [analystQuery, setAnalystQuery] = useState<string>("");

  // Strategy tab state
  const [selectedStrategyId, setSelectedStrategyId] = useState<string>("gooaye_momentum");
  const [chartMode, setChartMode] = useState<"equity" | "drawdown">("equity");

  // Custom Stock 10Y Backtest state
  const [customCode, setCustomCode] = useState<string>("2330");
  const [customStrategyId, setCustomStrategyId] = useState<string>("gooaye_momentum");
  const [customLoading, setCustomLoading] = useState<boolean>(false);
  const [customResult, setCustomResult] = useState<CustomBacktestResponse | null>(null);
  const [customError, setCustomError] = useState<string | null>(null);

  const loadDashboard = useCallback(async () => {
    try {
      setError(null);
      let json: DashboardPayload | null = null;
      if (!IS_STATIC_SITE) {
        const resp = await fetch("/api/dashboard", { cache: "no-store" });
        if (resp.ok) {
          json = await resp.json();
        }
      }
      if (!json) {
        const staticResp = await fetch(`${BASE_PATH}/data/dashboard.json?t=${Date.now()}`, {
          cache: "no-store",
        });
        if (!staticResp.ok) throw new Error(`Status ${staticResp.status}`);
        const parsed: DashboardPayload = await staticResp.json();
        json = parsed;
      }
      setData(json);
      if (json.backtest?.strategies?.length && !selectedStrategyId) {
        setSelectedStrategyId(json.backtest.strategies[0].id);
      }
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "無法載入台股智庫資料");
    } finally {
      setLoading(false);
    }
  }, [selectedStrategyId]);

  useEffect(() => {
    loadDashboard();
  }, [loadDashboard]);

  const handleInstantRefresh = async () => {
    if (isRefreshing) return;
    setIsRefreshing(true);
    if (IS_STATIC_SITE) {
      setRefreshToast("正在向 GitHub Pages CDN 拉取最新排程資料快照...");
      try {
        await loadDashboard();
        setRefreshToast(
          "已同步最新雲端資料！（雲端版由 GitHub Actions 定時自動爬蟲更新，亦可於齒輪選單前往 GitHub 手動觸發即時爬蟲）"
        );
        setTimeout(() => setRefreshToast(null), 5500);
      } finally {
        setIsRefreshing(false);
      }
      return;
    }

    setRefreshToast("正在同步股癌、分析師影音、證交所法人與即時股價...");
    try {
      const resp = await fetch("/api/refresh", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          force_prices: forcePriceSync,
          recompute_backtest: forcePriceSync,
          gemini_api_key: geminiKey.trim() || null,
        }),
      });
      if (!resp.ok) throw new Error("即時更新失敗");
      const summary = await resp.json();
      await loadDashboard();
      setRefreshToast(
        `更新完成！已同步 ${summary.gooaye_episodes} 集股癌、${summary.analyst_items} 則分析師觀點（耗時 ${summary.duration_sec}s）`
      );
      setTimeout(() => setRefreshToast(null), 5000);
    } catch (err: unknown) {
      setRefreshToast(err instanceof Error ? err.message : "更新發生錯誤");
      setTimeout(() => setRefreshToast(null), 4000);
    } finally {
      setIsRefreshing(false);
    }
  };

  const runCustomBacktest = useCallback(
    async (targetCode?: string, targetStrat?: string) => {
      const rawCode = (targetCode ?? customCode).trim().toUpperCase().replace(".TW", "").replace(".TWO", "");
      const stratToRun = targetStrat ?? customStrategyId;
      if (!rawCode) return;
      setCustomLoading(true);
      setCustomError(null);
      try {
        if (!IS_STATIC_SITE) {
          const resp = await fetch("/api/backtest/custom", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              code: rawCode,
              strategy_id: stratToRun,
              years: 10,
            }),
          });
          const payload = await resp.json();
          if (!resp.ok) {
            throw new Error(payload.detail || "查無此台股代號歷史數據");
          }
          setCustomResult(payload);
        } else {
          const resp = await fetch(`${BASE_PATH}/data/stocks/${rawCode}.json`);
          if (!resp.ok) {
            throw new Error(
              `GitHub Pages 靜態分享版已內建 41+ 檔台灣50、中型100與法人熱門股（如 2330、2317、2454、3661、3017、2345、2603、1519 等）十年完整回測；若需查詢冷門代號 ${rawCode}，請於本機啟動 Python 後端即時拉取。`
            );
          }
          const bundle: Record<string, CustomBacktestResponse> = await resp.json();
          const picked = bundle[stratToRun] || Object.values(bundle)[0];
          if (!picked) throw new Error("無此策略回測結果");
          setCustomResult(picked);
        }
      } catch (err: unknown) {
        setCustomError(err instanceof Error ? err.message : "回測執行失敗");
      } finally {
        setCustomLoading(false);
      }
    },
    [customCode, customStrategyId]
  );

  // Jump from any stock badge directly to 10-year custom stock backtest!
  const jumpToStockBacktest = (code: string) => {
    setCustomCode(code);
    setActiveTab("custom");
    runCustomBacktest(code, customStrategyId);
    window.scrollTo({ top: 0, behavior: "smooth" });
  };

  // Auto-load default custom stock (2330) when opening custom tab first time
  useEffect(() => {
    if (activeTab === "custom" && !customResult && !customLoading) {
      runCustomBacktest("2330", "gooaye_momentum");
    }
  }, [activeTab, customResult, customLoading, runCustomBacktest]);

  const filteredConsensus = useMemo(() => {
    if (!data) return [];
    if (selectedTheme === "ALL") return data.consensus_picks;
    return data.consensus_picks.filter(
      (p) =>
        p.themes.some((t) => t.toLowerCase().includes(selectedTheme.toLowerCase())) ||
        p.sector.includes(selectedTheme) ||
        (selectedTheme === "股癌點名" && p.gooaye_mentioned)
    );
  }, [data, selectedTheme]);

  const filteredAnalystFeeds = useMemo(() => {
    if (!data) return [];
    let list: AnalystFeedItem[] = data.analysts.all_feeds;
    if (analystCategory === "tv") list = data.analysts.tv_analysts;
    else if (analystCategory === "kol") list = data.analysts.kol_and_interviews;
    else if (analystCategory === "inst") list = data.analysts.institutional_news;

    const q = analystQuery.trim().toLowerCase();
    if (!q) return list;
    return list.filter(
      (item) =>
        item.title.toLowerCase().includes(q) ||
        item.source_name.toLowerCase().includes(q) ||
        item.summary_text.toLowerCase().includes(q) ||
        item.themes.some((t) => t.toLowerCase().includes(q)) ||
        item.mentioned_stocks.some(
          (st) => st.code.includes(q) || st.name.toLowerCase().includes(q)
        )
    );
  }, [data, analystCategory, analystQuery]);

  const activeStrategy: StrategyReport | undefined = useMemo(() => {
    if (!data?.backtest?.strategies?.length) return undefined;
    return (
      data.backtest.strategies.find((s) => s.id === selectedStrategyId) ||
      data.backtest.strategies[0]
    );
  }, [data, selectedStrategyId]);

  if (loading) {
    return (
      <div className="min-h-screen flex flex-col items-center justify-center px-6 text-center bg-[#080c14]">
        <div className="w-12 h-12 rounded-2xl bg-amber-500/15 border border-amber-500/40 flex items-center justify-center mb-4 animate-pulse">
          <TrendingUp className="w-6 h-6 text-amber-400" />
        </div>
        <h1 className="text-lg font-bold text-slate-100 mb-1">
          台股智庫 AlphaTW 載入中
        </h1>
        <p className="text-xs text-slate-400 max-w-xs">
          正在讀取股癌、頂尖分析師飆股共識與近十年（2016–2026）量化策略回測數據...
        </p>
      </div>
    );
  }

  if (error || !data) {
    return (
      <div className="min-h-screen flex flex-col items-center justify-center px-6 text-center bg-[#080c14]">
        <AlertCircle className="w-10 h-10 text-rose-400 mb-3" />
        <h2 className="text-base font-bold text-slate-100 mb-1">連線異常</h2>
        <p className="text-xs text-slate-400 mb-4">{error}</p>
        <button
          onClick={loadDashboard}
          className="px-4 py-2 rounded-xl bg-amber-500 text-slate-950 font-semibold text-sm"
        >
          重新連線
        </button>
      </div>
    );
  }

  const mkt = data.market_info;

  return (
    <div className="min-h-screen pb-safe bg-[#080c14] text-slate-100">
      {/* Sticky Top Header (Mobile & Desktop) */}
      <header className="sticky top-0 z-40 backdrop-blur-xl bg-[#080c14]/90 border-b border-slate-800/80">
        <div className="max-w-6xl mx-auto px-3.5 sm:px-6 py-2.5 flex items-center justify-between gap-2">
          <div className="flex items-center gap-2.5 min-w-0">
            <div className="w-9 h-9 rounded-xl bg-gradient-to-br from-amber-400 to-rose-500 flex items-center justify-center shadow-lg shadow-amber-500/20 shrink-0">
              <Zap className="w-5 h-5 text-slate-950 stroke-[2.5]" />
            </div>
            <div className="min-w-0">
              <div className="flex items-center gap-1.5">
                <span className="font-extrabold text-sm sm:text-base tracking-tight text-white truncate">
                  台股智庫 AlphaTW
                </span>
                <span className="hidden sm:inline-flex items-center px-1.5 py-0.5 text-[10px] font-semibold rounded bg-amber-500/15 text-amber-300 border border-amber-500/30">
                  LIVE 十年回測
                </span>
              </div>
              <div className="flex items-center gap-2 text-[11px] text-slate-400 truncate">
                {mkt.taiex_close ? (
                  <span>
                    加權{" "}
                    <strong className="text-slate-200 font-mono">
                      {mkt.taiex_close.toLocaleString()}
                    </strong>{" "}
                    <span className={`font-mono font-semibold ${twColor(mkt.taiex_change)}`}>
                      {mkt.taiex_change && mkt.taiex_change > 0 ? "▲" : "▼"}
                      {Math.abs(mkt.taiex_change || 0)} ({mkt.taiex_change_pct}%)
                    </span>
                  </span>
                ) : (
                  <span>台股即時觀點與量化回測</span>
                )}
              </div>
            </div>
          </div>

          {/* Instant Update & Settings Actions */}
          <div className="flex items-center gap-1.5 shrink-0">
            <button
              onClick={() => setShowSettings((v) => !v)}
              title="更新設定與 AI 金鑰"
              className="p-2 rounded-xl bg-slate-900 border border-slate-800 text-slate-300 hover:text-white active:scale-95 transition"
            >
              <Settings2 className="w-4 h-4" />
            </button>
            <button
              onClick={handleInstantRefresh}
              disabled={isRefreshing}
              className="flex items-center gap-1.5 px-3 py-2 rounded-xl bg-gradient-to-r from-amber-400 to-amber-500 text-slate-950 font-bold text-xs shadow-md shadow-amber-500/20 active:scale-95 disabled:opacity-60 transition"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${isRefreshing ? "animate-spin" : ""}`} />
              <span>{isRefreshing ? "更新中" : "即時更新"}</span>
            </button>
          </div>
        </div>

        {/* Optional Settings Drawer for Gemini AI Key & Full Price Re-sync */}
        {showSettings && (
          <div className="max-w-6xl mx-auto px-3.5 sm:px-6 py-3 bg-slate-900/95 border-t border-slate-800 text-xs space-y-2.5">
            {IS_STATIC_SITE ? (
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                <div>
                  <p className="font-semibold text-slate-200">
                    GitHub Pages 雲端公開分享版（自動排程更新）
                  </p>
                  <p className="text-slate-400 text-[11px]">
                    由 GitHub Actions 每交易日定時自動抓取股癌、頂尖分析師與台股報價重新部署；擁有儲存庫權限者亦可一鍵手動觸發雲端更新。
                  </p>
                </div>
                <a
                  href={`https://github.com/${GITHUB_REPO}/actions`}
                  target="_blank"
                  rel="noreferrer"
                  className="shrink-0 inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-amber-300 font-semibold transition"
                >
                  <span>前往 GitHub Actions 手動觸發更新</span>
                  <ExternalLink className="w-3.5 h-3.5" />
                </a>
              </div>
            ) : (
              <>
                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                  <div>
                    <p className="font-semibold text-slate-200">
                      選填 Gemini API Key（升級《股癌》跨單集 AI 深度總結）
                    </p>
                    <p className="text-slate-400 text-[11px]">
                      預設免金鑰即可自動抓取 Podcast、PodSight、Substack 講義、YouTube 分析師與證交所籌碼。
                    </p>
                  </div>
                  <input
                    type="password"
                    value={geminiKey}
                    onChange={(e) => setGeminiKey(e.target.value)}
                    placeholder="AIzaSy... (選填，僅用於本次更新)"
                    className="w-full sm:w-72 px-3 py-1.5 rounded-lg bg-slate-950 border border-slate-700 text-slate-200 focus:outline-none focus:border-amber-400"
                  />
                </div>
                <div className="flex items-center justify-between pt-1 border-t border-slate-800/80">
                  <label className="flex items-center gap-2 text-slate-300 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={forcePriceSync}
                      onChange={(e) => setForcePriceSync(e.target.checked)}
                      className="rounded accent-amber-400"
                    />
                    <span>強制重新下載 41 檔成分股十年日 K 並重算策略回測（約需 15 秒）</span>
                  </label>
                  <span className="text-[11px] text-slate-500 font-mono">
                    最後同步：{data.updated_at}
                  </span>
                </div>
              </>
            )}
          </div>
        )}

        {/* Toast Notification Banner */}
        {refreshToast && (
          <div className="bg-amber-500/15 border-t border-amber-500/30 px-4 py-1.5 text-center text-xs text-amber-200 font-medium">
            {refreshToast}
          </div>
        )}

        {/* Desktop Navigation Pills (Hidden on small mobile since mobile has thumb-friendly bottom bar) */}
        <div className="hidden md:block border-t border-slate-800/60">
          <div className="max-w-6xl mx-auto px-6 flex items-center gap-2 py-2">
            {[
              { id: "overview", label: "飆股共識雷達", icon: Flame },
              { id: "gooaye", label: "股癌 Gooaye 專區", icon: Headphones },
              { id: "analysts", label: "頂尖分析師與外資", icon: Users },
              { id: "strategies", label: "五大策略十年回測", icon: LineChart },
              { id: "custom", label: "個股十年回測實驗室", icon: BarChart3 },
            ].map((tab) => {
              const Icon = tab.icon;
              const active = activeTab === tab.id;
              return (
                <button
                  key={tab.id}
                  onClick={() => setActiveTab(tab.id as TabId)}
                  className={`flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg text-xs font-semibold transition ${
                    active
                      ? "bg-amber-400 text-slate-950 shadow"
                      : "text-slate-300 hover:bg-slate-800/70"
                  }`}
                >
                  <Icon className="w-3.5 h-3.5" />
                  {tab.label}
                </button>
              );
            })}
            <span className="ml-auto text-[11px] text-slate-500 font-mono">
              更新於 {data.updated_at}（每 30 分鐘自動同步）
            </span>
          </div>
        </div>
      </header>

      {/* Horizontal Touch-Scrollable Bellwether Quotes Strip */}
      <div className="border-b border-slate-800/70 bg-[#0b101b]">
        <div className="max-w-6xl mx-auto px-3.5 sm:px-6 py-2 flex items-center gap-2.5 overflow-x-auto no-scrollbar">
          {data.bellwethers.map((q) => (
            <button
              key={q.code}
              onClick={() => jumpToStockBacktest(q.code)}
              className="shrink-0 flex items-center gap-2 px-2.5 py-1.5 rounded-lg bg-slate-900/90 border border-slate-800/90 hover:border-slate-700 active:scale-95 transition text-left"
            >
              <div>
                <div className="text-[11px] font-bold text-slate-200 leading-tight">
                  {q.name}{" "}
                  <span className="text-slate-500 font-mono font-normal">{q.code}</span>
                </div>
                <div className="flex items-center gap-1.5 mt-0.5 font-mono text-xs">
                  <span className="font-semibold text-white">{q.latest_price}</span>
                  <span className={`text-[11px] font-semibold ${twColor(q.daily_change_pct)}`}>
                    {q.daily_change_pct > 0 ? "+" : ""}
                    {q.daily_change_pct}%
                  </span>
                </div>
              </div>
            </button>
          ))}
        </div>
      </div>

      {/* Main Content Container */}
      <main className="max-w-6xl mx-auto px-3.5 sm:px-6 py-4 sm:py-6 space-y-5">
        {/* ===============================================================
            TAB 1: OVERVIEW & SURGING STOCKS CONSENSUS RADAR (飆股共識雷達)
           =============================================================== */}
        {activeTab === "overview" && (
          <div className="space-y-5">
            {/* Hero Summary Cards */}
            <div className="grid grid-cols-2 lg:grid-cols-4 gap-2.5 sm:gap-3.5">
              <div
                onClick={() => setActiveTab("gooaye")}
                className="cursor-pointer p-3.5 rounded-2xl bg-gradient-to-br from-amber-500/15 via-slate-900 to-slate-900 border border-amber-500/30 hover:border-amber-400/60 transition"
              >
                <div className="flex items-center justify-between text-amber-300 text-xs font-semibold mb-1">
                  <span className="flex items-center gap-1">
                    <Headphones className="w-3.5 h-3.5" /> 股癌最新追蹤
                  </span>
                  <ChevronRight className="w-3.5 h-3.5" />
                </div>
                <div className="text-sm sm:text-base font-bold text-white truncate">
                  {data.gooaye.episodes[0]?.title || "EP 最新單集"}
                </div>
                <div className="text-[11px] text-slate-400 mt-1 truncate">
                  焦點：{data.gooaye.episodes[0]?.themes.slice(0, 3).join("・")}
                </div>
              </div>

              <div
                onClick={() => setActiveTab("analysts")}
                className="cursor-pointer p-3.5 rounded-2xl bg-slate-900/90 border border-slate-800 hover:border-slate-700 transition"
              >
                <div className="flex items-center justify-between text-sky-300 text-xs font-semibold mb-1">
                  <span className="flex items-center gap-1">
                    <Users className="w-3.5 h-3.5" /> 頂尖分析師觀點
                  </span>
                  <ChevronRight className="w-3.5 h-3.5" />
                </div>
                <div className="text-lg sm:text-xl font-extrabold text-white font-mono">
                  {data.analysts.total_items} <span className="text-xs font-normal text-slate-400">則即時解析</span>
                </div>
                <div className="text-[11px] text-slate-400 mt-0.5 truncate">
                  涵蓋郭哲榮・鐘崑禎・老王・游庭皓・外資
                </div>
              </div>

              <div
                onClick={() => setActiveTab("strategies")}
                className="cursor-pointer p-3.5 rounded-2xl bg-slate-900/90 border border-slate-800 hover:border-slate-700 transition"
              >
                <div className="flex items-center justify-between text-rose-300 text-xs font-semibold mb-1">
                  <span className="flex items-center gap-1">
                    <LineChart className="w-3.5 h-3.5" /> 十年最強策略年化
                  </span>
                  <ChevronRight className="w-3.5 h-3.5" />
                </div>
                <div className="text-lg sm:text-xl font-extrabold text-rose-400 font-mono">
                  +{data.backtest.strategies[0]?.metrics.cagr_pct}%
                </div>
                <div className="text-[11px] text-slate-400 mt-0.5 truncate">
                  勝過 0050 基準 (+{data.backtest.benchmark.metrics.cagr_pct}% 年化)
                </div>
              </div>

              <div
                onClick={() => setActiveTab("custom")}
                className="cursor-pointer p-3.5 rounded-2xl bg-slate-900/90 border border-slate-800 hover:border-slate-700 transition"
              >
                <div className="flex items-center justify-between text-emerald-300 text-xs font-semibold mb-1">
                  <span className="flex items-center gap-1">
                    <ShieldCheck className="w-3.5 h-3.5" /> 證交所法人日報
                  </span>
                  <ChevronRight className="w-3.5 h-3.5" />
                </div>
                <div className="text-sm sm:text-base font-bold text-white font-mono">
                  {data.institutional.trading_date || mkt.trading_date}
                </div>
                <div className="text-[11px] text-slate-400 mt-1 truncate">
                  投信首選：{data.institutional.top_investment_trust[0]?.name || "載入中"}
                </div>
              </div>
            </div>

            {/* Hot Market Themes Filter Bar */}
            <div className="bg-slate-900/70 border border-slate-800/90 rounded-2xl p-3.5">
              <div className="flex items-center justify-between mb-2">
                <span className="text-xs font-bold text-slate-200 flex items-center gap-1.5">
                  <Sparkles className="w-3.5 h-3.5 text-amber-400" />
                  分析師與股癌高頻點名題材（點擊篩選飆股）
                </span>
                <span className="text-[11px] text-slate-500 md:hidden">左右滑動 →</span>
              </div>
              <div className="flex items-center gap-2 overflow-x-auto no-scrollbar pb-0.5">
                {[
                  { label: "全部共識榜", val: "ALL" },
                  { label: "🦝 股癌點名", val: "股癌點名" },
                  ...data.hot_themes.map((t) => ({
                    label: `${t.theme} (${t.mentions})`,
                    val: t.theme,
                  })),
                ].map((chip) => (
                  <button
                    key={chip.val}
                    onClick={() => setSelectedTheme(chip.val)}
                    className={`shrink-0 px-3 py-1.5 rounded-xl text-xs font-semibold border transition ${
                      selectedTheme === chip.val
                        ? "bg-amber-400 text-slate-950 border-amber-400"
                        : "bg-slate-950/80 text-slate-300 border-slate-800 hover:border-slate-700"
                    }`}
                  >
                    {chip.label}
                  </button>
                ))}
              </div>
            </div>

            {/* Consensus Surging Stocks Radar Grid */}
            <section>
              <div className="flex items-center justify-between mb-3">
                <div>
                  <h2 className="text-base sm:text-lg font-extrabold text-white flex items-center gap-2">
                    <Flame className="w-5 h-5 text-rose-400" />
                    未來潛力飆股共識雷達 Top {filteredConsensus.length}
                  </h2>
                  <p className="text-xs text-slate-400 mt-0.5">
                    綜合「分析師與股癌聲量 38% + 證交所投信外資籌碼 32% + 右側均線動能 30%」量化評分
                  </p>
                </div>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                {filteredConsensus.map((pick: ConsensusPick, idx: number) => (
                  <div
                    key={pick.code}
                    className="rounded-2xl bg-slate-900/90 border border-slate-800/90 p-4 flex flex-col justify-between gap-3 hover:border-slate-700 transition"
                  >
                    <div>
                      {/* Top row: Rank, Name, Price, Score */}
                      <div className="flex items-start justify-between gap-2">
                        <div className="flex items-center gap-2.5">
                          <span
                            className={`w-7 h-7 rounded-lg flex items-center justify-center font-mono text-xs font-extrabold ${
                              idx < 3
                                ? "bg-gradient-to-br from-amber-400 to-rose-500 text-slate-950"
                                : "bg-slate-800 text-slate-300"
                            }`}
                          >
                            {idx + 1}
                          </span>
                          <div>
                            <div className="flex items-center gap-1.5 flex-wrap">
                              <span className="font-extrabold text-base text-white">
                                {pick.name}
                              </span>
                              <span className="text-xs font-mono text-slate-400">
                                {pick.code}
                              </span>
                              {pick.gooaye_mentioned && (
                                <span className="px-1.5 py-0.5 text-[10px] font-bold rounded bg-amber-500/20 text-amber-300 border border-amber-500/40">
                                  股癌提及
                                </span>
                              )}
                            </div>
                            <div className="text-[11px] text-slate-400 mt-0.5">
                              {pick.sector} · {pick.themes.slice(0, 3).join(" / ")}
                            </div>
                          </div>
                        </div>

                        <div className="text-right shrink-0">
                          {pick.latest_price ? (
                            <>
                              <div className="font-mono font-bold text-base text-white">
                                ${pick.latest_price}
                              </div>
                              <span
                                className={`inline-block px-1.5 py-0.5 rounded text-[11px] font-mono font-semibold border ${twBgBadge(
                                  pick.daily_change_pct
                                )}`}
                              >
                                {pick.daily_change_pct && pick.daily_change_pct > 0 ? "+" : ""}
                                {pick.daily_change_pct ?? 0}%
                              </span>
                            </>
                          ) : (
                            <span className="text-xs text-slate-500 font-mono">TWSE 籌碼股</span>
                          )}
                        </div>
                      </div>

                      {/* Score Breakdown Progress Bar */}
                      <div className="mt-3 bg-slate-950/80 rounded-xl p-2.5 border border-slate-800/80">
                        <div className="flex items-center justify-between text-xs mb-1.5">
                          <span className="font-bold text-amber-300">
                            共識總分 {pick.consensus_score} / 100
                          </span>
                          <span className="text-[11px] text-slate-400">
                            聲量 {pick.voice_score} · 籌碼 {pick.chip_score} · 技術 {pick.tech_score}
                          </span>
                        </div>
                        <div className="w-full h-2 rounded-full bg-slate-800 overflow-hidden flex">
                          <div
                            style={{ width: `${pick.voice_score}%` }}
                            className="bg-amber-400 h-full"
                          />
                          <div
                            style={{ width: `${pick.chip_score}%` }}
                            className="bg-rose-400 h-full"
                          />
                          <div
                            style={{ width: `${pick.tech_score}%` }}
                            className="bg-sky-400 h-full"
                          />
                        </div>
                      </div>

                      {/* Catalysts list */}
                      <ul className="mt-2.5 space-y-1">
                        {pick.catalysts.map((cat, ci) => (
                          <li
                            key={ci}
                            className="text-xs text-slate-300 flex items-start gap-1.5 leading-relaxed"
                          >
                            <CheckCircle2 className="w-3.5 h-3.5 text-amber-400 shrink-0 mt-0.5" />
                            <span>{cat}</span>
                          </li>
                        ))}
                      </ul>
                    </div>

                    {/* Footer Chips & 1-Tap Backtest */}
                    <div className="pt-2.5 border-t border-slate-800/80 flex items-center justify-between gap-2 text-[11px]">
                      <div className="flex items-center gap-2 font-mono">
                        <span className={twColor(pick.trust_net_lots)}>
                          投信 {pick.trust_net_lots >= 0 ? "+" : ""}
                          {pick.trust_net_lots.toLocaleString()}張
                        </span>
                        <span className="text-slate-600">|</span>
                        <span className={twColor(pick.foreign_net_lots)}>
                          外資 {pick.foreign_net_lots >= 0 ? "+" : ""}
                          {pick.foreign_net_lots.toLocaleString()}張
                        </span>
                      </div>
                      <button
                        onClick={() => jumpToStockBacktest(pick.code)}
                        className="flex items-center gap-1 px-2.5 py-1 rounded-lg bg-amber-500/15 hover:bg-amber-500/25 text-amber-300 border border-amber-500/30 font-semibold transition"
                      >
                        <span>跑十年回測</span>
                        <ArrowUpRight className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            </section>

            {/* Official TWSE Institutional Top Buy Leaderboard */}
            <section className="rounded-2xl bg-slate-900/90 border border-slate-800 p-4">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 mb-3">
                <div>
                  <h3 className="text-sm sm:text-base font-bold text-white">
                    證交所三大法人真實買超排行榜（{data.institutional.trading_date}）
                  </h3>
                  <p className="text-xs text-slate-400">
                    資料來源：TWSE 臺灣證券交易所 T86 盤後籌碼日報（點擊個股可直接跑十年回測）
                  </p>
                </div>
                <div className="flex rounded-xl bg-slate-950 p-1 border border-slate-800 self-start">
                  <button
                    onClick={() => setInstSubTab("trust")}
                    className={`px-3 py-1 rounded-lg text-xs font-semibold transition ${
                      instSubTab === "trust"
                        ? "bg-rose-500 text-white"
                        : "text-slate-400 hover:text-white"
                    }`}
                  >
                    投信認養排行
                  </button>
                  <button
                    onClick={() => setInstSubTab("foreign")}
                    className={`px-3 py-1 rounded-lg text-xs font-semibold transition ${
                      instSubTab === "foreign"
                        ? "bg-sky-500 text-slate-950"
                        : "text-slate-400 hover:text-white"
                    }`}
                  >
                    外資買超排行
                  </button>
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2">
                {(instSubTab === "trust"
                  ? data.institutional.top_investment_trust
                  : data.institutional.top_foreign_buy
                )
                  .slice(0, 9)
                  .map((row, idx) => (
                    <button
                      key={row.code}
                      onClick={() => jumpToStockBacktest(row.code)}
                      className="flex items-center justify-between p-2.5 rounded-xl bg-slate-950/75 border border-slate-800/80 hover:border-slate-700 text-left transition"
                    >
                      <div className="flex items-center gap-2">
                        <span className="w-5 h-5 rounded bg-slate-800 text-slate-400 font-mono text-[11px] flex items-center justify-center">
                          {idx + 1}
                        </span>
                        <div>
                          <div className="text-xs font-bold text-white">
                            {row.name}{" "}
                            <span className="text-slate-500 font-mono font-normal">
                              {row.code}
                            </span>
                          </div>
                          <div className="text-[10px] text-slate-400 font-mono">
                            三大法人合計 {row.total_net_lots >= 0 ? "+" : ""}
                            {row.total_net_lots.toLocaleString()} 張
                          </div>
                        </div>
                      </div>
                      <div className="text-right font-mono text-xs font-bold text-rose-400">
                        +{
                          (instSubTab === "trust"
                            ? row.trust_net_lots
                            : row.foreign_net_lots
                          ).toLocaleString()
                        }{" "}
                        張
                      </div>
                    </button>
                  ))}
              </div>
            </section>
          </div>
        )}

        {/* ===============================================================
            TAB 2: GOOAYE (股癌謝孟恭專區 — 單集重點・音訊直聽・供應鏈追蹤)
           =============================================================== */}
        {activeTab === "gooaye" && (
          <div className="space-y-5">
            {/* Gooaye Banner */}
            <div className="rounded-2xl bg-gradient-to-br from-amber-500/20 via-slate-900 to-slate-950 border border-amber-500/35 p-4 sm:p-5">
              <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
                <div className="flex items-center gap-2.5">
                  <div className="w-10 h-10 rounded-2xl bg-amber-400 text-slate-950 font-black text-sm flex items-center justify-center shadow">
                    股癌
                  </div>
                  <div>
                    <h1 className="text-base sm:text-lg font-extrabold text-white">
                      {data.gooaye.channel_title}
                    </h1>
                    <p className="text-xs text-amber-200/80">{data.gooaye.core_style}</p>
                  </div>
                </div>
                <span className="px-2.5 py-1 rounded-full text-[11px] font-semibold bg-amber-400/15 text-amber-300 border border-amber-400/30">
                  SoundOn RSS + 講義筆記即時雙軌解析
                </span>
              </div>

              {data.gooaye.ai_executive_summary && (
                <div className="mt-3 p-3 rounded-xl bg-slate-950/80 border border-amber-400/30 text-xs text-slate-200 leading-relaxed">
                  <div className="font-bold text-amber-300 mb-1 flex items-center gap-1">
                    <Sparkles className="w-3.5 h-3.5" /> Gemini AI 跨集深度總結
                  </div>
                  {data.gooaye.ai_executive_summary}
                </div>
              )}

              {/* Tracked Supply Chain Stocks across latest 8 Gooaye episodes */}
              {data.gooaye.tracked_supply_chain_stocks.length > 0 && (
                <div className="mt-3.5 pt-3 border-t border-slate-800/80">
                  <div className="text-xs font-semibold text-slate-300 mb-2">
                    近期單集高頻連動台股供應鏈（點擊直接跑十年策略回測）：
                  </div>
                  <div className="flex flex-wrap gap-2">
                    {data.gooaye.tracked_supply_chain_stocks.map((st) => (
                      <button
                        key={st.code}
                        onClick={() => jumpToStockBacktest(st.code)}
                        className="px-2.5 py-1 rounded-xl bg-slate-950/90 hover:bg-slate-900 border border-slate-700/80 text-xs flex items-center gap-1.5 transition"
                      >
                        <span className="font-bold text-white">{st.name}</span>
                        <span className="font-mono text-slate-400">{st.code}</span>
                        <span className="text-[10px] px-1.5 py-0.2 rounded bg-amber-500/20 text-amber-300">
                          {st.episode_count}集提及
                        </span>
                      </button>
                    ))}
                  </div>
                </div>
              )}
            </div>

            {/* Episode Cards */}
            <div className="space-y-3.5">
              {data.gooaye.episodes.map((ep, idx) => (
                <article
                  key={ep.title + idx}
                  className="rounded-2xl bg-slate-900/90 border border-slate-800 p-4 sm:p-5 space-y-3"
                >
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div>
                      <div className="flex items-center gap-2 flex-wrap">
                        {idx === 0 && (
                          <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-rose-500 text-white">
                            最新單集
                          </span>
                        )}
                        <h2 className="text-base sm:text-lg font-extrabold text-white">
                          {ep.title}
                        </h2>
                        <span
                          className={`px-2 py-0.5 rounded-full text-[11px] font-semibold border ${sentimentBadge(
                            ep.sentiment
                          )}`}
                        >
                          {ep.sentiment}
                        </span>
                      </div>
                      <div className="text-xs text-slate-400 mt-1 font-mono">
                        發布時間：{ep.published_at} {ep.duration ? `· 片長 ${Math.round(Number(ep.duration) / 60 || 45)} 分鐘` : ""}
                      </div>
                    </div>

                    <div className="flex items-center gap-2">
                      {ep.ptt_note_url && (
                        <a
                          href={ep.ptt_note_url}
                          target="_blank"
                          rel="noreferrer"
                          className="px-2.5 py-1 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs text-amber-300 flex items-center gap-1 transition"
                        >
                          <span>完整講義</span>
                          <ExternalLink className="w-3 h-3" />
                        </a>
                      )}
                      {ep.link && (
                        <a
                          href={ep.link}
                          target="_blank"
                          rel="noreferrer"
                          className="px-2.5 py-1 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs text-slate-300 flex items-center gap-1 transition"
                        >
                          <span>SoundOn</span>
                          <ExternalLink className="w-3 h-3" />
                        </a>
                      )}
                    </div>
                  </div>

                  {/* Mobile Direct Podcast Player */}
                  {ep.audio_url && (
                    <div className="bg-slate-950/90 rounded-xl p-2.5 border border-slate-800/80">
                      <div className="text-[11px] text-slate-400 mb-1 flex items-center gap-1">
                        <Radio className="w-3.5 h-3.5 text-amber-400" />
                        手機線上收聽原音單集：
                      </div>
                      <audio controls preload="none" className="w-full h-9">
                        <source src={ep.audio_url} type="audio/mpeg" />
                      </audio>
                    </div>
                  )}

                  {/* Key Takeaways */}
                  <div className="space-y-1.5">
                    <div className="text-xs font-bold text-amber-300">
                      單集核心觀點與產業筆記：
                    </div>
                    <ul className="space-y-1.5">
                      {ep.highlights.map((hl, hi) => (
                        <li
                          key={hi}
                          className="text-xs sm:text-sm text-slate-200 leading-relaxed flex items-start gap-2"
                        >
                          <span className="w-4 h-4 rounded-full bg-amber-500/20 text-amber-300 font-mono text-[10px] flex items-center justify-center shrink-0 mt-0.5">
                            {hi + 1}
                          </span>
                          <span>{hl}</span>
                        </li>
                      ))}
                    </ul>
                  </div>

                  {/* Themes & Related Stocks */}
                  <div className="pt-2.5 border-t border-slate-800/80 flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap gap-1.5">
                      {ep.themes.map((th) => (
                        <span
                          key={th}
                          className="px-2 py-0.5 rounded-md bg-slate-800/90 text-slate-300 text-[11px]"
                        >
                          #{th}
                        </span>
                      ))}
                    </div>
                    <div className="flex flex-wrap gap-1.5">
                      {ep.mentioned_stocks.map((st) => (
                        <button
                          key={st.code}
                          onClick={() => jumpToStockBacktest(st.code)}
                          className="px-2 py-0.5 rounded-md bg-amber-500/15 text-amber-300 border border-amber-500/30 text-[11px] font-semibold hover:bg-amber-500/25 transition"
                        >
                          {st.name}({st.code})
                        </button>
                      ))}
                    </div>
                  </div>
                </article>
              ))}
            </div>
          </div>
        )}

        {/* ===============================================================
            TAB 3: TOP ANALYSTS, KOLS & FOREIGN REPORTS (頂尖分析師觀點)
           =============================================================== */}
        {activeTab === "analysts" && (
          <div className="space-y-4">
            <div className="rounded-2xl bg-slate-900/90 border border-slate-800 p-4 space-y-3">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                <div>
                  <h1 className="text-base sm:text-lg font-extrabold text-white">
                    頂尖分析師・財經 KOL・外資目標價即時觀點庫
                  </h1>
                  <p className="text-xs text-slate-400">
                    整合郭哲榮、鐘崑禎、老王愛說笑、游庭皓、下班經濟學名師專訪、科技巨頭解碼、股市隱者、阮慕驊與外資報告
                  </p>
                </div>

                {/* Search Input */}
                <div className="relative w-full sm:w-64">
                  <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                  <input
                    type="text"
                    value={analystQuery}
                    onChange={(e) => setAnalystQuery(e.target.value)}
                    placeholder="搜尋股名、代號、散熱、記憶體..."
                    className="w-full pl-9 pr-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-xs text-white focus:outline-none focus:border-amber-400"
                  />
                </div>
              </div>

              {/* Category Filter Pills */}
              <div className="flex items-center gap-2 overflow-x-auto no-scrollbar">
                {[
                  { id: "all", label: `全部最新 (${data.analysts.all_feeds.length})` },
                  { id: "tv", label: `台股投顧名師 (${data.analysts.tv_analysts.length})` },
                  { id: "kol", label: `總經KOL與名師專訪 (${data.analysts.kol_and_interviews.length})` },
                  { id: "inst", label: `外資報告與焦點 (${data.analysts.institutional_news.length})` },
                ].map((c) => (
                  <button
                    key={c.id}
                    onClick={() => setAnalystCategory(c.id)}
                    className={`shrink-0 px-3 py-1.5 rounded-xl text-xs font-semibold transition ${
                      analystCategory === c.id
                        ? "bg-amber-400 text-slate-950"
                        : "bg-slate-950 text-slate-300 border border-slate-800"
                    }`}
                  >
                    {c.label}
                  </button>
                ))}
              </div>
            </div>

            {/* Feeds List */}
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3.5">
              {filteredAnalystFeeds.map((item, idx) => (
                <article
                  key={item.title + idx}
                  className="rounded-2xl bg-slate-900/90 border border-slate-800 p-4 flex flex-col justify-between gap-3 hover:border-slate-700 transition"
                >
                  <div className="space-y-2.5">
                    {/* Source Header */}
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex items-center gap-2 min-w-0">
                        <span className="px-2 py-1 rounded-lg bg-slate-800 text-amber-300 font-bold text-[11px] shrink-0">
                          {item.avatar_badge}
                        </span>
                        <div className="min-w-0">
                          <div className="text-xs font-bold text-slate-200 truncate">
                            {item.source_name}
                          </div>
                          <div className="text-[10px] text-slate-500 font-mono">
                            {item.published_at} · {item.platform}
                          </div>
                        </div>
                      </div>
                      <span
                        className={`shrink-0 px-2 py-0.5 rounded-full text-[10px] font-semibold border ${sentimentBadge(
                          item.sentiment
                        )}`}
                      >
                        {item.sentiment}
                      </span>
                    </div>

                    {/* Title & Optional YouTube Thumbnail */}
                    <a
                      href={item.link || "#"}
                      target="_blank"
                      rel="noreferrer"
                      className="block group"
                    >
                      <h3 className="text-sm sm:text-base font-bold text-white group-hover:text-amber-300 transition leading-snug">
                        {item.title}
                      </h3>
                    </a>

                    {item.thumbnail && (
                      <a
                        href={item.link}
                        target="_blank"
                        rel="noreferrer"
                        className="relative block rounded-xl overflow-hidden border border-slate-800 group"
                      >
                        {/* eslint-disable-next-line @next/next/no-img-element */}
                        <img
                          src={item.thumbnail}
                          alt={item.title}
                          loading="lazy"
                          className="w-full h-36 object-cover group-hover:scale-105 transition duration-300"
                        />
                        <div className="absolute inset-0 bg-gradient-to-t from-black/70 via-transparent to-transparent flex items-end p-2.5">
                          <span className="flex items-center gap-1 text-xs font-semibold text-white">
                            <PlayCircle className="w-4 h-4 text-rose-400" /> 點擊觀看盤後解析影音
                          </span>
                        </div>
                      </a>
                    )}

                    {/* Highlights */}
                    <ul className="space-y-1 text-xs text-slate-300 leading-relaxed">
                      {item.highlights.slice(0, 3).map((h, hi) => (
                        <li key={hi} className="flex items-start gap-1.5">
                          <span className="text-amber-400 mt-0.5">•</span>
                          <span>{h}</span>
                        </li>
                      ))}
                    </ul>
                  </div>

                  {/* Mentioned Stock Tags */}
                  <div className="pt-2.5 border-t border-slate-800/80 flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap gap-1.5">
                      {item.mentioned_stocks.length > 0 ? (
                        item.mentioned_stocks.map((st) => (
                          <button
                            key={st.code}
                            onClick={() => jumpToStockBacktest(st.code)}
                            className="px-2 py-0.5 rounded bg-rose-500/15 text-rose-300 border border-rose-500/30 text-[11px] font-semibold hover:bg-rose-500/25 transition"
                          >
                            {st.name} {st.code}
                          </button>
                        ))
                      ) : (
                        item.themes.slice(0, 3).map((th) => (
                          <span
                            key={th}
                            className="px-2 py-0.5 rounded bg-slate-800 text-slate-400 text-[11px]"
                          >
                            #{th}
                          </span>
                        ))
                      )}
                    </div>
                    {item.link && (
                      <a
                        href={item.link}
                        target="_blank"
                        rel="noreferrer"
                        className="text-[11px] text-slate-400 hover:text-amber-300 flex items-center gap-1 ml-auto"
                      >
                        原文來源 <ExternalLink className="w-3 h-3" />
                      </a>
                    )}
                  </div>
                </article>
              ))}
            </div>
          </div>
        )}

        {/* ===============================================================
            TAB 4: 10-YEAR STRATEGY REGRESSION BACKTEST (五大策略近十年回測)
           =============================================================== */}
        {activeTab === "strategies" && activeStrategy && (
          <div className="space-y-5">
            {/* Period & Methodology Header */}
            <div className="rounded-2xl bg-slate-900/90 border border-slate-800 p-4 sm:p-5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <span className="text-[11px] font-bold uppercase tracking-wider text-amber-400">
                    10-Year Quantitative Regression Backtest
                  </span>
                  <h1 className="text-base sm:text-xl font-extrabold text-white mt-0.5">
                    台股五大投資策略近十年迴歸回測報告（{data.backtest.period.start_date} ～{" "}
                    {data.backtest.period.end_date}）
                  </h1>
                </div>
                <span className="px-2.5 py-1 rounded-xl bg-slate-950 border border-slate-800 text-xs font-mono text-slate-300">
                  樣本：{data.backtest.period.universe_count} 檔台灣50+中型100代表股 ·{" "}
                  {data.backtest.period.trading_days} 交易日
                </span>
              </div>
              <p className="text-xs text-slate-400 mt-2 leading-relaxed">
                {data.backtest.period.transaction_cost_note}
              </p>
            </div>

            {/* Strategy Selector Cards (Swipeable on Mobile, 5-Col on Desktop) */}
            <div className="flex md:grid md:grid-cols-5 gap-2.5 overflow-x-auto no-scrollbar pb-1">
              {data.backtest.strategies.map((st) => {
                const isSelected = st.id === activeStrategy.id;
                return (
                  <button
                    key={st.id}
                    onClick={() => setSelectedStrategyId(st.id)}
                    className={`shrink-0 w-52 md:w-auto text-left p-3.5 rounded-2xl border transition ${
                      isSelected
                        ? "bg-gradient-to-br from-amber-500/20 via-slate-900 to-slate-900 border-amber-400 shadow-lg shadow-amber-500/10"
                        : "bg-slate-900/80 border-slate-800 hover:border-slate-700"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-1 mb-1">
                      <span className="px-1.5 py-0.5 rounded text-[10px] font-bold bg-amber-400/15 text-amber-300">
                        {st.badge}
                      </span>
                      <span className="text-[10px] text-slate-400">{st.rebalance_freq}</span>
                    </div>
                    <div className="font-bold text-sm text-white truncate">
                      {st.short_name}
                    </div>
                    <div className="mt-2 flex items-baseline justify-between">
                      <div>
                        <div className="text-[10px] text-slate-400">十年年化 CAGR</div>
                        <div className="text-base font-extrabold font-mono text-rose-400">
                          +{st.metrics.cagr_pct}%
                        </div>
                      </div>
                      <div className="text-right">
                        <div className="text-[10px] text-slate-400">Sharpe</div>
                        <div className="text-sm font-bold font-mono text-amber-300">
                          {st.metrics.sharpe_ratio}
                        </div>
                      </div>
                    </div>
                  </button>
                );
              })}
            </div>

            {/* Interactive 10Y Equity & Drawdown Chart */}
            <div className="rounded-2xl bg-slate-900/90 border border-slate-800 p-4 sm:p-5 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h2 className="text-base sm:text-lg font-extrabold text-white">
                    {activeStrategy.name}
                  </h2>
                  <p className="text-xs text-slate-400 mt-0.5">
                    手指滑動或游標移動可檢視任一歷史時點淨值與回撤幅度（基期 2016/12 = 100）
                  </p>
                </div>
                <div className="flex rounded-xl bg-slate-950 p-1 border border-slate-800">
                  <button
                    onClick={() => setChartMode("equity")}
                    className={`px-3 py-1 rounded-lg text-xs font-semibold transition ${
                      chartMode === "equity"
                        ? "bg-amber-400 text-slate-950"
                        : "text-slate-400 hover:text-white"
                    }`}
                  >
                    累積淨值曲線
                  </button>
                  <button
                    onClick={() => setChartMode("drawdown")}
                    className={`px-3 py-1 rounded-lg text-xs font-semibold transition ${
                      chartMode === "drawdown"
                        ? "bg-rose-500 text-white"
                        : "text-slate-400 hover:text-white"
                    }`}
                  >
                    最大回撤水下圖
                  </button>
                </div>
              </div>

              <EquityChart
                primaryCurve={activeStrategy.equity_curve}
                primaryLabel={activeStrategy.short_name}
                secondaryCurve={data.backtest.benchmark.equity_curve}
                secondaryLabel="0050 含息基準"
                mode={chartMode}
              />

              {/* Key Quantitative Regression KPIs */}
              <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-8 gap-2.5 pt-2">
                {[
                  {
                    label: "十年總報酬",
                    val: `+${activeStrategy.metrics.total_return_pct}%`,
                    sub: `0050: +${data.backtest.benchmark.metrics.total_return_pct}%`,
                    cls: "text-rose-400",
                  },
                  {
                    label: "年化報酬 CAGR",
                    val: `+${activeStrategy.metrics.cagr_pct}%`,
                    sub: `0050: +${data.backtest.benchmark.metrics.cagr_pct}%`,
                    cls: "text-rose-400",
                  },
                  {
                    label: "夏普比率 Sharpe",
                    val: `${activeStrategy.metrics.sharpe_ratio}`,
                    sub: `Sortino: ${activeStrategy.metrics.sortino_ratio}`,
                    cls: "text-amber-300",
                  },
                  {
                    label: "最大回撤 MaxDD",
                    val: `${activeStrategy.metrics.max_drawdown_pct}%`,
                    sub: `0050: ${data.backtest.benchmark.metrics.max_drawdown_pct}%`,
                    cls: "text-emerald-400",
                  },
                  {
                    label: "CAPM 超額 Alpha",
                    val: `+${activeStrategy.metrics.alpha_pct}%`,
                    sub: `年化超額報酬`,
                    cls: "text-rose-300",
                  },
                  {
                    label: "市場敏感度 Beta",
                    val: `${activeStrategy.metrics.beta}`,
                    sub: `R² = ${activeStrategy.metrics.r_squared}`,
                    cls: "text-sky-300",
                  },
                  {
                    label: "月度勝率",
                    val: `${activeStrategy.metrics.monthly_win_rate_pct}%`,
                    sub: `獲利因子 ${activeStrategy.metrics.profit_factor}`,
                    cls: "text-white",
                  },
                  {
                    label: "100萬期末資產",
                    val: `${(activeStrategy.metrics.final_1m_twd / 10000).toFixed(0)}萬`,
                    sub: `0050: ${(data.backtest.benchmark.metrics.final_1m_twd / 10000).toFixed(0)}萬`,
                    cls: "text-amber-400",
                  },
                ].map((kpi) => (
                  <div
                    key={kpi.label}
                    className="p-2.5 rounded-xl bg-slate-950/80 border border-slate-800/80"
                  >
                    <div className="text-[10px] text-slate-400">{kpi.label}</div>
                    <div className={`text-sm sm:text-base font-extrabold font-mono mt-0.5 ${kpi.cls}`}>
                      {kpi.val}
                    </div>
                    <div className="text-[10px] text-slate-500 font-mono mt-0.5">
                      {kpi.sub}
                    </div>
                  </div>
                ))}
              </div>
            </div>

            {/* Strategy Rules & Current Live Picks */}
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
              <div className="rounded-2xl bg-slate-900/90 border border-slate-800 p-4 space-y-3">
                <h3 className="text-sm sm:text-base font-bold text-white flex items-center gap-1.5">
                  <Activity className="w-4 h-4 text-amber-400" />
                  策略邏輯與進出場紀律
                </h3>
                <p className="text-xs text-slate-300 leading-relaxed">
                  {activeStrategy.philosophy}
                </p>
                <div className="space-y-2 text-xs">
                  <div className="p-2.5 rounded-xl bg-slate-950 border border-slate-800">
                    <span className="font-bold text-rose-400">進場條件：</span>
                    <span className="text-slate-300">{activeStrategy.entry_rule}</span>
                  </div>
                  <div className="p-2.5 rounded-xl bg-slate-950 border border-slate-800">
                    <span className="font-bold text-emerald-400">出場與風控：</span>
                    <span className="text-slate-300">{activeStrategy.exit_rule}</span>
                  </div>
                  <div className="p-2.5 rounded-xl bg-slate-950 border border-slate-800">
                    <span className="font-bold text-sky-400">適合投資人：</span>
                    <span className="text-slate-300">{activeStrategy.suitable_for}</span>
                  </div>
                </div>
              </div>

              <div className="rounded-2xl bg-slate-900/90 border border-slate-800 p-4 space-y-3">
                <div className="flex items-center justify-between">
                  <h3 className="text-sm sm:text-base font-bold text-white">
                    本期模型最新量化選股名單
                  </h3>
                  <span className="text-[11px] font-mono text-slate-400">
                    生效日：{activeStrategy.last_rebalance_date}
                  </span>
                </div>
                <div className="space-y-2">
                  {activeStrategy.current_holdings.map((h) => (
                    <div
                      key={h.code}
                      onClick={() => jumpToStockBacktest(h.code)}
                      className="cursor-pointer flex items-center justify-between p-2.5 rounded-xl bg-slate-950/90 border border-slate-800 hover:border-amber-400/50 transition"
                    >
                      <div>
                        <div className="text-xs sm:text-sm font-bold text-white">
                          {h.name}{" "}
                          <span className="font-mono text-slate-400 font-normal">
                            {h.code}
                          </span>
                          <span className="ml-2 px-1.5 py-0.5 rounded bg-amber-500/15 text-amber-300 font-mono text-[10px]">
                            權重 {h.weight_pct}%
                          </span>
                        </div>
                        <div className="text-[11px] text-slate-400 mt-0.5">
                          {h.sector} · {h.themes.join(" / ")}
                        </div>
                      </div>
                      <div className="text-right font-mono">
                        <div className="text-xs sm:text-sm font-bold text-white">
                          ${h.latest_price}
                        </div>
                        <div className={`text-[11px] ${twColor(h.return_20d_pct)}`}>
                          20D {h.return_20d_pct >= 0 ? "+" : ""}
                          {h.return_20d_pct}%
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            </div>

            {/* Full 5-Strategy Comparison & Yearly Returns Matrix */}
            <div className="rounded-2xl bg-slate-900/90 border border-slate-800 p-4 overflow-x-auto">
              <h3 className="text-sm sm:text-base font-bold text-white mb-3">
                五大策略 vs 0050 歷年報酬率矩陣（2017–2026 年度績效 %）
              </h3>
              <table className="w-full text-xs font-mono border-collapse min-w-[640px]">
                <thead>
                  <tr className="border-b border-slate-800 text-slate-400 text-left">
                    <th className="py-2 pr-3 font-sans">策略名稱</th>
                    <th className="py-2 px-2 text-right">CAGR</th>
                    <th className="py-2 px-2 text-right">MaxDD</th>
                    {["2018", "2019", "2020", "2021", "2022", "2023", "2024", "2025", "2026"].map(
                      (yr) => (
                        <th key={yr} className="py-2 px-2 text-right">
                          {yr}
                        </th>
                      )
                    )}
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/60">
                  {[
                    ...data.backtest.strategies.map((s) => ({
                      name: s.short_name,
                      metrics: s.metrics,
                      isBench: false,
                    })),
                    {
                      name: "0050 含息基準",
                      metrics: data.backtest.benchmark.metrics,
                      isBench: true,
                    },
                  ].map((row) => (
                    <tr
                      key={row.name}
                      className={row.isBench ? "bg-slate-950/70 font-semibold" : ""}
                    >
                      <td className="py-2.5 pr-3 font-sans font-bold text-white whitespace-nowrap">
                        {row.name}
                      </td>
                      <td className="py-2.5 px-2 text-right text-rose-400 font-bold">
                        +{row.metrics.cagr_pct}%
                      </td>
                      <td className="py-2.5 px-2 text-right text-emerald-400">
                        {row.metrics.max_drawdown_pct}%
                      </td>
                      {["2018", "2019", "2020", "2021", "2022", "2023", "2024", "2025", "2026"].map(
                        (yr) => {
                          const v = row.metrics.yearly_returns[yr] ?? 0;
                          return (
                            <td key={yr} className={`py-2.5 px-2 text-right ${twColor(v)}`}>
                              {v > 0 ? `+${v.toFixed(0)}%` : `${v.toFixed(0)}%`}
                            </td>
                          );
                        }
                      )}
                    </tr>
                  ))}
                </tbody>
              </table>
              <p className="text-[11px] text-slate-500 mt-3 leading-relaxed">
                研究風險揭露：本回測標的池採用現行台灣 50 與中型 100 代表性成分股回溯十年歷史數據，可能隱含部分「生存者偏差（Survivorship Bias）」；實戰配置建議搭配「雙動能全天候」或「法人認養波段」分散單一產業波動，並嚴格遵守停損紀律。
              </p>
            </div>
          </div>
        )}

        {/* ===============================================================
            TAB 5: CUSTOM SINGLE-STOCK 10Y BACKTEST LAB (個股十年回測實驗室)
           =============================================================== */}
        {activeTab === "custom" && (
          <div className="space-y-4">
            <div className="rounded-2xl bg-slate-900/90 border border-slate-800 p-4 sm:p-5 space-y-3.5">
              <div>
                <h1 className="text-base sm:text-lg font-extrabold text-white">
                  任意台股代號・近十年策略即時迴歸回測實驗室
                </h1>
                <p className="text-xs text-slate-400 mt-0.5">
                  支援全台灣上市（.TW）與上櫃（.TWO）任一四碼代號，即時拉取十年還原權息日 K 比較「策略擇時進出 vs 買進持有」
                </p>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
                <div>
                  <label className="block text-[11px] text-slate-400 mb-1">
                    輸入台股代號（上市/上櫃皆可）
                  </label>
                  <input
                    type="text"
                    value={customCode}
                    onChange={(e) => setCustomCode(e.target.value)}
                    onKeyDown={(e) => e.key === "Enter" && runCustomBacktest()}
                    placeholder="例如：2330, 2317, 3017, 3661"
                    className="w-full px-3.5 py-2.5 rounded-xl bg-slate-950 border border-slate-700 text-sm font-mono text-white focus:outline-none focus:border-amber-400"
                  />
                </div>

                <div>
                  <label className="block text-[11px] text-slate-400 mb-1">
                    選擇套用量化策略
                  </label>
                  <select
                    value={customStrategyId}
                    onChange={(e) => {
                      setCustomStrategyId(e.target.value);
                      runCustomBacktest(customCode, e.target.value);
                    }}
                    className="w-full px-3 py-2.5 rounded-xl bg-slate-950 border border-slate-700 text-sm text-white focus:outline-none focus:border-amber-400"
                  >
                    {data.backtest.strategies.map((s) => (
                      <option key={s.id} value={s.id}>
                        {s.name}
                      </option>
                    ))}
                  </select>
                </div>

                <div className="flex items-end">
                  <button
                    onClick={() => runCustomBacktest()}
                    disabled={customLoading}
                    className="w-full py-2.5 px-4 rounded-xl bg-gradient-to-r from-amber-400 to-amber-500 text-slate-950 font-extrabold text-sm shadow-lg shadow-amber-500/20 active:scale-95 disabled:opacity-60 transition"
                  >
                    {customLoading ? "正在運算十年回測..." : "立即執行十年回測"}
                  </button>
                </div>
              </div>

              {/* Quick Popular Stock Chips */}
              <div className="flex items-center gap-1.5 overflow-x-auto no-scrollbar pt-1">
                <span className="text-[11px] text-slate-500 shrink-0">熱門快選：</span>
                {[
                  { c: "2330", n: "台積電" },
                  { c: "2317", n: "鴻海" },
                  { c: "2454", n: "聯發科" },
                  { c: "3661", n: "世芯-KY" },
                  { c: "3017", n: "奇鋐" },
                  { c: "2345", n: "智邦" },
                  { c: "2603", n: "長榮" },
                  { c: "1519", n: "華城" },
                  { c: "3231", n: "緯創" },
                  { c: "2408", n: "南亞科" },
                ].map((item) => (
                  <button
                    key={item.c}
                    onClick={() => {
                      setCustomCode(item.c);
                      runCustomBacktest(item.c, customStrategyId);
                    }}
                    className={`shrink-0 px-2.5 py-1 rounded-lg text-xs font-medium border transition ${
                      customCode === item.c
                        ? "bg-amber-500/20 text-amber-300 border-amber-400/50"
                        : "bg-slate-950 text-slate-300 border-slate-800"
                    }`}
                  >
                    {item.n} {item.c}
                  </button>
                ))}
              </div>
            </div>

            {customError && (
              <div className="p-4 rounded-2xl bg-rose-500/15 border border-rose-500/30 text-xs text-rose-300">
                {customError}
              </div>
            )}

            {customResult && (
              <div className="space-y-4">
                {/* Stock Live Signal Banner */}
                <div className="rounded-2xl bg-slate-900/90 border border-slate-800 p-4 flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <div className="flex items-center gap-2">
                      <h2 className="text-lg font-extrabold text-white">
                        {customResult.stock.name} ({customResult.stock.code})
                      </h2>
                      <span className="font-mono text-base font-bold text-amber-300">
                        ${customResult.stock.latest_price}
                      </span>
                    </div>
                    <div className="text-xs text-slate-400 mt-0.5">
                      回測區間：{customResult.period.start_date} ～ {customResult.period.end_date}（
                      {customResult.period.trading_days} 交易日）· RSI(14) ={" "}
                      {customResult.stock.latest_rsi14}
                    </div>
                  </div>
                  <div
                    className={`px-3.5 py-2 rounded-xl text-xs font-bold border ${
                      customResult.stock.live_signal.includes("持有")
                        ? "bg-rose-500/15 text-rose-300 border-rose-500/40"
                        : "bg-slate-800 text-slate-300 border-slate-700"
                    }`}
                  >
                    目前模型訊號：{customResult.stock.live_signal}
                  </div>
                </div>

                {/* Chart Comparing Strategy vs Buy & Hold */}
                <div className="rounded-2xl bg-slate-900/90 border border-slate-800 p-4 sm:p-5 space-y-4">
                  <EquityChart
                    primaryCurve={customResult.strategy_curve}
                    primaryLabel="量化策略擇時"
                    secondaryCurve={customResult.buy_hold_curve}
                    secondaryLabel={`${customResult.stock.name} 買進持有`}
                    mode="equity"
                  />

                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
                    <div className="p-3 rounded-xl bg-slate-950 border border-slate-800">
                      <div className="text-[11px] text-slate-400">策略年化 vs 買進持有</div>
                      <div className="text-sm font-extrabold font-mono text-amber-300 mt-0.5">
                        {customResult.strategy_metrics.cagr_pct}%{" "}
                        <span className="text-slate-500 font-normal">vs</span>{" "}
                        {customResult.buy_hold_metrics.cagr_pct}%
                      </div>
                    </div>
                    <div className="p-3 rounded-xl bg-slate-950 border border-slate-800">
                      <div className="text-[11px] text-slate-400">最大回撤保護（MaxDD）</div>
                      <div className="text-sm font-extrabold font-mono text-emerald-400 mt-0.5">
                        {customResult.strategy_metrics.max_drawdown_pct}%{" "}
                        <span className="text-slate-500 font-normal">vs</span>{" "}
                        {customResult.buy_hold_metrics.max_drawdown_pct}%
                      </div>
                    </div>
                    <div className="p-3 rounded-xl bg-slate-950 border border-slate-800">
                      <div className="text-[11px] text-slate-400">策略夏普值 Sharpe</div>
                      <div className="text-sm font-extrabold font-mono text-white mt-0.5">
                        {customResult.strategy_metrics.sharpe_ratio}{" "}
                        <span className="text-slate-500 text-xs font-normal">
                          (B&H: {customResult.buy_hold_metrics.sharpe_ratio})
                        </span>
                      </div>
                    </div>
                    <div className="p-3 rounded-xl bg-slate-950 border border-slate-800">
                      <div className="text-[11px] text-slate-400">波段交易勝率 / 次數</div>
                      <div className="text-sm font-extrabold font-mono text-rose-400 mt-0.5">
                        {customResult.strategy_metrics.monthly_win_rate_pct}%{" "}
                        <span className="text-slate-400 text-xs font-normal">
                          ({customResult.strategy_metrics.rebalance_trades} 趟)
                        </span>
                      </div>
                    </div>
                  </div>
                </div>

                {/* Recent 12 Trades Log */}
                <div className="rounded-2xl bg-slate-900/90 border border-slate-800 p-4 overflow-x-auto">
                  <h3 className="text-sm font-bold text-white mb-2.5">
                    近期波段進出場歷史交易明細（已扣除手續費與證交稅）
                  </h3>
                  <table className="w-full text-xs font-mono min-w-[480px]">
                    <thead>
                      <tr className="text-left text-slate-400 border-b border-slate-800">
                        <th className="py-2">買進日期</th>
                        <th className="py-2">賣出/結算日</th>
                        <th className="py-2 text-right">買進價</th>
                        <th className="py-2 text-right">賣出/現價</th>
                        <th className="py-2 text-right">持有天數</th>
                        <th className="py-2 text-right">淨報酬率</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800/60">
                      {customResult.recent_trades.map((tr, ti) => (
                        <tr key={ti}>
                          <td className="py-2 text-slate-300">{tr.entry_date}</td>
                          <td className="py-2 text-slate-300">
                            {tr.exit_date}{" "}
                            {tr.status === "持有中" && (
                              <span className="px-1.5 py-0.2 rounded bg-rose-500/20 text-rose-300 text-[10px] font-sans">
                                持有中
                              </span>
                            )}
                          </td>
                          <td className="py-2 text-right text-slate-300">${tr.entry_price}</td>
                          <td className="py-2 text-right text-slate-300">${tr.exit_price}</td>
                          <td className="py-2 text-right text-slate-400">{tr.holding_days}天</td>
                          <td
                            className={`py-2 text-right font-bold ${twColor(tr.return_pct)}`}
                          >
                            {tr.return_pct > 0 ? "+" : ""}
                            {tr.return_pct}%
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </div>
        )}
      </main>

      {/* Mobile Sticky Bottom Navigation Bar (Thumb-friendly Native App Feel on Phones) */}
      <nav className="md:hidden fixed bottom-0 inset-x-0 z-50 bg-[#0b101b]/95 backdrop-blur-xl border-t border-slate-800 bottom-nav-safe">
        <div className="grid grid-cols-5 h-16">
          {[
            { id: "overview", label: "飆股共識", icon: Flame },
            { id: "gooaye", label: "股癌專區", icon: Headphones },
            { id: "analysts", label: "分析師", icon: Users },
            { id: "strategies", label: "十年策略", icon: LineChart },
            { id: "custom", label: "個股回測", icon: BarChart3 },
          ].map((tab) => {
            const Icon = tab.icon;
            const active = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                onClick={() => {
                  setActiveTab(tab.id as TabId);
                  window.scrollTo({ top: 0, behavior: "smooth" });
                }}
                className={`flex flex-col items-center justify-center gap-1 transition ${
                  active ? "text-amber-400" : "text-slate-400 active:text-slate-200"
                }`}
              >
                <Icon className={`w-5 h-5 ${active ? "stroke-[2.5]" : "stroke-[1.8]"}`} />
                <span className="text-[10px] font-semibold tracking-tight">{tab.label}</span>
              </button>
            );
          })}
        </div>
      </nav>
    </div>
  );
}
