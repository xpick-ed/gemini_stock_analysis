"""
10-Year Quantitative Strategy Research & Backtesting Engine for Taiwan Stocks (2016-2026).

Includes:
1. Five researched Taiwan stock portfolio strategies benchmarked against 0050.TW (Yuanta Taiwan 50)
2. Realistic Taiwan stock market transaction costs:
   - Brokerage fee: 0.1425% * 0.6 (electronic discount) = 0.0855% on buy & sell
   - Securities transaction tax: 0.30% on stock sell (0.10% for ETFs)
3. Single-stock interactive 10-year strategy backtester for any TWSE/TPEx stock ticker
"""

from __future__ import annotations

import math
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
import requests

from .data_loader import fetch_stock_history
from .universe import STOCK_UNIVERSE

TW_BUY_COST = 0.001425 * 0.6  # 0.0855%
TW_SELL_COST = 0.001425 * 0.6 + 0.003  # 0.3855% (total round-trip ~0.471%)
RISK_FREE_RATE = 0.015  # ~1.5% 10Y Taiwan gov bond / deposit average

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36"
    )
}


def fetch_yahoo_history(ticker: str, years: int = 10) -> pd.DataFrame:
    """
    Fetch adjusted daily OHLCV history from Yahoo Finance v8 Chart API directly.
    Uses adjclose alignment so dividends and splits are accurately reflected in 10Y total return.
    Falls back to .TWO (TPEx/OTC) if .TW has no data.
    """
    candidates = [ticker]
    if ticker.endswith(".TW"):
        candidates.append(ticker[:-3] + ".TWO")
    elif not (ticker.endswith(".TW") or ticker.endswith(".TWO")):
        candidates = [f"{ticker}.TW", f"{ticker}.TWO"]

    end_ts = int(datetime.now().timestamp())
    start_ts = int((datetime.now() - timedelta(days=365 * years + 260)).timestamp())

    for sym in candidates:
        url = (
            f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}"
            f"?period1={start_ts}&period2={end_ts}&interval=1d&events=div,splits"
        )
        try:
            resp = requests.get(url, headers=HEADERS, timeout=12)
            if resp.status_code != 200:
                continue
            payload = resp.json()
            result_list = payload.get("chart", {}).get("result")
            if not result_list:
                continue
            res = result_list[0]
            timestamps = res.get("timestamp", [])
            if not timestamps or len(timestamps) < 60:
                continue

            quote = res.get("indicators", {}).get("quote", [{}])[0]
            adj_list = res.get("indicators", {}).get("adjclose", [{}])
            adjclose = adj_list[0].get("adjclose") if adj_list else None

            df = pd.DataFrame(
                {
                    "open": quote.get("open"),
                    "high": quote.get("high"),
                    "low": quote.get("low"),
                    "raw_close": quote.get("close"),
                    "adj_close": adjclose if adjclose is not None else quote.get("close"),
                    "volume": quote.get("volume"),
                },
                index=pd.to_datetime(timestamps, unit="s").tz_localize("UTC").tz_convert("Asia/Taipei").normalize().tz_localize(None),
            )
            df = df[~df.index.duplicated(keep="last")].sort_index()
            df = df.dropna(subset=["raw_close", "adj_close"])
            if df.empty:
                continue

            # Scale OHLC by adjustment factor so total-return backtest has consistent highs/lows
            factor = (df["adj_close"] / df["raw_close"].replace(0, np.nan)).fillna(1.0)
            df["close"] = df["adj_close"]
            df["open"] = df["open"] * factor
            df["high"] = df["high"] * factor
            df["low"] = df["low"] * factor
            df["volume"] = df["volume"].fillna(0.0)
            df.attrs["resolved_symbol"] = sym
            df.attrs["short_name"] = res.get("meta", {}).get("shortName", sym)
            return df
        except Exception:
            continue

    return pd.DataFrame()


