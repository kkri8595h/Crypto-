"""실시간 자동매매 루프."""
import json
import logging
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import strategy
from .broker import LiveBroker, PaperBroker
from .config import Config
from .upbit import MIN_ORDER_KRW, Upbit, UpbitError

KST = timezone(timedelta(hours=9))
STATE_FILE = Path("state.json")
log = logging.getLogger("trader")


def trading_day(now: datetime) -> str:
    """업비트 일봉은 09:00 KST에 시작하므로 9시간을 빼서 '거래일'을 구함."""
    return (now - timedelta(hours=9)).strftime("%Y-%m-%d")


def in_sell_window(now: datetime) -> bool:
    """일봉 마감 직전(08:58~09:00)에 보유분 청산."""
    return now.hour == 8 and now.minute >= 58


class Trader:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.client = Upbit(cfg.access_key, cfg.secret_key)
        self.state = self._load_state()
        if cfg.dry_run:
            self.broker = PaperBroker(self.client, cfg.market,
                                      self.state.get("paper_krw", cfg.paper_krw),
                                      self.state.get("paper_coin", 0.0))
        else:
            self.broker = LiveBroker(self.client, cfg.market)
        self._candles_day, self._df = None, None

    # ---------- 상태 저장 ----------
    def _load_state(self) -> dict:
        if STATE_FILE.exists():
            return json.loads(STATE_FILE.read_text())
        return {"holding": False, "entry_price": 0.0, "traded_day": None}

    def _save_state(self):
        if isinstance(self.broker, PaperBroker):
            self.state["paper_krw"] = self.broker.krw()
            self.state["paper_coin"] = self.broker.coin()
        STATE_FILE.write_text(json.dumps(self.state, indent=2, ensure_ascii=False))

    # ---------- 매매 ----------
    def _candles(self, day: str):
        if self._candles_day != day:  # 거래일마다 한 번만 일봉 조회
            self._df = self.client.daily_candles(self.cfg.market, max(self.cfg.ma_period, 1) + 2)
            self._candles_day = day
        return self._df

    def _buy(self, price_hint: float, day: str):
        krw = self.broker.krw() * self.cfg.invest_ratio
        if krw < MIN_ORDER_KRW:
            log.warning("원화 잔고 부족으로 매수 생략 (주문 가능 %.0f원)", krw)
            self.state["traded_day"] = day
            return
        fill = self.broker.buy(krw)
        self.state.update(holding=True, entry_price=fill, traded_day=day)
        log.info("매수 %.0f원어치 @ %.0f (목표가 돌파 시점 %.0f)", krw, fill, price_hint)

    def _sell(self, reason: str):
        entry = self.state["entry_price"]
        fill = self.broker.sell_all()
        pnl = (fill / entry - 1) * 100 if entry else 0
        self.state.update(holding=False, entry_price=0.0)
        log.info("매도(%s) @ %.0f  수익률 %.2f%%", reason, fill, pnl)

    def step(self, now: datetime):
        day = trading_day(now)
        price = self.client.price(self.cfg.market)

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
                log.debug("현재가 %.0f / 목표가 %.0f", price, target)
        self._save_state()

    def run(self):
        mode = "모의매매" if self.cfg.dry_run else "⚠️ 실거래"
        log.info("자동매매 시작 [%s] %s K=%.2f MA=%d 투자비율=%.0f%% 손절=%.1f%%",
                 mode, self.cfg.market, self.cfg.k, self.cfg.ma_period,
                 self.cfg.invest_ratio * 100, self.cfg.stop_loss * 100)
        last_report = 0.0
        while True:
            try:
                self.step(datetime.now(KST))
                if time.time() - last_report > 600:  # 10분마다 상태 출력
                    price = self.client.price(self.cfg.market)
                    total = self.broker.krw() + self.broker.coin() * price
                    log.info("현재가 %.0f | 보유 %s | 평가금액 %.0f원",
                             price, "Y" if self.state["holding"] else "N", total)
                    last_report = time.time()
            except UpbitError as e:
                log.error("API 오류: %s", e)
            except Exception:
                log.exception("예상치 못한 오류")
            time.sleep(self.cfg.poll_seconds)
