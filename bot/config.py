import os
from dataclasses import dataclass

from dotenv import load_dotenv


def _bool(v: str) -> bool:
    return v.strip().lower() in ("1", "true", "yes", "y", "on")


@dataclass
class Config:
    access_key: str
    secret_key: str
    dry_run: bool
    market: str
    k: float
    ma_period: int
    invest_ratio: float
    stop_loss: float
    poll_seconds: int
    paper_krw: float

    @classmethod
    def load(cls) -> "Config":
        load_dotenv()
        cfg = cls(
            access_key=os.getenv("UPBIT_ACCESS_KEY", ""),
            secret_key=os.getenv("UPBIT_SECRET_KEY", ""),
            dry_run=_bool(os.getenv("DRY_RUN", "true")),
            market=os.getenv("MARKET", "KRW-BTC"),
            k=float(os.getenv("K", "0.5")),
            ma_period=int(os.getenv("MA_PERIOD", "5")),
            invest_ratio=float(os.getenv("INVEST_RATIO", "0.5")),
            stop_loss=float(os.getenv("STOP_LOSS", "0.03")),
            poll_seconds=int(os.getenv("POLL_SECONDS", "10")),
            paper_krw=float(os.getenv("PAPER_KRW", "1000000")),
        )
        if not 0 < cfg.invest_ratio <= 1:
            raise ValueError("INVEST_RATIO는 0보다 크고 1 이하여야 합니다.")
        if not cfg.dry_run and not (cfg.access_key and cfg.secret_key):
            raise ValueError("실거래(DRY_RUN=false)에는 UPBIT_ACCESS_KEY / UPBIT_SECRET_KEY가 필요합니다.")
        return cfg
