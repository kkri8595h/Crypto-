"""주문 실행기: 모의매매(PaperBroker)와 실거래(LiveBroker)를 같은 인터페이스로 제공."""
import time

from .upbit import FEE_RATE, MIN_ORDER_KRW, Upbit


class PaperBroker:
    def __init__(self, client: Upbit, market: str, krw: float, coin: float = 0.0):
        self.client, self.market = client, market
        self._krw, self._coin = krw, coin

    def krw(self) -> float:
        return self._krw

    def coin(self) -> float:
        return self._coin

    def buy(self, krw: float) -> float:
        """체결 가격을 반환."""
        price = self.client.price(self.market)
        self._krw -= krw
        self._coin += krw * (1 - FEE_RATE) / price
        return price

    def sell_all(self) -> float:
        price = self.client.price(self.market)
        self._krw += self._coin * price * (1 - FEE_RATE)
        self._coin = 0.0
        return price


class LiveBroker:
    def __init__(self, client: Upbit, market: str):
        self.client, self.market = client, market
        self.currency = market.split("-")[1]

    def krw(self) -> float:
        return self.client.balances().get("KRW", 0.0)

    def coin(self) -> float:
        return self.client.balances().get(self.currency, 0.0)

    def buy(self, krw: float) -> float:
        if krw < MIN_ORDER_KRW:
            raise ValueError(f"최소 주문 금액({MIN_ORDER_KRW}원) 미만: {krw:.0f}원")
        self.client.buy_market(self.market, krw)
        time.sleep(1)
        return self.client.price(self.market)

    def sell_all(self) -> float:
        volume = self.coin()
        price = self.client.price(self.market)
        if volume * price < MIN_ORDER_KRW:
            return price  # 팔 수 있는 수량이 없음
        self.client.sell_market(self.market, volume)
        time.sleep(1)
        return price
