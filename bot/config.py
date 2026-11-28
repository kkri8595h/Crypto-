import os
from dataclasses import dataclass

from dotenv import load_dotenv


def _bool(v: str) -> bool:
    return v.strip().lower() in ("1", "true", "yes", "y", "on")


@dataclass
class Config:
    api_key: str
    api_secret: str
    dry_run: bool
    pair: str
    k: float
    ma_period: int
    invest_ratio: float
    stop_loss: float
    poll_seconds: int
    paper_cash: float
    fee: float

    @classmethod
    def load(cls) -> "Config":
        load_dotenv()
        cfg = cls(
            api_key=os.getenv("KRAKEN_API_KEY", ""),
            api_secret=os.getenv("KRAKEN_API_SECRET", ""),
            dry_run=_bool(os.getenv("DRY_RUN", "true")),
            pair=os.getenv("PAIR", "XBTUSD"),
            k=float(os.getenv("K", "0.5")),
            ma_period=int(os.getenv("MA_PERIOD", "5")),
            invest_ratio=float(os.getenv("INVEST_RATIO", "0.5")),
            stop_loss=float(os.getenv("STOP_LOSS", "0.03")),
            poll_seconds=int(os.getenv("POLL_SECONDS", "10")),
            paper_cash=float(os.getenv("PAPER_CASH", "1000")),
            fee=float(os.getenv("FEE_RATE", "0.004")),
        )
        if not 0 < cfg.invest_ratio <= 1:
            raise ValueError("INVEST_RATIO는 0보다 크고 1 이하여야 합니다.")
        if not cfg.dry_run and not (cfg.api_key and cfg.api_secret):
            raise ValueError("실거래(DRY_RUN=false)에는 KRAKEN_API_KEY / KRAKEN_API_SECRET이 필요합니다.")
        return cfg
