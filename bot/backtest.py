"""일봉 기반 변동성 돌파 백테스트."""
import pandas as pd

from .upbit import FEE_RATE


def backtest(df: pd.DataFrame, k: float = 0.5, ma_period: int = 5,
             stop_loss: float = 0.0, fee: float = FEE_RATE) -> pd.DataFrame:
    """각 일봉에 대해 당일 수익률(ror)과 누적 수익률(hpr)을 계산.

    가정: 목표가에 체결, 당일 종가(=다음날 시가 부근)에 청산.
    손절: 당일 저가가 손절가 이하이면 손절가에 청산(보수적 가정).
    """
    d = df.copy()
    d["range"] = (d["high"] - d["low"]).shift(1)
    d["target"] = d["open"] + d["range"] * k
    d["ma"] = d["close"].rolling(ma_period).mean().shift(1) if ma_period > 0 else 0
    d["entry"] = (d["high"] >= d["target"]) & (d["target"] >= d["ma"])

    exit_price = d["close"].copy()
    if stop_loss > 0:
        stop = d["target"] * (1 - stop_loss)
        exit_price = exit_price.where(d["low"] > stop, stop)

    gross = exit_price / d["target"]
    d["ror"] = gross.where(d["entry"], 1.0) * ((1 - fee) ** 2)
    d.loc[~d["entry"], "ror"] = 1.0
    d["hpr"] = d["ror"].cumprod()
    d["dd"] = (d["hpr"].cummax() - d["hpr"]) / d["hpr"].cummax() * 100
    return d.dropna(subset=["range"]).reset_index(drop=True)


def summary(result: pd.DataFrame) -> dict:
    trades = result[result["entry"]]
    buy_hold = result["close"].iloc[-1] / result["open"].iloc[0]
    return {
        "기간": f"{result['date'].iloc[0]:%Y-%m-%d} ~ {result['date'].iloc[-1]:%Y-%m-%d}",
        "거래 횟수": len(trades),
        "승률(%)": round((trades["ror"] > 1).mean() * 100, 2) if len(trades) else 0,
        "누적 수익률(%)": round((result["hpr"].iloc[-1] - 1) * 100, 2),
        "MDD(%)": round(result["dd"].max(), 2),
        "단순 보유 수익률(%)": round((buy_hold - 1) * 100, 2),
    }
