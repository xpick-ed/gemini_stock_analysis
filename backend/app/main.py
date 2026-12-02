"""
FastAPI Backend for Taiwan Stock Real-Time Intelligence, Analyst Consensus & 10-Year Strategy Backtesting.

Features:
- Instant API response backed by persistent JSON state (backend/data/latest_state.json)
- Live on-demand refresh (`POST /api/refresh`) for Gooaye, KOLs, TV Analysts, cnyes news, TWSE T86, and quotes
- Background periodic auto-refresh loop (every 30 minutes) so the site stays fresh automatically
- Interactive custom single-stock 10-year strategy backtest (`POST /api/backtest/custom`)
"""

from __future__ import annotations

import asyncio
import json
import os
import threading
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from .backtest_engine import run_all_portfolio_backtests, run_single_stock_backtest
from .data_loader import (
    DATA_DIR,
    build_latest_quotes_snapshot,
    load_universe_histories,
)
from .scraper import fetch_all_live_intelligence
from .universe import STOCK_UNIVERSE

TW_TZ = timezone(timedelta(hours=8))
STATE_FILE = DATA_DIR / "latest_state.json"
BACKTEST_FILE = DATA_DIR / "backtest_10y.json"

_state_lock = threading.Lock()
_app_state: Dict[str, Any] = {
    "intelligence": None,
    "quotes": {},
    "backtest": None,
    "refreshing": False,
    "last_refresh_duration_sec": 0.0,
}


def _load_disk_cache() -> None:
    if STATE_FILE.exists():
        try:
            saved = json.loads(STATE_FILE.read_text(encoding="utf-8"))
            _app_state["intelligence"] = saved.get("intelligence")
            _app_state["quotes"] = saved.get("quotes", {})
        except Exception:
            pass
    if BACKTEST_FILE.exists():
        try:
            _app_state["backtest"] = json.loads(BACKTEST_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass


def perform_sync_refresh(
    force_prices: bool = False,
    recompute_backtest: bool = False,
    gemini_api_key: Optional[str] = None,
) -> Dict[str, Any]:
    """Synchronously refresh live market quotes, analyst feeds, Gooaye RSS, and optionally 10Y backtests."""
    import time as _time

    t0 = _time.time()
    with _state_lock:
        _app_state["refreshing"] = True

    try:
        price_map = load_universe_histories(force_refresh=force_prices)
        quotes = build_latest_quotes_snapshot(price_map)

        api_key = gemini_api_key or os.environ.get("GEMINI_API_KEY")
        intelligence = fetch_all_live_intelligence(
            latest_quotes=quotes,
            gemini_api_key=api_key,
        )

        backtest_data = _app_state.get("backtest")
        if recompute_backtest or backtest_data is None:
            backtest_data = run_all_portfolio_backtests(price_map)
            BACKTEST_FILE.write_text(
                json.dumps(backtest_data, ensure_ascii=False), encoding="utf-8"
            )

        elapsed = round(_time.time() - t0, 2)
        with _state_lock:
            _app_state["quotes"] = quotes
            _app_state["intelligence"] = intelligence
            _app_state["backtest"] = backtest_data
            _app_state["last_refresh_duration_sec"] = elapsed
            _app_state["refreshing"] = False

        STATE_FILE.write_text(
            json.dumps(
                {"intelligence": intelligence, "quotes": quotes},
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        return {
            "status": "ok",
            "updated_at": intelligence["updated_at"],
            "duration_sec": elapsed,
            "analyst_items": intelligence["analysts"]["total_items"],
            "gooaye_episodes": len(intelligence["gooaye"]["episodes"]),
            "consensus_count": len(intelligence["consensus_picks"]),
        }
    except Exception as exc:
        with _state_lock:
            _app_state["refreshing"] = False
        raise exc


async def _periodic_auto_updater() -> None:
    """Background auto-refresh loop every 30 minutes so data stays fresh continuously."""
    while True:
        await asyncio.sleep(1800)
        try:
            await asyncio.to_thread(perform_sync_refresh, False, False, None)
        except Exception:
            pass


@asynccontextmanager
async def lifespan(app: FastAPI):
    _load_disk_cache()
    if _app_state["intelligence"] is None or _app_state["backtest"] is None:
        await asyncio.to_thread(perform_sync_refresh, False, True, None)
    bg_task = asyncio.create_task(_periodic_auto_updater())
    yield
    bg_task.cancel()


app = FastAPI(
    title="台股智庫・頂尖分析師與股癌觀點 × 十年量化策略回測系統",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class RefreshRequest(BaseModel):
    force_prices: bool = False
    recompute_backtest: bool = False
    gemini_api_key: Optional[str] = None


class CustomBacktestRequest(BaseModel):
    code: str = "2330"
    strategy_id: str = "gooaye_momentum"
    years: int = 10


@app.get("/api/health")
def health_check() -> Dict[str, Any]:
    intel = _app_state.get("intelligence") or {}
    return {
        "status": "ok",
        "updated_at": intel.get("updated_at"),
        "refreshing": _app_state.get("refreshing", False),
    }


@app.get("/api/dashboard")
def get_full_dashboard() -> Dict[str, Any]:
    """Single aggregated mobile-friendly payload for instant initial page render."""
    intel = _app_state.get("intelligence")
    bt = _app_state.get("backtest")
    quotes = _app_state.get("quotes", {})

    if intel is None or bt is None:
        perform_sync_refresh(force_prices=False, recompute_backtest=True)
        intel = _app_state["intelligence"]
        bt = _app_state["backtest"]
        quotes = _app_state["quotes"]

    # Attach major bellwether quotes for header ticker strip
    bellwether_codes = ["0050", "2330", "2317", "2454", "2382", "2308", "3017", "2345", "2603", "1519"]
    bellwethers = [quotes[c] for c in bellwether_codes if c in quotes]

    return {
        "updated_at": intel["updated_at"],
        "refreshing": _app_state["refreshing"],
        "last_refresh_duration_sec": _app_state["last_refresh_duration_sec"],
        "market_info": intel["market_info"],
        "bellwethers": bellwethers,
        "hot_themes": intel["hot_themes"],
        "gooaye": intel["gooaye"],
        "analysts": intel["analysts"],
        "institutional": intel["institutional"],
        "consensus_picks": intel["consensus_picks"],
        "backtest": bt,
        "universe": list(STOCK_UNIVERSE.values()),
    }


@app.post("/api/refresh")
async def trigger_live_refresh(req: RefreshRequest) -> Dict[str, Any]:
    """Trigger immediate live scraping of Gooaye, Top Analysts, TWSE Institutional & Stock Quotes."""
    try:
        res = await asyncio.to_thread(
            perform_sync_refresh,
            req.force_prices,
            req.recompute_backtest,
            req.gemini_api_key,
        )
        return res
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"即時更新失敗: {exc}") from exc


@app.post("/api/backtest/custom")
async def run_custom_stock_backtest(req: CustomBacktestRequest) -> Dict[str, Any]:
    """Run an interactive 10-year strategy regression test on any Taiwan stock ticker."""
    try:
        years = max(3, min(10, req.years))
        result = await asyncio.to_thread(
            run_single_stock_backtest, req.code, req.strategy_id, years
        )
        return result
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve)) from ve
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"回測運算錯誤: {exc}") from exc