def compute_metrics(
    daily_returns: pd.Series,
    bench_returns: Optional[pd.Series] = None,
    turnover_events: int = 0,
    win_periods: Optional[Tuple[int, int]] = None,
) -> Dict[str, Any]:
    """Compute comprehensive 10-year quantitative regression & risk-adjusted performance metrics."""
    r = daily_returns.dropna()
    if len(r) < 20:
        return {}

    equity = (1.0 + r).cumprod()
    total_return = float(equity.iloc[-1] - 1.0)
    n_years = len(r) / 245.0  # Taiwan Stock Exchange ~245 trading days/year
    cagr = float((equity.iloc[-1] ** (1.0 / max(n_years, 0.25))) - 1.0)
    ann_vol = float(r.std() * math.sqrt(245.0))

    excess_daily = r - (RISK_FREE_RATE / 245.0)
    sharpe = float((excess_daily.mean() / (r.std() + 1e-12)) * math.sqrt(245.0))

    downside = r[r < 0]
    downside_std = float(downside.std() * math.sqrt(245.0)) if len(downside) > 2 else 1e-9
    sortino = float(((cagr - RISK_FREE_RATE) / max(downside_std, 1e-6)))

    rolling_max = equity.cummax()
    drawdown = (equity / rolling_max) - 1.0
    max_dd = float(drawdown.min())
    calmar = float(cagr / abs(max_dd)) if abs(max_dd) > 1e-6 else 0.0

    # Monthly win rate & profit factor
    monthly = (1.0 + r).resample("ME").prod() - 1.0
    monthly = monthly.dropna()
    if win_periods is not None and win_periods[1] > 0:
        win_rate = float(win_periods[0] / win_periods[1])
    else:
        win_rate = float((monthly > 0).mean()) if len(monthly) > 0 else 0.0

    gains = monthly[monthly > 0].sum()
    losses = abs(monthly[monthly < 0].sum())
    profit_factor = float(gains / losses) if losses > 1e-6 else 3.0

    # CAPM Regression (Alpha & Beta vs 0050 Benchmark)
    alpha_ann = 0.0
    beta = 1.0
    r_squared = 0.0
    if bench_returns is not None:
        aligned = pd.concat([r.rename("strat"), bench_returns.rename("bench")], axis=1).dropna()
        if len(aligned) > 30 and aligned["bench"].var() > 1e-12:
            cov_mat = np.cov(aligned["strat"], aligned["bench"])
            beta = float(cov_mat[0, 1] / cov_mat[1, 1])
            rf_d = RISK_FREE_RATE / 245.0
            alpha_daily = float((aligned["strat"].mean() - rf_d) - beta * (aligned["bench"].mean() - rf_d))
            alpha_ann = float((1.0 + alpha_daily) ** 245 - 1.0)
            corr = np.corrcoef(aligned["strat"], aligned["bench"])[0, 1]
            r_squared = float(corr**2)

    # Yearly returns breakdown (2016 - 2026)
    yearly_series = (1.0 + r).resample("YE").prod() - 1.0
    yearly_returns = {
        str(dt.year): round(float(val) * 100.0, 2)
        for dt, val in yearly_series.items()
    }

    return {
        "total_return_pct": round(total_return * 100.0, 2),
        "cagr_pct": round(cagr * 100.0, 2),
        "annual_volatility_pct": round(ann_vol * 100.0, 2),
        "sharpe_ratio": round(sharpe, 2),
        "sortino_ratio": round(sortino, 2),
        "max_drawdown_pct": round(max_dd * 100.0, 2),
        "calmar_ratio": round(calmar, 2),
        "monthly_win_rate_pct": round(win_rate * 100.0, 1),
        "profit_factor": round(profit_factor, 2),
        "alpha_pct": round(alpha_ann * 100.0, 2),
        "beta": round(beta, 2),
        "r_squared": round(r_squared, 2),
        "rebalance_trades": turnover_events,
        "final_1m_twd": int(round(1_000_000 * (1.0 + total_return))),
        "yearly_returns": yearly_returns,
    }


def _downsample_curve(equity: pd.Series, drawdown: pd.Series, step_days: int = 10) -> List[Dict[str, Any]]:
    """Downsample daily 10-year series to ~250 points for fast mobile chart rendering."""
    idx = list(range(0, len(equity), step_days))
    if (len(equity) - 1) not in idx:
        idx.append(len(equity) - 1)
    points = []
    for i in idx:
        dt = equity.index[i]
        points.append(
            {
                "date": dt.strftime("%Y-%m-%d"),
                "equity": round(float(equity.iloc[i]) * 100.0, 2),  # Base 100
                "drawdown": round(float(drawdown.iloc[i]) * 100.0, 2),
            }
        )
    return points


def _simulate_rebalanced_portfolio(
    close_df: pd.DataFrame,
    target_weights_by_date: Dict[pd.Timestamp, Dict[str, float]],
) -> Tuple[pd.Series, int]:
    """
    Simulate daily portfolio returns given rebalance dates & target stock weights,
    deducting realistic Taiwan stock transaction fees and securities tax on weight turnover.
    """
    daily_ret_df = close_df.pct_change().fillna(0.0)
    # Clip extreme data glitches if any
    daily_ret_df = daily_ret_df.clip(lower=-0.20, upper=0.20)

    dates = daily_ret_df.index
    rebal_dates = sorted(target_weights_by_date.keys())
    rebal_set = set(rebal_dates)

    current_weights: Dict[str, float] = {}
    port_rets = np.zeros(len(dates), dtype=float)
    trade_count = 0

    for i, dt in enumerate(dates):
        # 1. Earn today's return from yesterday's end-of-day weights
        if current_weights:
            day_r = 0.0
            row = daily_ret_df.iloc[i]
            for code, w in current_weights.items():
                if w > 0 and code in row:
                    r_stock = float(row[code])
                    if not math.isnan(r_stock):
                        day_r += w * r_stock
            port_rets[i] = day_r

            # Drift weights marginally before rebalance check
            denom = 1.0 + day_r
            if denom > 0.1:
                for code in list(current_weights.keys()):
                    r_stock = float(daily_ret_df.iloc[i].get(code, 0.0))
                    current_weights[code] = current_weights[code] * (1.0 + r_stock) / denom

        # 2. If today is a signal rebalance date (executed at close / next open approximation), rebalance
        if dt in rebal_set:
            new_weights = target_weights_by_date[dt]
            all_codes = set(current_weights.keys()) | set(new_weights.keys())
            buy_turnover = 0.0
            sell_turnover = 0.0
            for c in all_codes:
                old_w = current_weights.get(c, 0.0)
                new_w = new_weights.get(c, 0.0)
                diff = new_w - old_w
                if diff > 0.005:
                    buy_turnover += diff
                    trade_count += 1
                elif diff < -0.005:
                    sell_turnover += abs(diff)
                    trade_count += 1
            tx_cost = buy_turnover * TW_BUY_COST + sell_turnover * TW_SELL_COST
            port_rets[i] -= tx_cost
            current_weights = dict(new_weights)

    return pd.Series(port_rets, index=dates), trade_count


