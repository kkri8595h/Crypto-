from datetime import datetime

import pandas as pd
import pytest

from bot import strategy, trader as trader_mod
from bot.backtest import backtest, summary
from bot.config import Config
from bot.trader import KST, Trader, trading_day


def candles():
    return pd.DataFrame({
        "date": pd.date_range("2026-01-01", periods=7),
        "open":  [100, 102, 104, 106, 108, 110, 112],
        "high":  [105, 107, 109, 111, 113, 115, 117],
        "low":   [95, 97, 99, 101, 103, 105, 107],
        "close": [102, 104, 106, 108, 110, 112, 115],
        "volume": [1] * 7,
    })


def test_target_price():
    # 오늘 시가 112 + 전일 범위(115-105=10) * 0.5
    assert strategy.target_price(candles(), 0.5) == 117


def test_should_buy_with_ma_filter():
    df = candles()
    assert strategy.should_buy(118, df, 0.5, 5)
    assert not strategy.should_buy(116, df, 0.5, 5)      # 목표가 미달
    assert strategy.should_buy(118, df, 0.5, 0)            # MA 필터 끔


def test_backtest_runs():
    res = backtest(candles(), k=0.5, ma_period=3)
    s = summary(res)
    assert s["거래 횟수"] >= 0 and "MDD(%)" in s


def test_trading_day_rolls_at_9am():
    assert trading_day(datetime(2026, 3, 2, 8, 59, tzinfo=KST)) == "2026-03-01"
    assert trading_day(datetime(2026, 3, 2, 9, 0, tzinfo=KST)) == "2026-03-02"


class FakeClient:
    def __init__(self):
        self.p = 110.0

    def price(self, market):
        return self.p

    def daily_candles(self, market, count):
        return candles()


@pytest.fixture
def bot(tmp_path, monkeypatch):
    monkeypatch.setattr(trader_mod, "STATE_FILE", tmp_path / "state.json")
    cfg = Config("", "", True, "KRW-BTC", 0.5, 5, 0.5, 0.03, 1, 1_000_000)
    t = Trader(cfg)
    t.client = t.broker.client = FakeClient()
    return t


def test_trader_buy_then_close(bot):
    now = datetime(2026, 3, 2, 12, 0, tzinfo=KST)
    bot.step(now)
    assert not bot.state["holding"]            # 110 < 목표가 117
    bot.client.p = 118
    bot.step(now)
    assert bot.state["holding"] and bot.broker.krw() == 500_000
    bot.client.p = 120
    bot.step(datetime(2026, 3, 3, 8, 58, tzinfo=KST))   # 마감 직전 청산
    assert not bot.state["holding"] and bot.broker.coin() == 0
    assert bot.broker.krw() > 1_000_000


def test_trader_stop_loss_no_rebuy_same_day(bot):
    now = datetime(2026, 3, 2, 12, 0, tzinfo=KST)
    bot.client.p = 118
    bot.step(now)
    bot.client.p = 114                          # -3.4%
    bot.step(now)
    assert not bot.state["holding"]
    bot.client.p = 118
    bot.step(now)
    assert not bot.state["holding"]            # 같은 거래일 재진입 금지
