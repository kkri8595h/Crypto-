"""주문 실행기: 모의매매(PaperBroker)와 실거래(LiveBroker)를 같은 인터페이스로 제공."""
import time

from .kraken import Kraken


class PaperBroker:
    def __init__(self, client: Kraken, pair: str, fee: float, cash: float, coin: float = 0.0):
        self.client, self.pair, self.fee = client, pair, fee
        self._cash, self._coin = cash, coin

    def cash(self) -> float:
        return self._cash

    def coin(self) -> float:
        return self._coin

    def buy(self, amount: float) -> float:
        """amount(USD)만큼 시장가 매수하고 체결 가격을 반환."""
        if amount < 1:
            raise ValueError(f"주문 금액이 너무 작습니다: ${amount:.2f}")
        price = self.client.price(self.pair)
        self._cash -= amount
        self._coin += amount * (1 - self.fee) / price
        return price

    def sell_all(self) -> float:
        price = self.client.price(self.pair)
        self._cash += self._coin * price * (1 - self.fee)
        self._coin = 0.0
        return price


class LiveBroker:
    def __init__(self, client: Kraken, pair: str, fee: float):
        self.client, self.pair, self.fee = client, pair, fee
        info = client.pair_info(pair)
        self.base, self.quote = info["base"], info["quote"]
        self.ordermin, self.costmin = info["ordermin"], info["costmin"]

    def cash(self) -> float:
        return self.client.balances().get(self.quote, 0.0)

    def coin(self) -> float:
        return self.client.balances().get(self.base, 0.0)

    def buy(self, amount: float) -> float:
        price = self.client.price(self.pair)
        # 수수료는 quote(USD)에서 추가로 빠지므로 그만큼 여유를 두고 수량을 계산
        volume = amount / price / (1 + self.fee) * 0.998
        if volume < self.ordermin or volume * price < self.costmin:
            raise ValueError(f"최소 주문 미달: {volume:.8f} BTC (최소 {self.ordermin}), ${volume*price:.2f}")
        self.client.market_order(self.pair, "buy", volume)
        time.sleep(1)
        return self.client.price(self.pair)

    def sell_all(self) -> float:
        volume = self.coin()
        price = self.client.price(self.pair)
        if volume < self.ordermin:
            return price  # 팔 수 있는 수량이 없음
        self.client.market_order(self.pair, "sell", volume)
        time.sleep(1)
        return price
