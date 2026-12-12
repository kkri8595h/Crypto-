"""매매 일지: 매수·매도와 입출금을 journal.csv에 한 줄씩 기록."""
import csv
from datetime import datetime, timezone
from pathlib import Path

JOURNAL_FILE = Path("journal.csv")
FIELDS = ["time_utc", "type", "mode", "price", "usd", "btc", "pnl_pct", "note"]
TYPES = ("BUY", "SELL", "DEPOSIT", "WITHDRAWAL")


def add(type_: str, mode: str, usd: float = 0.0, price: float = 0.0, btc: float = 0.0,
        pnl_pct: float | None = None, note: str = "", when: datetime | None = None) -> dict:
    if type_ not in TYPES:
        raise ValueError(f"type은 {TYPES} 중 하나여야 합니다: {type_}")
    when = (when or datetime.now(timezone.utc)).astimezone(timezone.utc)
    row = {
        "time_utc": when.strftime("%Y-%m-%d %H:%M:%S"),
        "type": type_, "mode": mode,
        "price": f"{price:.2f}" if price else "",
        "usd": f"{usd:.2f}", "btc": f"{btc:.8f}" if btc else "",
        "pnl_pct": "" if pnl_pct is None else f"{pnl_pct:.2f}",
        "note": note,
    }
    new = not JOURNAL_FILE.exists()
    with JOURNAL_FILE.open("a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        if new:
            w.writeheader()
        w.writerow(row)
    return row


def read() -> list[dict]:
    if not JOURNAL_FILE.exists():
        return []
    with JOURNAL_FILE.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))
