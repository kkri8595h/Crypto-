# 비트코인 자동매매 (업비트 · 변동성 돌파 전략)

업비트 KRW-BTC 마켓에서 **변동성 돌파 전략**으로 자동매매하는 파이썬 봇입니다.
기본값은 **모의매매(DRY_RUN=true)** 로, 실제 주문은 나가지 않습니다.

> ⚠️ 투자 손실 책임은 전적으로 사용자에게 있습니다. 반드시 백테스트와 모의매매로 충분히 검증한 뒤, 잃어도 되는 소액으로 시작하세요.

## 전략
1. **목표가** = 오늘 시가 + (전일 고가 − 전일 저가) × K
2. 현재가가 목표가를 돌파하고, (옵션) 현재가가 **N일 이동평균 위**이면 시장가 매수
3. 일봉 마감 직전(08:58~09:00 KST)에 전량 시장가 매도
4. 진입가 대비 `STOP_LOSS` 이상 하락하면 손절, 같은 거래일엔 재진입하지 않음

## 설치
```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env    # 설정값 편집
```

## 사용법
```bash
python main.py backtest --days 365      # 최근 1년 백테스트
python main.py backtest --k 0.4         # K값 지정
python main.py optimize --days 365      # K=0.1~0.9 성과 비교
python main.py trade                    # 자동매매 실행 (DRY_RUN 확인!)
python main.py balance                  # 실계좌 잔고 조회 (API 키 필요)
python -m pytest tests                  # 단위 테스트
```
로그는 `logs/trader.log`, 포지션 상태는 `state.json`에 저장되어 재시작해도 이어집니다.

## 실거래 전환
1. 업비트 → 마이페이지 → Open API 관리에서 키 발급 (**자산조회·주문하기** 권한만, 출금 권한은 절대 주지 마세요). 허용 IP를 실행할 PC/서버 IP로 지정.
2. `.env`에 키를 넣고 `DRY_RUN=false`
3. `python main.py trade` 실행 시 `yes` 확인 후 시작

`.env`는 `.gitignore`에 포함되어 있으니 키가 커밋되지 않도록 주의하세요.

## 설정 (.env)
| 키 | 기본값 | 설명 |
|---|---|---|
| `MARKET` | KRW-BTC | 거래 마켓 |
| `K` | 0.5 | 변동성 돌파 계수 |
| `MA_PERIOD` | 5 | 이동평균 필터 기간 (0=끔) |
| `INVEST_RATIO` | 0.5 | 매수 시 사용할 원화 비율 |
| `STOP_LOSS` | 0.03 | 손절 비율 (0=끔) |
| `POLL_SECONDS` | 10 | 시세 확인 주기 |
| `PAPER_KRW` | 1000000 | 모의매매 시작 자금 |

## 구조
```
main.py           CLI (backtest / optimize / trade / balance)
bot/upbit.py      업비트 REST 클라이언트 (JWT 인증, 재시도)
bot/strategy.py   목표가·이동평균·매수 판단
bot/broker.py     모의/실거래 주문 실행기
bot/trader.py     실시간 매매 루프 + 상태 저장
bot/backtest.py   일봉 백테스트 (수수료 0.05% 반영)
```

## 한계
- 백테스트는 목표가에 정확히 체결된다고 가정합니다. 실제로는 슬리피지가 있습니다.
- 봇이 꺼져 있으면 마감 청산·손절이 실행되지 않습니다. 서버(VPS)에서 상시 실행을 권장합니다.
