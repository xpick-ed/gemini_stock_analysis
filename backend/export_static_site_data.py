"""
Export static JSON datasets into `frontend/public/data/` for GitHub Pages deployment.
- Exports `dashboard.json` (full market overview, Gooaye, 58+ analyst insights, TWSE T86, consensus radar, 5-strategy 10Y backtest).
- Exports `stocks/{code}.json` (all 5 strategy 10-year custom backtest curves & trade logs for every stock in the universe),
  so visitors on the shared GitHub Pages link can interactively backtest stocks on mobile with zero backend server!
- Preserves prior TWSE institutional data gracefully if running on a US GitHub Actions runner that TWSE geo-throttles.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict

ROOT_BACKEND = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT_BACKEND))

from app.backtest_engine import run_all_portfolio_backtests, run_single_stock_backtest
from app.data_loader import build_latest_quotes_snapshot, fetch_stock_history, load_universe_histories
from app.main import BACKTEST_FILE, STATE_FILE
from app.scraper import fetch_all_live_intelligence
from app.universe import STOCK_UNIVERSE

PUBLIC_DATA_DIR = ROOT_BACKEND.parent / "frontend" / "public" / "data"
STOCKS_OUT_DIR = PUBLIC_DATA_DIR / "stocks"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--refresh-live", action="store_true", help="Fetch fresh live data from internet")
    args = parser.parse_args()

    PUBLIC_DATA_DIR.mkdir(parents=True, exist_ok=True)
    STOCKS_OUT_DIR.mkdir(parents=True, exist_ok=True)

    # Load previous dashboard.json if present (used as fallback if TWSE blocks US runner IP)
    prev_dash_file = PUBLIC_DATA_DIR / "dashboard.json"
    prev_dash: Dict[str, Any] = {}
    if prev_dash_file.exists():
        try:
            prev_dash = json.loads(prev_dash_file.read_text(encoding="utf-8"))
        except Exception:
            prev_dash = {}

    price_map = load_universe_histories(force_refresh=args.refresh_live)
    quotes = build_latest_quotes_snapshot(price_map)

    if args.refresh_live or not STATE_FILE.exists():
        intel = fetch_all_live_intelligence(latest_quotes=quotes)
    else:
        saved_state = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        intel = saved_state["intelligence"]

    # Fallback TWSE institutional data if empty (e.g. geo-blocked on GitHub Actions US runner)
    if not intel.get("institutional", {}).get("top_investment_trust") and prev_dash.get("institutional"):
        intel["institutional"] = prev_dash["institutional"]
    if not intel.get("market_info", {}).get("taiex_close") and prev_dash.get("market_info"):
        intel["market_info"] = prev_dash["market_info"]

    if args.refresh_live or not BACKTEST_FILE.exists():
        bt = run_all_portfolio_backtests(price_map)
    else:
        bt = json.loads(BACKTEST_FILE.read_text(encoding="utf-8"))

    bellwether_codes = ["0050", "2330", "2317", "2454", "2382", "2308", "3017", "2345", "2603", "1519"]
    bellwethers = [quotes[c] for c in bellwether_codes if c in quotes]

    dashboard_payload = {
        "updated_at": intel["updated_at"],
        "refreshing": False,
        "last_refresh_duration_sec": 0.0,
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

    prev_dash_file.write_text(
        json.dumps(dashboard_payload, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )
    print(f"[OK] Wrote {prev_dash_file} ({prev_dash_file.stat().st_size // 1024} KB)")

    # Export all 5 strategy backtests for every stock in universe so custom backtest tab works statically!
    strategy_ids = [s["id"] for s in bt["strategies"]]
    exported_count = 0
    for code, df in price_map.items():
        if df is None or len(df) < 80:
            continue
        by_strat = {}
        for sid in strategy_ids:
            try:
                by_strat[sid] = run_single_stock_backtest(
                    code=code,
                    strategy_id=sid,
                    years=10,
                    df_override=df,
                )
            except Exception:
                pass
        if by_strat:
            out_file = STOCKS_OUT_DIR / f"{code}.json"
            out_file.write_text(
                json.dumps(by_strat, ensure_ascii=False, separators=(",", ":")),
                encoding="utf-8",
            )
            exported_count += 1

    # Also export top TWSE institutional stocks outside default universe if cached/available
    extra_codes = []
    for row in intel.get("institutional", {}).get("top_investment_trust", [])[:6]:
        if row["code"] not in price_map:
            extra_codes.append(row["code"])
    for code in extra_codes:
        try:
            df_ex = fetch_stock_history(code, force_refresh=False)
            if df_ex is not None and len(df_ex) >= 80:
                by_strat = {}
                for sid in strategy_ids:
                    by_strat[sid] = run_single_stock_backtest(
                        code=code, strategy_id=sid, years=10, df_override=df_ex
                    )
                (STOCKS_OUT_DIR / f"{code}.json").write_text(
                    json.dumps(by_strat, ensure_ascii=False, separators=(",", ":")),
                    encoding="utf-8",
                )
                exported_count += 1
        except Exception:
            pass

    print(f"[OK] Exported precomputed 10-year custom backtest bundles for {exported_count} stocks.")


if __name__ == "__main__":
    main()
