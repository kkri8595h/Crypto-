"""변동성 돌파 전략 (Larry Williams).

목표가 = 당일 시가 + (전일 고가 - 전일 저가) * K
현재가가 목표가를 넘으면 매수하고, 다음 일봉 시작(업비트 기준 09:00 KST) 직전에 매도.
선택적으로 '현재가 > N일 이동평균' 상승장 필터를 적용.
"""
import pandas as pd


def target_price(df: pd.DataFrame, k: float) -> float:
    """df: 과거→최근 순 일봉, 마지막 행이 오늘(진행 중) 캔들."""
    prev, today = df.iloc[-2], df.iloc[-1]
    return today["open"] + (prev["high"] - prev["low"]) * k


def moving_average(df: pd.DataFrame, period: int) -> float:
    """오늘을 제외한 직전 period일 종가 평균."""
    return df["close"].iloc[-period - 1:-1].mean()


def should_buy(price: float, df: pd.DataFrame, k: float, ma_period: int) -> bool:
    if price < target_price(df, k):
        return False
    if ma_period > 0 and price < moving_average(df, ma_period):
        return False
    return True
