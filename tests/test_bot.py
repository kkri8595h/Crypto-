from datetime import datetime, timezone

import pandas as pd
import pytest

from bot import strategy, trader as trader_mod
from bot.backtest import backtest, summary
from bot.config import Config
from bot.kraken import Kraken, sign
from bot.trader import Trader, in_sell_window, trading_day

UTC = timezone.utc


def candles():
    return pd.DataFrame({
        "date": pd.date_range("2026-01-01", periods=7, tz="UTC"),
        "open":  [100, 102, 104, 106, 108, 110, 112],
        "high":  [105, 107, 109, 111, 113, 115, 117],
        "low":   [95, 97, 99, 101, 103, 105, 107],
        "close": [102, 104, 106, 108, 110, 112, 115],
        "volume": [1] * 7,
    })


def test_kraken_signature_matches_docs_example():
    # 크라켄 공식 문서의 서명 예제
    secret = "kQH5HW/8p1uGOVjbgWA7FunAmGO8lsSUXNsu3eow76sz84Q18fWxnyRzBHCd3pd5nE9qa99HAZtuZuj6F1huXg=="
    data = {"nonce": "1616492376594", "ordertype": "limit", "pair": "XBTUSD",
            "price": 37500, "type": "buy", "volume": 1.25}
    assert sign("/0/private/AddOrder", data, secret) == \
        "4/dpxb3iT4tp/ZCVEwSnEsLxx0bqyhLpdfOpc6fn7OR8+UClSV5n9E6aSS8MPtnRfp32bAb0nmbRn6H8ndwLUQ=="


def test_round_volume_truncates_to_lot_decimals():
    k = Kraken()
    k._pair_info["XBTUSD"] = {"lot_decimals": 8}
    assert k.round_volume("XBTUSD", 0.123456789) == "0.12345678"


def test_daily_candles_parses_ohlc(monkeypatch):
    k = Kraken()
    rows = [[1767225600 + i * 86400, "100", "110", "90", "105", "101", "3.5", 10] for i in range(3)]
    monkeypatch.setattr(k, "_request", lambda *a, **kw: {"XXBTZUSD": rows, "last": 0})
    df = k.daily_candles("XBTUSD", 2)
    assert len(df) == 2 and df["close"].iloc[-1] == 105.0
    assert str(df["date"].iloc[0].tz) == "UTC"


def test_target_price():
    # 오늘 시가 112 + 전일 범위(115-105=10) * 0.5
    assert strategy.target_price(candles(), 0.5) == 117


def test_should_buy_with_ma_filter():
    df = candles()
    assert strategy.should_buy(118, df, 0.5, 5)
    assert not strategy.should_buy(116, df, 0.5, 5)      # 목표가 미달
    assert strategy.should_buy(118, df, 0.5, 0)          # MA 필터 끔


def test_backtest_runs():
    s = summary(backtest(candles(), k=0.5, ma_period=3))
    assert s["거래 횟수"] >= 0 and "MDD(%)" in s


def test_trading_day_rolls_at_utc_midnight():
    assert trading_day(datetime(2026, 3, 1, 23, 59, tzinfo=UTC)) == "2026-03-01"
    assert trading_day(datetime(2026, 3, 2, 0, 0, tzinfo=UTC)) == "2026-03-02"
    assert in_sell_window(datetime(2026, 3, 1, 23, 58, tzinfo=UTC))
    assert not in_sell_window(datetime(2026, 3, 1, 23, 57, tzinfo=UTC))


class FakeClient:
    def __init__(self):
        self.p = 110.0

    def price(self, pair):
        return self.p

    def daily_candles(self, pair, count):
        return candles()


@pytest.fixture
def bot(tmp_path, monkeypatch):
    monkeypatch.setattr(trader_mod, "STATE_FILE", tmp_path / "state.json")
    from bot import journal
    monkeypatch.setattr(journal, "JOURNAL_FILE", tmp_path / "journal.csv")
    cfg = Config("", "", True, "XBTUSD", 0.5, 5, 0.5, 0.03, 1, 1000, 0.004)
    t = Trader(cfg)
    t.client = t.broker.client = FakeClient()
    return t


def test_trader_buy_then_close(bot):
    now = datetime(2026, 3, 2, 12, 0, tzinfo=UTC)
    bot.step(now)
    assert not bot.state["holding"]            # 110 < 목표가 117
    bot.client.p = 118
    bot.step(now)
    assert bot.state["holding"] and bot.broker.cash() == 500
    bot.client.p = 125
    bot.step(datetime(2026, 3, 2, 23, 58, tzinfo=UTC))   # 마감 직전 청산
    assert not bot.state["holding"] and bot.broker.coin() == 0
    assert bot.broker.cash() > 1000


def test_trader_stop_loss_no_rebuy_same_day(bot):
    now = datetime(2026, 3, 2, 12, 0, tzinfo=UTC)
    bot.client.p = 118
    bot.step(now)
    bot.client.p = 114                          # -3.4%
    bot.step(now)
    assert not bot.state["holding"]
    bot.client.p = 118
    bot.step(now)
    assert not bot.state["holding"]            # 같은 거래일 재진입 금지


def test_journal_records_trades_and_withdrawal(bot, tmp_path, monkeypatch):
    from bot import journal
    now = datetime(2026, 3, 2, 12, 0, tzinfo=UTC)
    bot.client.p = 118
    bot.step(now)
    bot.client.p = 125
    bot.step(datetime(2026, 3, 2, 23, 58, tzinfo=UTC))
    journal.add("WITHDRAWAL", "manual", usd=1000, note="크라켄 출금")
    rows = journal.read()
    assert [r["type"] for r in rows] == ["BUY", "SELL", "WITHDRAWAL"]
    assert float(rows[1]["pnl_pct"]) > 0 and rows[2]["usd"] == "1000.00"
