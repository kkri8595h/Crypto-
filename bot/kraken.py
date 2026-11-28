"""크라켄(Kraken) 현물 REST API 최소 클라이언트.

문서: https://docs.kraken.com/api/
"""
import base64
import hashlib
import hmac
import threading
import time
from decimal import ROUND_DOWN, Decimal
from urllib.parse import urlencode

import pandas as pd
import requests

BASE_URL = "https://api.kraken.com"
MAX_OHLC = 720  # 크라켄 OHLC 엔드포인트가 한 번에 돌려주는 최대 캔들 수


class KrakenError(RuntimeError):
    pass


def sign(path: str, data: dict, secret: str) -> str:
    """API-Sign = Base64(HMAC-SHA512(Base64Decode(secret), path + SHA256(nonce + postdata)))."""
    postdata = urlencode(data)
    message = path.encode() + hashlib.sha256((str(data["nonce"]) + postdata).encode()).digest()
    mac = hmac.new(base64.b64decode(secret), message, hashlib.sha512)
    return base64.b64encode(mac.digest()).decode()


class Kraken:
    def __init__(self, api_key: str = "", api_secret: str = "", timeout: float = 15):
        self.api_key = api_key
        self.api_secret = api_secret
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers["User-Agent"] = "btc-breakout-bot"
        self._last_nonce = 0
        self._lock = threading.Lock()
        self._pair_info: dict[str, dict] = {}

    # ---------- 내부 ----------
    def _nonce(self) -> int:
        with self._lock:  # 항상 증가해야 함
            self._last_nonce = max(self._last_nonce + 1, int(time.time() * 1000))
            return self._last_nonce

    def _request(self, path: str, params: dict | None = None, private: bool = False, retries: int = 3):
        url = BASE_URL + path
        for attempt in range(retries):
            try:
                if private:
                    data = {"nonce": self._nonce(), **(params or {})}
                    headers = {"API-Key": self.api_key, "API-Sign": sign(path, data, self.api_secret)}
                    r = self.session.post(url, data=data, headers=headers, timeout=self.timeout)
                else:
                    r = self.session.get(url, params=params, timeout=self.timeout)
                r.raise_for_status()
                body = r.json()
            except (requests.RequestException, ValueError) as e:
                if attempt == retries - 1:
                    raise KrakenError(f"네트워크 오류: {e}") from e
                time.sleep(1 + attempt)
                continue
            errors = body.get("error") or []
            if errors:
                msg = ", ".join(errors)
                # 일시적 오류만 재시도. 주문(AddOrder)은 중복 체결 위험이 있어 재시도하지 않음.
                retryable = any(e.startswith(("EAPI:Rate limit", "EService:Unavailable", "EService:Busy",
                                              "EGeneral:Temporary lockout")) for e in errors)
                if retryable and "AddOrder" not in path and attempt < retries - 1:
                    time.sleep(2 * (attempt + 1))
                    continue
                raise KrakenError(msg)
            return body["result"]
        raise KrakenError("요청 재시도 횟수 초과")

    # ---------- 공개 API ----------
    def pair_info(self, pair: str) -> dict:
        """base/quote 자산 코드, 최소 주문 수량(ordermin), 최소 주문 금액(costmin), 소수 자릿수."""
        if pair not in self._pair_info:
            res = self._request("/0/public/AssetPairs", {"pair": pair})
            info = next(iter(res.values()))
            self._pair_info[pair] = {
                "base": info["base"], "quote": info["quote"],
                "lot_decimals": int(info["lot_decimals"]),
                "ordermin": float(info.get("ordermin", 0)),
                "costmin": float(info.get("costmin", 0) or 0),
            }
        return self._pair_info[pair]

    def price(self, pair: str) -> float:
        res = self._request("/0/public/Ticker", {"pair": pair})
        return float(next(iter(res.values()))["c"][0])  # c = 마지막 체결가

    def daily_candles(self, pair: str, count: int = 200) -> pd.DataFrame:
        """일봉(UTC 00:00 시작)을 과거→최근 순으로 반환. 마지막 행은 진행 중인 오늘 캔들.
        크라켄은 최근 720개까지만 제공합니다."""
        res = self._request("/0/public/OHLC", {"pair": pair, "interval": 1440})
        rows = next(v for k, v in res.items() if k != "last")
        df = pd.DataFrame(rows, columns=["time", "open", "high", "low", "close", "vwap", "volume", "count"])
        df["date"] = pd.to_datetime(df["time"].astype(int), unit="s", utc=True)
        for c in ("open", "high", "low", "close", "volume"):
            df[c] = df[c].astype(float)
        df = df[["date", "open", "high", "low", "close", "volume"]]
        return df.tail(min(count, MAX_OHLC)).reset_index(drop=True)

    # ---------- 개인 API ----------
    def balances(self) -> dict[str, float]:
        return {k: float(v) for k, v in self._request("/0/private/Balance", private=True).items()}

    def round_volume(self, pair: str, volume: float) -> str:
        dec = self.pair_info(pair)["lot_decimals"]
        return str(Decimal(str(volume)).quantize(Decimal(1).scaleb(-dec), rounding=ROUND_DOWN))

    def market_order(self, pair: str, side: str, volume: float, validate: bool = False) -> dict:
        """side: 'buy' | 'sell', volume: 기준 자산(BTC) 수량."""
        params = {"pair": pair, "type": side, "ordertype": "market",
                  "volume": self.round_volume(pair, volume)}
        if validate:
            params["validate"] = "true"  # 크라켄이 검증만 하고 실제 주문은 넣지 않음
        return self._request("/0/private/AddOrder", params, private=True)
