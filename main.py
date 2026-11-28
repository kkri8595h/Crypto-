"""비트코인 자동매매 실행기.

사용법:
  python main.py backtest [--days 365] [--k 0.5]   # 과거 데이터로 전략 검증
  python main.py optimize [--days 365]             # K값별 성과 비교
  python main.py trade                             # 자동매매 실행 (.env의 DRY_RUN 확인!)
  python main.py balance                           # 실계좌 잔고 조회
"""
import argparse
import logging
import sys

import numpy as np

from bot.backtest import backtest, summary
from bot.config import Config
from bot.trader import Trader
from bot.upbit import Upbit


def setup_logging():
    from pathlib import Path
    Path("logs").mkdir(exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        handlers=[logging.StreamHandler(sys.stdout),
                  logging.FileHandler("logs/trader.log", encoding="utf-8")],
    )


def main():
    p = argparse.ArgumentParser(description="업비트 비트코인 자동매매")
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("backtest", "optimize"):
        s = sub.add_parser(name)
        s.add_argument("--days", type=int, default=365)
        s.add_argument("--k", type=float, default=None)
    sub.add_parser("trade")
    sub.add_parser("balance")
    args = p.parse_args()

    setup_logging()
    cfg = Config.load()

    if args.cmd in ("backtest", "optimize"):
        df = Upbit().daily_candles(cfg.market, args.days + cfg.ma_period + 1)
        if args.cmd == "backtest":
            k = args.k if args.k is not None else cfg.k
            res = backtest(df, k, cfg.ma_period, cfg.stop_loss)
            print(f"\n[{cfg.market}] K={k} MA={cfg.ma_period} 손절={cfg.stop_loss*100:.1f}%")
            for key, v in summary(res).items():
                print(f"  {key:<14}: {v}")
        else:
            print(f"\n[{cfg.market}] K값 비교 (MA={cfg.ma_period}, 손절={cfg.stop_loss*100:.1f}%)")
            print(f"  {'K':>4} {'거래':>5} {'승률%':>7} {'수익률%':>9} {'MDD%':>7}")
            for k in np.arange(0.1, 1.0, 0.1):
                s = summary(backtest(df, k, cfg.ma_period, cfg.stop_loss))
                print(f"  {k:4.1f} {s['거래 횟수']:5d} {s['승률(%)']:7.2f} "
                      f"{s['누적 수익률(%)']:9.2f} {s['MDD(%)']:7.2f}")
            print("  ※ 과거에 최적이었던 K가 미래에도 최적이라는 보장은 없습니다(과최적화 주의).")
    elif args.cmd == "balance":
        if not cfg.access_key:
            sys.exit("UPBIT_ACCESS_KEY가 설정되지 않았습니다.")
        for cur, amt in Upbit(cfg.access_key, cfg.secret_key).balances().items():
            print(f"  {cur:<6} {amt}")
    elif args.cmd == "trade":
        if not cfg.dry_run:
            ans = input("⚠️  실거래 모드입니다. 실제 자금으로 주문이 나갑니다. 계속하려면 'yes' 입력: ")
            if ans.strip().lower() != "yes":
                sys.exit("취소했습니다.")
        Trader(cfg).run()


if __name__ == "__main__":
    main()
