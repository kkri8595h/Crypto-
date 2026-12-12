"""실시간 자동매매 루프."""
import json
import logging
import time
from datetime import datetime, timezone
from pathlib import Path

from . import journal, strategy
from .broker import LiveBroker, PaperBroker
from .config import Config
from .kraken import Kraken, KrakenError

STATE_FILE = Path("state.json")
log = logging.getLogger("trader")


def trading_day(now: datetime) -> str:
    """크라켄 일봉은 UTC 00:00에 시작 (미 동부 19:00 EST / 20:00 EDT)."""
    return now.astimezone(timezone.utc).strftime("%Y-%m-%d")


def in_sell_window(now: datetime) -> bool:
    """일봉 마감 직전(UTC 23:58~24:00)에 보유분 청산."""
    utc = now.astimezone(timezone.utc)
    return utc.hour == 23 and utc.minute >= 58


class Trader:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.client = Kraken(cfg.api_key, cfg.api_secret)
        self.state = self._load_state()
        if cfg.dry_run:
            self.broker = PaperBroker(self.client, cfg.pair, cfg.fee,
                                      self.state.get("paper_cash", cfg.paper_cash),
                                      self.state.get("paper_coin", 0.0))
        else:
            self.broker = LiveBroker(self.client, cfg.pair, cfg.fee)
        self._candles_day, self._df = None, None
        self._mode = "paper" if cfg.dry_run else "live"

    # ---------- 상태 저장 ----------
    def _load_state(self) -> dict:
        if STATE_FILE.exists():
            return json.loads(STATE_FILE.read_text())
        return {"holding": False, "entry_price": 0.0, "traded_day": None}

    def _save_state(self):
        if isinstance(self.broker, PaperBroker):
            self.state["paper_cash"] = self.broker.cash()
            self.state["paper_coin"] = self.broker.coin()
        STATE_FILE.write_text(json.dumps(self.state, indent=2, ensure_ascii=False))

    # ---------- 매매 ----------
    def _candles(self, day: str):
        if self._candles_day != day:  # 거래일마다 한 번만 일봉 조회
            self._df = self.client.daily_candles(self.cfg.pair, max(self.cfg.ma_period, 1) + 2)
            self._candles_day = day
            ma = strategy.moving_average(self._df, self.cfg.ma_period) if self.cfg.ma_period > 0 else 0
            log.info("[%s] 오늘 목표가 %.1f | %d일 이동평균 %.1f",
                     day, strategy.target_price(self._df, self.cfg.k), self.cfg.ma_period, ma)
        return self._df

    def _buy(self, price_hint: float, day: str):
        amount = self.broker.cash() * self.cfg.invest_ratio
        try:
            fill = self.broker.buy(amount)
        except ValueError as e:
            log.warning("매수 생략: %s", e)
            self.state["traded_day"] = day
            return
        self.state.update(holding=True, entry_price=fill, traded_day=day)
        journal.add("BUY", self._mode, usd=amount, price=fill, btc=self.broker.coin(),
                    note=f"목표가 {price_hint:.1f} 돌파")
        log.info("매수 $%.2f어치 @ %.1f (목표가 %.1f)", amount, fill, price_hint)

    def _sell(self, reason: str):
        entry = self.state["entry_price"]
        btc = self.broker.coin()
        fill = self.broker.sell_all()
        pnl = (fill / entry - 1) * 100 if entry else 0
        self.state.update(holding=False, entry_price=0.0)
        journal.add("SELL", self._mode, usd=btc * fill, price=fill, btc=btc, pnl_pct=pnl, note=reason)
        log.info("매도(%s) @ %.1f  수익률 %.2f%% (수수료 제외)", reason, fill, pnl)

    def step(self, now: datetime):
        day = trading_day(now)
        price = self.client.price(self.cfg.pair)

        if self.state["holding"]:
            if in_sell_window(now):
                self._sell("일봉 마감")
            elif self.cfg.stop_loss > 0 and price <= self.state["entry_price"] * (1 - self.cfg.stop_loss):
                self._sell("손절")
        elif self.state.get("traded_day") != day and not in_sell_window(now):
            df = self._candles(day)
            target = strategy.target_price(df, self.cfg.k)
            if strategy.should_buy(price, df, self.cfg.k, self.cfg.ma_period):
                self._buy(target, day)
            else:
                log.debug("현재가 %.1f / 목표가 %.1f", price, target)
        self._save_state()

    def run(self):
        mode = "모의매매" if self.cfg.dry_run else "⚠️ 실거래"
        log.info("자동매매 시작 [%s] %s K=%.2f MA=%d 투자비율=%.0f%% 손절=%.1f%%",
                 mode, self.cfg.pair, self.cfg.k, self.cfg.ma_period,
                 self.cfg.invest_ratio * 100, self.cfg.stop_loss * 100)
        last_report = 0.0
        while True:
            try:
                self.step(datetime.now(timezone.utc))
                if time.time() - last_report > 600:  # 10분마다 상태 출력
                    price = self.client.price(self.cfg.pair)
                    total = self.broker.cash() + self.broker.coin() * price
                    log.info("현재가 %.1f | 보유 %s | 평가금액 $%.2f",
                             price, "Y" if self.state["holding"] else "N", total)
                    last_report = time.time()
            except KrakenError as e:
                log.error("API 오류: %s", e)
            except Exception:
                log.exception("예상치 못한 오류")
            time.sleep(self.cfg.poll_seconds)