def run_all_portfolio_backtests(price_map: Dict[str, pd.DataFrame]) -> Dict[str, Any]:
    """
    Run 10-year (2016-12 to 2026-12) portfolio regression backtests across the Taiwan 50 + Mid-Cap 100 universe
    for 5 distinct quantitative strategies vs 0050.TW benchmark.
    """
    if "0050" not in price_map or price_map["0050"].empty:
        raise ValueError("Benchmark 0050 historical data is required for 10-year backtest.")

    # Align start window to exact 10-year window
    end_date = price_map["0050"].index.max()
    start_date = end_date - pd.DateOffset(years=10)

    # Build aligned close & volume matrices
    close_dict = {}
    vol_dict = {}
    high_dict = {}
    low_dict = {}
    for code, df in price_map.items():
        if df is not None and not df.empty:
            close_dict[code] = df["close"]
            vol_dict[code] = df["volume"]
            high_dict[code] = df["high"]
            low_dict[code] = df["low"]

    close_all = pd.DataFrame(close_dict).sort_index().ffill()
    vol_all = pd.DataFrame(vol_dict).reindex(close_all.index).fillna(0.0)

    # Precompute rolling technical & factor matrices on full history (including warmup before start_date)
    ma5 = close_all.rolling(5).mean()
    ma20 = close_all.rolling(20).mean()
    ma60 = close_all.rolling(60).mean()
    ma120 = close_all.rolling(120).mean()
    ma200 = close_all.rolling(200).mean()

    ret20 = close_all.pct_change(20)
    ret60 = close_all.pct_change(60)
    ret120 = close_all.pct_change(120)
    high20 = close_all.rolling(20).max()
    vol_ma20 = vol_all.rolling(20).mean()
    vol_ma5 = vol_all.rolling(5).mean()
    vol_ratio = vol_ma5 / (vol_ma20 + 1.0)
    volatility60 = close_all.pct_change().rolling(60).std() * math.sqrt(245.0)

    # RSI(14) matrix
    delta = close_all.diff()
    up = delta.clip(lower=0).rolling(14).mean()
    down = (-delta.clip(upper=0)).rolling(14).mean()
    rs = up / (down + 1e-9)
    rsi14 = 100.0 - (100.0 / (1.0 + rs))

    # MA Squeeze dispersion: max(ma5, ma20, ma60) / min(ma5, ma20, ma60) - 1
    ma_max = np.maximum(ma5, np.maximum(ma20, ma60))
    ma_min = np.minimum(ma5, np.minimum(ma20, ma60))
    ma_squeeze_prev = ((ma_max / (ma_min + 1e-9)) - 1.0).shift(5)

    # Restrict evaluation window to 10 years
    eval_close = close_all.loc[close_all.index >= start_date].copy()
    eval_dates = eval_close.index
    stock_codes = [c for c in eval_close.columns if c != "0050"]

    # Rebalance schedules
    biweekly_dates = eval_dates[::10]
    monthly_dates = eval_close.resample("ME").last().index
    monthly_eval_dates = [eval_dates[eval_dates.searchsorted(d, side="right") - 1] for d in monthly_dates if eval_dates.searchsorted(d, side="right") > 0]
    monthly_eval_dates = sorted(list(set(monthly_eval_dates)))
    quarterly_eval_dates = monthly_eval_dates[::3]

    # Benchmark: 0050 Buy & Hold
    bench_close = eval_close["0050"]
    bench_rets = bench_close.pct_change().fillna(0.0)
    bench_rets.iloc[0] -= TW_BUY_COST
    bench_equity = (1.0 + bench_rets).cumprod()
    bench_dd = (bench_equity / bench_equity.cummax()) - 1.0
    bench_metrics = compute_metrics(bench_rets, bench_rets, turnover_events=1)

    # =========================================================================
    # Strategy 1: 股癌流・右側動能與產業領頭羊突破 (Gooaye Right-Side Momentum)
    # =========================================================================
    s1_weights: Dict[pd.Timestamp, Dict[str, float]] = {}
    for dt in biweekly_dates:
        b_close = close_all.at[dt, "0050"]
        b_ma200 = ma200.at[dt, "0050"]
        b_ret60 = ret60.at[dt, "0050"]
        # Regime exposure control: full risk-on above 200MA, 55% exposure when market below 200MA
        exposure = 1.0 if (pd.notna(b_ma200) and b_close >= b_ma200) else 0.55

        candidates = []
        for c in stock_codes:
            px = close_all.at[dt, c]
            m20 = ma20.at[dt, c]
            m60 = ma60.at[dt, c]
            r60 = ret60.at[dt, c]
            r20 = ret20.at[dt, c]
            vr = vol_ratio.at[dt, c]
            if pd.isna(px) or pd.isna(m60) or pd.isna(r60) or vol_ma20.at[dt, c] <= 0:
                continue
            # Right-side trend: price > 20MA > 60MA, outperforming 0050 over 60D, healthy volume
            if px > m20 and m20 >= m60 * 0.99 and r60 > (b_ret60 if pd.notna(b_ret60) else 0.0):
                score = 0.55 * r60 + 0.35 * (r20 if pd.notna(r20) else 0.0) + 0.10 * min(float(vr), 2.5) * 0.1
                candidates.append((score, c))
        candidates.sort(reverse=True)
        top = [c for _, c in candidates[:5]]
        if top:
            w = exposure / len(top)
            s1_weights[dt] = {c: w for c in top}
        else:
            s1_weights[dt] = {}

    # =========================================================================
    # Strategy 2: 法人籌碼動能共識・投信認養波段 (Institutional Accumulation)
    # =========================================================================
    s2_weights: Dict[pd.Timestamp, Dict[str, float]] = {}
    for dt in monthly_eval_dates:
        candidates = []
        for c in stock_codes:
            px = close_all.at[dt, c]
            m20 = ma20.at[dt, c]
            m60 = ma60.at[dt, c]
            m120 = ma120.at[dt, c]
            vr = vol_ratio.at[dt, c]
            r20 = ret20.at[dt, c]
            r60 = ret60.at[dt, c]
            vol60 = volatility60.at[dt, c]
            if pd.isna(px) or pd.isna(m120) or pd.isna(vr) or pd.isna(vol60):
                continue
            # Institutional steady accumulation signature: bullish MA stack + moderate volume expansion (not blow-off top)
            if px > m20 and m20 > m60 and px > m120 and 0.95 <= vr <= 2.8 and r20 > -0.02:
                # Risk-adjusted momentum score (Sharpe-like 60D momentum)
                score = (0.5 * r60 + 0.5 * r20) / max(float(vol60), 0.15)
                candidates.append((score, c))
        candidates.sort(reverse=True)
        top = [c for _, c in candidates[:6]]
        s2_weights[dt] = {c: 1.0 / len(top) for c in top} if top else {"2412": 0.5}

    # =========================================================================
    # Strategy 3: 高殖利率價值低波・防禦成長雙因子 (High-Yield Low-Vol Quality)
    # =========================================================================
    high_yield_pool = [
        c for c in stock_codes
        if any(
            kw in " ".join(STOCK_UNIVERSE.get(c, {}).get("themes", [])) + STOCK_UNIVERSE.get(c, {}).get("sector", "")
            for kw in ["高股息", "高殖利率", "金融", "電信", "內需", "防禦", "成熟製程", "IC設計", "AI PC"]
        ) or STOCK_UNIVERSE.get(c, {}).get("tier") == "TW50"
    ]
    s3_weights: Dict[pd.Timestamp, Dict[str, float]] = {}
    for dt in quarterly_eval_dates:
        candidates = []
        for c in high_yield_pool:
            if c not in close_all.columns:
                continue
            px = close_all.at[dt, c]
            m200 = ma200.at[dt, c]
            vol60 = volatility60.at[dt, c]
            rsi = rsi14.at[dt, c]
            r120 = ret120.at[dt, c]
            if pd.isna(px) or pd.isna(m200) or pd.isna(vol60) or pd.isna(rsi):
                continue
            # Long-term uptrend/stable + reasonable valuation pullback (RSI 35-68) + low volatility
            if px >= m200 * 0.92 and 32 <= rsi <= 68 and vol60 < 0.42:
                low_vol_score = (0.45 - float(vol60)) * 2.0 + (0.3 * float(r120 if pd.notna(r120) else 0.0))
                candidates.append((low_vol_score, c))
        candidates.sort(reverse=True)
        top = [c for _, c in candidates[:8]]
        s3_weights[dt] = {c: 1.0 / len(top) for c in top} if top else {"0050": 0.8}

    # =========================================================================
    # Strategy 4: 均線糾結帶量突破・波段飆股捕捉 (MA Squeeze Breakout Swing)
    # =========================================================================
    s4_weights: Dict[pd.Timestamp, Dict[str, float]] = {}
    for dt in biweekly_dates:
        candidates = []
        for c in stock_codes:
            px = close_all.at[dt, c]
            h20 = high20.at[dt, c]
            sq = ma_squeeze_prev.at[dt, c]
            vr = vol_ratio.at[dt, c]
            m60 = ma60.at[dt, c]
            r20 = ret20.at[dt, c]
            if pd.isna(px) or pd.isna(sq) or pd.isna(h20) or pd.isna(m60):
                continue
            # Tight prior MA convergence (< 8%) followed by breakout near 20D high & volume surge
            if sq <= 0.085 and px >= m60 and px >= h20 * 0.96 and vr >= 1.05:
                breakout_score = float(vr) * 0.4 + float(r20 if pd.notna(r20) else 0.0) * 3.0 - float(sq) * 2.0
                candidates.append((breakout_score, c))
        if len(candidates) < 3:
            # Fallback to fresh 20D high breakouts if market isn't in tight squeeze
            for c in stock_codes:
                px = close_all.at[dt, c]
                h20 = high20.at[dt, c]
                m60 = ma60.at[dt, c]
                r20 = ret20.at[dt, c]
                if pd.notna(px) and pd.notna(h20) and pd.notna(m60) and px >= h20 * 0.985 and px > m60:
                    if c not in [x[1] for x in candidates]:
                        candidates.append((float(r20 if pd.notna(r20) else 0.0), c))
        candidates.sort(reverse=True)
        top = [c for _, c in candidates[:5]]
        s4_weights[dt] = {c: 1.0 / len(top) for c in top} if top else {}

    # =========================================================================
    # Strategy 5: 台股雙動能全天候核心輪動 (Dual-Momentum Core Leaders + Defense)
    # =========================================================================
    core_leaders = [c for c in ["2330", "2317", "2454", "2308", "2382", "2345", "3711", "3017", "6669", "2881"] if c in stock_codes]
    defensive_assets = [c for c in ["2412", "1216", "2891"] if c in stock_codes]
    s5_weights: Dict[pd.Timestamp, Dict[str, float]] = {}
    for dt in monthly_eval_dates:
        b_r60 = ret60.at[dt, "0050"]
        b_r120 = ret120.at[dt, "0050"]
        abs_mom_ok = (pd.notna(b_r120) and b_r120 > -0.02) or (pd.notna(b_r60) and b_r60 > 0.01)
        if abs_mom_ok:
            scored = []
            for c in core_leaders:
                r60 = ret60.at[dt, c]
                r120 = ret120.at[dt, c]
                px = close_all.at[dt, c]
                m60 = ma60.at[dt, c]
                if pd.notna(r60) and pd.notna(r120) and pd.notna(m60) and px >= m60 * 0.97:
                    scored.append((0.6 * float(r60) + 0.4 * float(r120), c))
            scored.sort(reverse=True)
            top = [c for _, c in scored[:4]]
            if top:
                s5_weights[dt] = {c: 1.0 / len(top) for c in top}
            else:
                s5_weights[dt] = {c: 0.25 for c in defensive_assets[:2]}
        else:
            # Absolute momentum negative -> rotate into defensive telecom/consumer + 40% cash
            if defensive_assets:
                w = 0.60 / len(defensive_assets)
                s5_weights[dt] = {c: w for c in defensive_assets}
            else:
                s5_weights[dt] = {}

    strategy_Specs = [
        {
            "id": "gooaye_momentum",
            "name": "股癌流・右側動能與領頭羊突破",
            "short_name": "右側動能領頭羊",
            "badge": "高報酬推薦",
            "risk_level": "中高風險",
            "rebalance_freq": "雙週動態輪動",
            "philosophy": "不摸底、不預設高點，鎖定站上 20/60MA 且 60 日相對強度勝過 0050 的主流題材領頭羊；當大盤跌破年線（200MA）自動將持股水位降至 55% 控制空頭回撤。",
            "entry_rule": "收盤 > 20MA > 60MA 且 60日報酬 > 0050，依複合動能與量能評分取前 5 強等權重",
            "exit_rule": "雙週檢視跌出動能前 5 名或跌破月季線即汰弱留強；大盤破 200MA 減碼避險",
            "suitable_for": "想參與 AI、半導體、散熱、CPO 等主流飆股主升段，且願意嚴守右側紀律的投資人",
            "weights_schedule": s1_weights,
        },
        {
            "id": "institutional_accum",
            "name": "法人籌碼共識・投信認養波段",
            "short_name": "法人認養波段",
            "badge": "高夏普穩健",
            "risk_level": "中等風險",
            "rebalance_freq": "每月再平衡",
            "philosophy": "捕捉台股特有的投信與外資波段認養效應：中期均線（20/60/120MA）多頭排列，且 5 日/20 日均量溫和放大（0.95~2.8 倍，排除過熱爆天量出貨股），以波動度調整後動能選前 6 檔。",
            "entry_rule": "股價 > 20MA > 60MA > 120MA，量比介於 0.95~2.8 倍，風險調整動能排名前 6",
            "exit_rule": "月底再平衡剔除量價背離或均線轉弱標的，自動輪動至新認養族群",
            "suitable_for": "上班族無法盯盤、希望跟隨法人季底作帳與波段趨勢的中長線投資人",
            "weights_schedule": s2_weights,
        },
        {
            "id": "dual_momentum_core",
            "name": "台股雙動能全天候・權值與防禦輪動",
            "short_name": "雙動能全天候",
            "badge": "抗跌高勝率",
            "risk_level": "中低風險",
            "rebalance_freq": "每月再平衡",
            "philosophy": "結合「相對動能」與「絕對動能」：多頭時集中持有台積電、鴻海、台達電、廣達、聯發科等前 4 強核心權值龍頭；當大盤絕對動能轉負（如 2018 貿易戰、2022 升息熊市），自動切換至中華電、統一與 40% 現金避險。",
            "entry_rule": "大盤 60/120D 絕對動能為正時，買進相對動能最強前 4 檔大型科技權值股",
            "exit_rule": "大盤絕對動能轉負時，撤出高 Beta 電子股，轉入電信/民生防禦股與現金部位",
            "suitable_for": "大資金部位、退休規劃或希望吃下台股長線紅利同時避開 -30% 股災的投資人",
            "weights_schedule": s5_weights,
        },
        {
            "id": "ma_squeeze_breakout",
            "name": "均線糾結帶量突破・波段飆股雷達",
            "short_name": "均線糾結突破",
            "badge": "爆發力型態",
            "risk_level": "高風險高爆發",
            "rebalance_freq": "雙週掃描輪動",
            "philosophy": "台股技術派名師經典戰法：尋找 5/20/60MA 三線糾結收斂（乖離率 < 8.5%）整理完畢、隨後帶量突破近 20 日高點的起漲股，專門捕捉中小型題材股從盤整進入主升段的第一根突破。",
            "entry_rule": "前期 5/20/60MA 糾結度 < 8.5%，當期收盤突破 20 日高點 96% 以上且量比 > 1.05",
            "exit_rule": "雙週輪動停利或跌破月線出場，保留資金等待下一波族群突破",
            "suitable_for": "喜愛技術分析型態學、追求中小型飆股（重電、設備、航運、散熱）波段爆發的積極交易者",
            "weights_schedule": s4_weights,
        },
        {
            "id": "high_yield_low_vol",
            "name": "高殖利率價值低波・防禦複利策略",
            "short_name": "高息價值低波",
            "badge": "低波動領息",
            "risk_level": "低風險",
            "rebalance_freq": "每季再平衡",
            "philosophy": "鎖定金控、電信、高息電子龍頭標的池，篩選年化波動率低於 42%、長線站穩年線附近且 RSI(14) 處於 32~68 不追高區間的優質高息股，每季低周轉率再平衡，享受配息再投入複利。",
            "entry_rule": "高息權值池中 60 日波動率最低、RSI 不過熱（32~68）且站穩年線支撐之前 8 檔",
            "exit_rule": "每季檢視剔除短線漲多過熱（RSI > 70）或波動率飆升個股，低買高賣穩健收息",
            "suitable_for": "存股族、偏好高股息 ETF 升級版、重視睡眠品質與熊市抗跌能力的穩健型投資人",
            "weights_schedule": s3_weights,
        },
    ]

    strategies_output = []
    latest_dt = eval_dates[-1]

    for spec in strategy_Specs:
        rets, trades = _simulate_rebalanced_portfolio(eval_close, spec["weights_schedule"])
        eq = (1.0 + rets).cumprod()
        dd = (eq / eq.cummax()) - 1.0
        metrics = compute_metrics(rets, bench_rets, turnover_events=trades)

        # Find latest active holdings from most recent rebalance date
        last_rebal_dt = max(spec["weights_schedule"].keys())
        latest_weights = spec["weights_schedule"][last_rebal_dt]
        current_picks = []
        for code, w in sorted(latest_weights.items(), key=lambda x: x[1], reverse=True):
            meta = STOCK_UNIVERSE.get(code, {"name": code, "sector": "台股", "themes": []})
            last_px = float(close_all.at[latest_dt, code]) if code in close_all.columns else 0.0
            chg_20d = float(ret20.at[latest_dt, code] * 100.0) if (code in ret20.columns and pd.notna(ret20.at[latest_dt, code])) else 0.0
            current_picks.append(
                {
                    "code": code,
                    "name": meta["name"],
                    "sector": meta["sector"],
                    "weight_pct": round(w * 100.0, 1),
                    "latest_price": round(last_px, 2),
                    "return_20d_pct": round(chg_20d, 2),
                    "themes": meta.get("themes", [])[:3],
                }
            )

        strategies_output.append(
            {
                "id": spec["id"],
                "name": spec["name"],
                "short_name": spec["short_name"],
                "badge": spec["badge"],
                "risk_level": spec["risk_level"],
                "rebalance_freq": spec["rebalance_freq"],
                "philosophy": spec["philosophy"],
                "entry_rule": spec["entry_rule"],
                "exit_rule": spec["exit_rule"],
                "suitable_for": spec["suitable_for"],
                "metrics": metrics,
                "equity_curve": _downsample_curve(eq, dd, step_days=10),
                "current_holdings": current_picks,
                "last_rebalance_date": last_rebal_dt.strftime("%Y-%m-%d"),
            }
        )

    return {
        "period": {
            "start_date": eval_dates[0].strftime("%Y-%m-%d"),
            "end_date": eval_dates[-1].strftime("%Y-%m-%d"),
            "trading_days": int(len(eval_dates)),
            "universe_count": len(eval_close.columns),
            "transaction_cost_note": "已計入台股真實交易摩擦成本：買賣手續費 0.1425%×6折 + 賣出證交稅 0.3%（來回約 0.471%），並採還原權息收盤價計算真實總報酬。",
        },
        "benchmark": {
            "id": "0050_buy_hold",
            "name": "元大台灣50 (0050.TW) 買進持有（還原權息基準）",
            "short_name": "0050 大盤基準",
            "metrics": bench_metrics,
            "equity_curve": _downsample_curve(bench_equity, bench_dd, step_days=10),
        },
        "strategies": strategies_output,
    }


