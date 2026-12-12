"""비트코인 자동매매 실행기 (크라켄).

사용법:
  python main.py backtest [--days 365] [--k 0.5]   # 과거 데이터로 전략 검증 (최대 약 720일)
  python main.py optimize [--days 365]             # K값별 성과 비교
  python main.py trade                             # 자동매매 실행 (.env의 DRY_RUN 확인!)
  python main.py balance                           # 실계좌 잔고 조회
  python main.py journal withdraw 1000 --note "메모"   # 입출금 기록 (deposit / withdraw)
  python main.py journal show                      # 매매 일지 보기
  python main.py check                             # 키 권한·최소 주문 검증 (주문은 안 나감)
"""
import argparse
import logging
import sys

import numpy as np

from bot import journal
from bot.backtest import backtest, summary
from bot.config import Config
from bot.trader import Trader
from bot.kraken import MAX_OHLC, Kraken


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
    p = argparse.ArgumentParser(description="크라켄 비트코인 자동매매")
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("backtest", "optimize"):
        s = sub.add_parser(name)
        s.add_argument("--days", type=int, default=365)
        s.add_argument("--k", type=float, default=None)
    sub.add_parser("trade")
    sub.add_parser("balance")
    sub.add_parser("check")
    j = sub.add_parser("journal", help="매매 일지 보기 / 입출금 기록")
    j.add_argument("action", choices=["show", "deposit", "withdraw"])
    j.add_argument("amount", type=float, nargs="?", help="USD 금액")
    j.add_argument("--note", default="")
    args = p.parse_args()

    if args.cmd == "journal":
        if args.action == "show":
            rows = journal.read()
            if not rows:
                print("일지가 비어 있습니다.")
            for r in rows:
                print(f"{r['time_utc']}  {r['type']:<10} {r['mode']:<6} ${float(r['usd']):>10,.2f}  "
                      f"{('@ ' + r['price']) if r['price'] else '':<12} "
                      f"{(r['pnl_pct'] + '%') if r['pnl_pct'] else '':<8} {r['note']}")
            return
        if not args.amount or args.amount <= 0:
            sys.exit("금액을 입력하세요. 예: python main.py journal withdraw 1000")
        r = journal.add("DEPOSIT" if args.action == "deposit" else "WITHDRAWAL", "manual",
                        usd=args.amount, note=args.note)
        print("기록했습니다:", r)
        return

    setup_logging()
    cfg = Config.load()

    if args.cmd in ("backtest", "optimize"):
        need = args.days + cfg.ma_period + 2
        if need > MAX_OHLC:
            print(f"※ 크라켄은 일봉을 최근 {MAX_OHLC}개까지만 제공하므로 그 범위로 백테스트합니다.")
        df = Kraken().daily_candles(cfg.pair, need).iloc[:-1]  # 진행 중인 오늘 캔들 제외
        if args.cmd == "backtest":
            k = args.k if args.k is not None else cfg.k
            res = backtest(df, k, cfg.ma_period, cfg.stop_loss, cfg.fee)
            print(f"\n[{cfg.pair}] K={k} MA={cfg.ma_period} 손절={cfg.stop_loss*100:.1f}% 수수료={cfg.fee*100:.2f}%")
            for key, v in summary(res).items():
                print(f"  {key:<14}: {v}")
        else:
            print(f"\n[{cfg.pair}] K값 비교 (MA={cfg.ma_period}, 손절={cfg.stop_loss*100:.1f}%)")
            print(f"  {'K':>4} {'거래':>5} {'승률%':>7} {'수익률%':>9} {'MDD%':>7}")
            for k in np.arange(0.1, 1.0, 0.1):
                s = summary(backtest(df, k, cfg.ma_period, cfg.stop_loss, cfg.fee))
                print(f"  {k:4.1f} {s['거래 횟수']:5d} {s['승률(%)']:7.2f} "
                      f"{s['누적 수익률(%)']:9.2f} {s['MDD(%)']:7.2f}")
            print("  ※ 과거에 최적이었던 K가 미래에도 최적이라는 보장은 없습니다(과최적화 주의).")
    elif args.cmd in ("balance", "check"):
        if not (cfg.api_key and cfg.api_secret):
            sys.exit("KRAKEN_API_KEY / KRAKEN_API_SECRET이 설정되지 않았습니다.")
        client = Kraken(cfg.api_key, cfg.api_secret)
        for cur, amt in client.balances().items():
            if amt:
                print(f"  {cur:<8} {amt}")
        if args.cmd == "check":
            info = client.pair_info(cfg.pair)
            price = client.price(cfg.pair)
            print(f"\n  {cfg.pair} 현재가 {price}, 최소 주문 {info['ordermin']} BTC / ${info['costmin']}")
            vol = max(info["ordermin"], info["costmin"] / price) * 1.1
            client.market_order(cfg.pair, "buy", vol, validate=True)
            print("  ✅ 주문 권한 확인 완료 (validate 모드라 실제 주문은 나가지 않았습니다)")
    elif args.cmd == "trade":
        if not cfg.dry_run:
            ans = input("⚠️  실거래 모드입니다. 실제 자금으로 주문이 나갑니다. 계속하려면 'yes' 입력: ")
            if ans.strip().lower() != "yes":
                sys.exit("취소했습니다.")
        Trader(cfg).run()


if __name__ == "__main__":
    main()
