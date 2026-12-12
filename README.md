# 비트코인 자동매매 (크라켄 · 변동성 돌파 전략)

크라켄(Kraken) 현물 **XBTUSD**(BTC/USD) 페어에서 **변동성 돌파 전략**으로 자동매매하는 파이썬 봇입니다.
기본값은 **모의매매(DRY_RUN=true)** 로, 실제 주문은 나가지 않습니다.

> ⚠️ 투자 손실 책임은 전적으로 사용자에게 있습니다. 반드시 백테스트와 모의매매로 충분히 검증한 뒤, 잃어도 되는 소액으로 시작하세요.

## 미국 거주자 참고
- **이용 가능 지역**: 크라켄 현물은 미국 대부분 주에서 쓸 수 있지만, 일부 주(예: 뉴욕·워싱턴주)는 제한된 적이 있습니다. 본인 주에서 되는지 계정에서 직접 확인하세요.
- **선물·무기한(perpetual)**: 해외 크라켄 선물의 무기한 계약은 미국 개인 고객에게 열려 있지 않습니다. 이 봇은 **현물 전용**입니다.
- **세금**: 매도할 때마다 과세 대상 거래입니다. 이 전략은 거의 매일 사고팔기 때문에 1년 넘게 보유할 일이 없어, 수익은 모두 **단기 양도소득(일반 소득세율)** 으로 과세됩니다. 거래가 1년에 수백 건 생기므로 `logs/trader.log`와 크라켄 거래내역(CSV)을 보관하세요. 거래소 보고 양식(1099-DA 등) 처리는 세무사와 상의를 권합니다.

## 전략
1. **목표가** = 오늘 시가 + (전일 고가 − 전일 저가) × K
2. 현재가가 목표가를 돌파하고, (옵션) 현재가가 **N일 이동평균 위**이면 시장가 매수
3. 일봉 마감 직전(**UTC 23:58~24:00**)에 전량 시장가 매도
4. 진입가 대비 `STOP_LOSS` 이상 하락하면 손절, 같은 거래일엔 재진입하지 않음

크라켄 일봉은 UTC 00:00에 시작합니다. 미국 시간으로는 아래와 같고, 서머타임에 따라 1시간 달라집니다. 봇은 내부적으로 UTC를 쓰므로 설정을 바꿀 필요는 없습니다.

| 시간대 | 일봉 시작 (서머타임 해제 / 적용) | 매도 시각 |
|---|---|---|
| 동부 (ET) | 오후 7시 / 오후 8시 | 그 직전 2분 |
| 중부 (CT) | 오후 6시 / 오후 7시 | 〃 |
| 서부 (PT) | 오후 4시 / 오후 5시 | 〃 |

## 설치
```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env    # 설정값 편집
```

## 사용법
```bash
python main.py backtest --days 365      # 최근 1년 백테스트 (최대 약 720일)
python main.py backtest --k 0.4         # K값 지정
python main.py optimize --days 365      # K=0.1~0.9 성과 비교
python main.py trade                    # 자동매매 실행 (DRY_RUN 확인!)
python main.py balance                  # 실계좌 잔고 조회 (API 키 필요)
python main.py journal show             # 매매 일지 보기 (journal.csv)
python main.py journal withdraw 1000 --note "메모"   # 입출금 기록 (deposit / withdraw)
python main.py check                    # 키 권한·최소 주문 검증 (validate 모드, 주문 안 나감)
python -m pytest tests                  # 단위 테스트
```
로그는 `logs/trader.log`, 포지션 상태는 `state.json`, 매매·입출금 기록은 `journal.csv`에 저장됩니다(셋 다 git에 올라가지 않음). 입출금은 손익 계산에 섞이지 않도록 별도 유형으로 기록됩니다.

## 실거래 전환
1. 크라켄 → Settings → API → Create API key
   - 권한: **Query Funds**, **Create & Modify Orders** 만 체크
   - **Withdraw Funds는 절대 체크하지 마세요.** 가능하면 IP 화이트리스트도 지정
2. `.env`에 `KRAKEN_API_KEY`, `KRAKEN_API_SECRET`을 넣고 `python main.py check`로 권한 확인
3. `DRY_RUN=false`로 바꾸고 `python main.py trade` 실행, `yes` 확인 후 시작

`.env`는 `.gitignore`에 포함되어 있으니 키가 커밋되지 않도록 주의하세요.

## 설정 (.env)
| 키 | 기본값 | 설명 |
|---|---|---|
| `PAIR` | XBTUSD | 크라켄 페어 (BTC=XBT). XBTEUR, XBTUSDT 등 |
| `K` | 0.5 | 변동성 돌파 계수 |
| `MA_PERIOD` | 5 | 이동평균 필터 기간 (0=끔) |
| `INVEST_RATIO` | 0.5 | 매수 시 사용할 현금 비율 |
| `STOP_LOSS` | 0.03 | 손절 비율 (0=끔) |
| `POLL_SECONDS` | 10 | 시세 확인 주기 |
| `PAPER_CASH` | 1000 | 모의매매 시작 자금 (USD) |
| `FEE_RATE` | 0.004 | 시장가 수수료 (크라켄 Pro 최저 등급 테이커 0.40%) |

## 구조
```
main.py           CLI (backtest / optimize / trade / balance / check)
bot/kraken.py     크라켄 REST 클라이언트 (HMAC-SHA512 서명, nonce, 재시도)
bot/strategy.py   목표가·이동평균·매수 판단
bot/broker.py     모의/실거래 주문 실행기 (최소 주문 수량·금액 확인)
bot/trader.py     실시간 매매 루프 + 상태 저장
bot/backtest.py   일봉 백테스트 (수수료 반영)
```

## 한계 / 주의
- **수수료가 큽니다.** 왕복 약 0.8%(테이커 0.4% × 2)라서 매일 사고파는 이 전략에서는 수익률을 크게 깎습니다. 반드시 `FEE_RATE`를 본인 등급에 맞춰 백테스트해 보세요.
- 크라켄 OHLC API는 일봉을 최근 720개(약 2년)까지만 제공합니다.
- 백테스트는 목표가에 정확히 체결된다고 가정합니다. 실제로는 슬리피지가 있습니다.
- 주문 요청은 중복 체결을 막기 위해 자동 재시도하지 않습니다.
- 봇이 꺼져 있으면 마감 청산·손절이 실행되지 않습니다. 서버(VPS)에서 상시 실행을 권장합니다.