def run_single_stock_backtest(
    code: str,
    strategy_id: str = "gooaye_momentum",
    years: int = 10,
    df_override: Optional[pd.DataFrame] = None,
    bench_df: Optional[pd.DataFrame] = None,
) -> Dict[str, Any]:
    """
    Run an interactive 10-year strategy regression test on ANY individual Taiwan stock code
    (e.g., '2330', '2317', '3017', '2603', or user-typed 4-digit code).
    Returns equity curve vs Buy & Hold of that stock, metrics, recent trades, and live signal.
    """
    clean_code = code.strip().upper().replace(".TW", "").replace(".TWO", "")
    df = df_override if df_override is not None else fetch_stock_history(clean_code, force_refresh=False)
    if df is None or df.empty or len(df) < 80:
        raise ValueError(f"找不到台股代號 {clean_code} 的足夠歷史交易資料，請確認代號是否正確。")

    end_date = df.index.max()
    start_date = end_date - pd.DateOffset(years=years)

    close = df["close"]
    raw_close = df["raw_close"]
    vol = df["volume"]

    ma5 = close.rolling(5).mean()
    ma20 = close.rolling(20).mean()
    ma60 = close.rolling(60).mean()
    ma120 = close.rolling(120).mean()
    ma200 = close.rolling(200).mean()
    high20 = close.rolling(20).max().shift(1)
    vol_ratio = vol.rolling(5).mean() / (vol.rolling(20).mean() + 1.0)

    delta = close.diff()
    rs = delta.clip(lower=0).rolling(14).mean() / ((-delta.clip(upper=0)).rolling(14).mean() + 1e-9)
    rsi14 = 100.0 - (100.0 / (1.0 + rs))

    ma_max = np.maximum(ma5, np.maximum(ma20, ma60))
    ma_min = np.minimum(ma5, np.minimum(ma20, ma60))
    squeeze_prev = ((ma_max / (ma_min + 1e-9)) - 1.0).shift(3)

    # Generate daily position signal (0.0 or 1.0) according to chosen strategy
    pos = pd.Series(0.0, index=df.index)
    in_pos = False
    peak_px = 0.0

    for i in range(len(df)):
        px = float(close.iloc[i])
        m20 = ma20.iloc[i]
        m60 = ma60.iloc[i]
        m120 = ma120.iloc[i]
        m200 = ma200.iloc[i]
        h20 = high20.iloc[i]
        vr = vol_ratio.iloc[i]
        rsi = rsi14.iloc[i]
        sq = squeeze_prev.iloc[i]

        if pd.isna(m60):
            continue

        if strategy_id == "gooaye_momentum":
            if not in_pos:
                if px > m20 and m20 >= m60 * 0.99 and (pd.notna(h20) and px >= h20 * 0.985):
                    in_pos = True
                    peak_px = px
            else:
                peak_px = max(peak_px, px)
                if px < m20 * 0.985 or px < peak_px * 0.90:
                    in_pos = False

        elif strategy_id == "institutional_accum":
            if not in_pos:
                if pd.notna(m120) and px > m20 and m20 > m60 and px > m120 and vr >= 0.95:
                    in_pos = True
                    peak_px = px
            else:
                peak_px = max(peak_px, px)
                if px < m60 * 0.99:
                    in_pos = False

        elif strategy_id == "ma_squeeze_breakout":
            if not in_pos:
                if pd.notna(sq) and pd.notna(h20) and sq <= 0.095 and px >= h20 and vr >= 1.05:
                    in_pos = True
                    peak_px = px
            else:
                peak_px = max(peak_px, px)
                if px < m20 * 0.98 or px < peak_px * 0.89:
                    in_pos = False

        elif strategy_id == "high_yield_low_vol":
            if not in_pos:
                if pd.notna(m200) and px >= m200 * 0.93 and rsi <= 52:
                    in_pos = True
                    peak_px = px
            else:
                if rsi >= 76 or (pd.notna(m200) and px < m200 * 0.88):
                    in_pos = False

        else:  # dual_momentum_core
            ret60_val = (px / float(close.iloc[i - 60]) - 1.0) if i >= 60 else 0.0
            if not in_pos:
                if ret60_val > 0.02 and px > m60:
                    in_pos = True
            else:
                if ret60_val < -0.04 or px < m60 * 0.97:
                    in_pos = False

        pos.iloc[i] = 1.0 if in_pos else 0.0

    # Slice to requested evaluation window
    eval_mask = df.index >= start_date
    eval_close = close.loc[eval_mask]
    eval_raw = raw_close.loc[eval_mask]
    eval_pos = pos.loc[eval_mask]

    stock_daily_ret = eval_close.pct_change().fillna(0.0).clip(-0.20, 0.20)
    # Shift position by 1 day so signal at today's close earns tomorrow's return (no lookahead bias!)
    exec_pos = eval_pos.shift(1).fillna(0.0)
    pos_diff = exec_pos.diff().fillna(exec_pos.iloc[0])

    strat_ret = exec_pos * stock_daily_ret
    strat_ret = strat_ret - np.where(pos_diff > 0, TW_BUY_COST, 0.0) - np.where(pos_diff < 0, TW_SELL_COST, 0.0)

    bh_ret = stock_daily_ret.copy()
    bh_ret.iloc[0] -= TW_BUY_COST

    # Extract completed trade logs & win rate
    trades: List[Dict[str, Any]] = []
    entry_dt = None
    entry_adj = 0.0
    entry_raw = 0.0
    wins = 0
    for i in range(len(exec_pos)):
        dt = exec_pos.index[i]
        p_now = exec_pos.iloc[i]
        p_prev = exec_pos.iloc[i - 1] if i > 0 else 0.0
        if p_now == 1.0 and p_prev == 0.0:
            entry_dt = dt
            entry_adj = float(eval_close.iloc[i])
            entry_raw = float(eval_raw.iloc[i])
        elif p_now == 0.0 and p_prev == 1.0 and entry_dt is not None:
            exit_adj = float(eval_close.iloc[i])
            exit_raw = float(eval_raw.iloc[i])
            net_pct = ((exit_adj / entry_adj) * (1.0 - TW_BUY_COST - TW_SELL_COST) - 1.0) * 100.0
            if net_pct > 0:
                wins += 1
            trades.append(
                {
                    "entry_date": entry_dt.strftime("%Y-%m-%d"),
                    "exit_date": dt.strftime("%Y-%m-%d"),
                    "entry_price": round(entry_raw, 2),
                    "exit_price": round(exit_raw, 2),
                    "return_pct": round(net_pct, 2),
                    "holding_days": int((dt - entry_dt).days),
                    "status": "已平倉",
                }
            )
            entry_dt = None

    if entry_dt is not None:
        exit_adj = float(eval_close.iloc[-1])
        exit_raw = float(eval_raw.iloc[-1])
        net_pct = ((exit_adj / entry_adj) * (1.0 - TW_BUY_COST) - 1.0) * 100.0
        if net_pct > 0:
            wins += 1
        trades.append(
            {
                "entry_date": entry_dt.strftime("%Y-%m-%d"),
                "exit_date": eval_close.index[-1].strftime("%Y-%m-%d"),
                "entry_price": round(entry_raw, 2),
                "exit_price": round(exit_raw, 2),
                "return_pct": round(net_pct, 2),
                "holding_days": int((eval_close.index[-1] - entry_dt).days),
                "status": "持有中",
            }
        )

    strat_eq = (1.0 + strat_ret).cumprod()
    strat_dd = (strat_eq / strat_eq.cummax()) - 1.0
    bh_eq = (1.0 + bh_ret).cumprod()
    bh_dd = (bh_eq / bh_eq.cummax()) - 1.0

    strat_metrics = compute_metrics(
        strat_ret,
        bh_ret,
        turnover_events=len(trades),
        win_periods=(wins, len(trades)) if trades else None,
    )
    bh_metrics = compute_metrics(bh_ret, bh_ret, turnover_events=1)

    meta = STOCK_UNIVERSE.get(
        clean_code,
        {
            "code": clean_code,
            "name": df.attrs.get("short_name", clean_code),
            "sector": "上市櫃個股",
            "themes": [],
        },
    )
    latest_signal = "多頭持有中（右側續抱）" if eval_pos.iloc[-1] == 1.0 else "空手觀望（等待突破訊號）"

    return {
        "stock": {
            "code": clean_code,
            "name": meta["name"],
            "sector": meta["sector"],
            "themes": meta.get("themes", []),
            "latest_price": round(float(eval_raw.iloc[-1]), 2),
            "latest_rsi14": round(float(rsi14.iloc[-1]), 1) if pd.notna(rsi14.iloc[-1]) else 50.0,
            "above_20ma": bool(close.iloc[-1] >= ma20.iloc[-1]) if pd.notna(ma20.iloc[-1]) else False,
            "above_60ma": bool(close.iloc[-1] >= ma60.iloc[-1]) if pd.notna(ma60.iloc[-1]) else False,
            "live_signal": latest_signal,
        },
        "strategy_id": strategy_id,
        "period": {
            "start_date": eval_close.index[0].strftime("%Y-%m-%d"),
            "end_date": eval_close.index[-1].strftime("%Y-%m-%d"),
            "trading_days": int(len(eval_close)),
        },
        "strategy_metrics": strat_metrics,
        "buy_hold_metrics": bh_metrics,
        "strategy_curve": _downsample_curve(strat_eq, strat_dd, step_days=10),
        "buy_hold_curve": _downsample_curve(bh_eq, bh_dd, step_days=10),
        "recent_trades": list(reversed(trades[-12:])),
    }
