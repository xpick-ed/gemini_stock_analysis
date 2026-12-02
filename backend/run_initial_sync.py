"""
Initial live data sync & 10-Year Strategy Regression Backtest Runner.
Populates backend/data/ cache and prints a quantitative verification report.
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from app.main import BACKTEST_FILE, STATE_FILE, perform_sync_refresh
from app.backtest_engine import run_single_stock_backtest


def main() -> None:
    print(">>> Starting live intelligence sync & 10-year historical backtest...")
    summary = perform_sync_refresh(force_prices=False, recompute_backtest=True)
    print("Sync summary:", json.dumps(summary, ensure_ascii=False, indent=2))

    bt = json.loads(BACKTEST_FILE.read_text(encoding="utf-8"))
    state = json.loads(STATE_FILE.read_text(encoding="utf-8"))
    intel = state["intelligence"]

    print(f"\n=== 10-Year Backtest Period: {bt['period']['start_date']} ~ {bt['period']['end_date']} "
          f"(Universe: {bt['period']['universe_count']} stocks, {bt['period']['trading_days']} trading days) ===")

    bm = bt["benchmark"]["metrics"]
    print(
        f"[Benchmark] 0050.TW: Total={bm['total_return_pct']}% | CAGR={bm['cagr_pct']}% | "
        f"Sharpe={bm['sharpe_ratio']} | MaxDD={bm['max_drawdown_pct']}%"
    )
    for s in bt["strategies"]:
        m = s["metrics"]
        print(
            f"[{s['short_name']}] Total={m['total_return_pct']}% | CAGR={m['cagr_pct']}% | "
            f"Sharpe={m['sharpe_ratio']} | Sortino={m['sortino_ratio']} | MaxDD={m['max_drawdown_pct']}% | "
            f"Alpha={m['alpha_pct']}% | Beta={m['beta']} | WinRate={m['monthly_win_rate_pct']}%"
        )

    print(f"\n=== Gooaye Latest Episode ===")
    if intel["gooaye"]["episodes"]:
        ep0 = intel["gooaye"]["episodes"][0]
        print(f"Title: {ep0['title']} ({ep0['published_at']}) | Themes: {ep0['themes']}")

    print(f"\n=== Top 5 Consensus Surging Picks ===")
    for p in intel["consensus_picks"][:5]:
        print(
            f"  {p['code']} {p['name']} | Score={p['consensus_score']} | Price={p['latest_price']} | "
            f"Trust={p['trust_net_lots']} lots | Foreign={p['foreign_net_lots']} lots | {p['catalysts']}"
        )

    # Verify custom single-stock backtest on 2330
    custom = run_single_stock_backtest("2330", "gooaye_momentum", 10)
    print(
        f"\n=== Custom Single-Stock Test (2330 台積電) ===\n"
        f"  Strat CAGR={custom['strategy_metrics']['cagr_pct']}% (MaxDD={custom['strategy_metrics']['max_drawdown_pct']}%) "
        f"vs B&H CAGR={custom['buy_hold_metrics']['cagr_pct']}% (MaxDD={custom['buy_hold_metrics']['max_drawdown_pct']}%) | "
        f"Live Signal: {custom['stock']['live_signal']}"
    )


if __name__ == "__main__":
    main()
