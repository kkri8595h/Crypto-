"""업비트 REST API 최소 클라이언트."""
import hashlib
import time
import uuid
from urllib.parse import urlencode

import jwt
import pandas as pd
import requests

BASE_URL = "https://api.upbit.com"
MIN_ORDER_KRW = 5000
FEE_RATE = 0.0005  # 업비트 KRW 마켓 기본 수수료 0.05%


class UpbitError(RuntimeError):
    pass


class Upbit:
    def __init__(self, access_key: str = "", secret_key: str = "", timeout: float = 10):
        self.access_key = access_key
        self.secret_key = secret_key
        self.timeout = timeout
        self.session = requests.Session()

    # ---------- 내부 ----------
    def _headers(self, params: dict | None = None) -> dict:
        payload = {"access_key": self.access_key, "nonce": str(uuid.uuid4())}
        if params:
            query = urlencode(params).encode()
            payload["query_hash"] = hashlib.sha512(query).hexdigest()
            payload["query_hash_alg"] = "SHA512"
        token = jwt.encode(payload, self.secret_key, algorithm="HS256")
        return {"Authorization": f"Bearer {token}"}

    def _request(self, method: str, path: str, params: dict | None = None, auth: bool = False, retries: int = 3):
        url = BASE_URL + path
        for attempt in range(retries):
            headers = self._headers(params) if auth else {}
            try:
                if method == "GET":
                    r = self.session.get(url, params=params, headers=headers, timeout=self.timeout)
                else:
                    r = self.session.request(method, url, json=params, headers=headers, timeout=self.timeout)
            except requests.RequestException as e:
                if attempt == retries - 1:
                    raise UpbitError(f"네트워크 오류: {e}") from e
                time.sleep(1 + attempt)
                continue
            if r.status_code == 429:  # 요청 수 제한
                time.sleep(1 + attempt)
                continue
            if r.status_code >= 400:
                raise UpbitError(f"{r.status_code} {r.text}")
            return r.json()
        raise UpbitError("요청 재시도 횟수 초과")

    # ---------- 시세 (인증 불필요) ----------
    def price(self, market: str) -> float:
        return float(self._request("GET", "/v1/ticker", {"markets": market})[0]["trade_price"])

    def daily_candles(self, market: str, count: int = 200) -> pd.DataFrame:
        """일봉을 과거→최근 순으로 반환. 200개 초과 시 페이지를 넘겨 가져옴."""
        rows, to = [], None
        while len(rows) < count:
            params = {"market": market, "count": min(200, count - len(rows))}
            if to:
                params["to"] = to
            batch = self._request("GET", "/v1/candles/days", params)
            if not batch:
                break
            rows.extend(batch)
            to = batch[-1]["candle_date_time_utc"].replace("T", " ")
            time.sleep(0.12)
        df = pd.DataFrame(rows).rename(columns={
            "opening_price": "open", "high_price": "high",
            "low_price": "low", "trade_price": "close",
            "candle_acc_trade_volume": "volume",
        })
        df["date"] = pd.to_datetime(df["candle_date_time_kst"])
        df = df[["date", "open", "high", "low", "close", "volume"]]
        return df.drop_duplicates("date").sort_values("date").reset_index(drop=True)

    # ---------- 계좌 / 주문 (인증 필요) ----------
    def balances(self) -> dict[str, float]:
        data = self._request("GET", "/v1/accounts", auth=True)
        return {a["currency"]: float(a["balance"]) for a in data}

    def buy_market(self, market: str, krw: float):
        params = {"market": market, "side": "bid", "ord_type": "price", "price": str(int(krw))}
        return self._request("POST", "/v1/orders", params, auth=True)

    def sell_market(self, market: str, volume: float):
        params = {"market": market, "side": "ask", "ord_type": "market", "volume": f"{volume:.8f}"}
        return self._request("POST", "/v1/orders", params, auth=True)
