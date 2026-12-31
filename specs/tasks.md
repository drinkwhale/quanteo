# quanteo 구현 작업 목록 (tasks.md)

- **설계 근거:** [specs/2026-06-18-quanteo-architecture.md](2026-06-18-quanteo-architecture.md)
- **브랜치 전략:** Feature Branch Workflow (phase 브랜치 → task 브랜치)
- **진행 규칙:** "T{번호}까지 진행해줘" / "Phase {번호} 진행해줘" 요청 시 `~/.claude/prompts/task-implementation-agent.md` 절차에 따라 자동 진행.
- **안전 원칙:** 모의투자가 없어 **모든 주문이 실주문**이다. 자동 매도는 `--with-trading --i-understand-real-money`를 함께 주고 `trading.auto_sell_symbols`에 종목을 적어야만 동작한다.

> 체크박스 규칙: 미완료 `[ ]` → 완료 `[x]`. 각 Task 완료 시 갱신.

---

## Phase 1 — 부트스트랩 & 인증

- [x] **T001** `pyproject.toml` 생성, uv 환경 구성, 기본 디렉토리 스캐폴드(`core/`, `tests/`)
- [x] **T002** `core/config/` — 환경(prod/vps)·시장(domestic/overseas) 설정 로딩, `kis_devlp.yaml` 읽기 (기본값 `vps`)
- [x] **T003** `core/adapters/kis/auth.py` — 앱키/시크릿으로 access token 발급·캐싱·재발급
- [x] **T004** `core/adapters/kis/auth.py` — WebSocket 접속키 발급(`auth_ws` 패턴)
- [x] **T005** TR_ID·REST/WS 도메인 매핑 테이블(환경×시장) 정의

## Phase 2 — 시세 & 상태저장

- [x] **T006** `core/store/` — SQLite 스키마(positions/orders/fills/signals/settings/events_log) + 마이그레이션
- [x] **T007** `core/adapters/kis/rest.py` — 현재가/잔고 조회 REST 호출
- [x] **T008** `core/adapters/kis/ws.py` — 실시간 시세/체결 WebSocket 구독
- [x] **T009** `core/marketdata/` — 수신 데이터를 내부 표준(Tick/Quote/Candle)으로 정규화·공급
- [x] **T010** `core/events/` — Event Bus(발행/구독) 구현

## Phase 2.5 — 알림 (Telegram)

- [x] **T033** `core/notifier/base.py` — `Notifier` Protocol 정의 + `NotifyEvent`·`NotifyLevel` 타입
- [x] **T034** `core/notifier/telegram.py` — `TelegramNotifier` 구현 (aiogram v3, asyncio.Queue 기반 Rate limit)
- [x] **T035** `core/notifier/mock.py` — `MockNotifier` 구현 (테스트용, `sent_events` 리스트 누적)
- [x] **T036** `core/notifier/templates.py` — 이벤트별 메시지 템플릿 (Signal/Order/Fill/Risk/Error/Status)
- [x] **T037** Event Bus 구독 연결 + `app.py` 통합 (`notifier.run()` asyncio.gather 추가)
- [x] **T038** `kis_devlp.yaml` 에 telegram 섹션 추가 + `enabled: false` 시 MockNotifier 자동 교체

## Phase 3 — 전략 엔진

- [x] **T011** `core/strategy/base.py` — Strategy 플러그인 인터페이스(Protocol) 정의
- [x] **T012** `core/strategy/engine.py` — 플러그인 로드·지표 갱신·시그널 생성 루프
- [x] **T013** `core/strategy/plugins/` — 첫 규칙 기반 지표 전략(예: 이동평균 교차) 구현
- [x] **T014** 전략 경량 검증 하니스(과거 캔들로 시그널 확인)

## Phase 4 — 리스크 & 주문 실행

- [x] **T015** `core/risk/` — Risk Manager: 한도(종목당 금액·일일 주문수·총 노출) 가드
- [x] **T016** `core/risk/` — 손절/익절 `check_exit` 로직
- [x] **T017** `core/risk/` — 킬스위치/일시정지 상태 관리
- [x] **T018** `core/execution/` — Order Executor: 주문 전송·멱등성(client_order_id)·체결 추적
- [x] **T019** `core/adapters/kis/rest.py` — 매수/매도 주문 REST 호출(환경별 TR_ID)
- [x] **T020** vps(모의투자) 통합 테스트: 시그널 → 리스크 → 주문 라운드트립

## Phase 5 — 제어 API

- [x] **T021** `core/api/` — FastAPI 앱 + `/status`, `/positions`, `/orders` 조회 엔드포인트
- [x] **T022** `core/api/` — `/control/pause|resume|kill` 명령 엔드포인트
- [x] **T023** `core/api/` — `/stream` WebSocket(시세·시그널·체결·로그 실시간)
- [x] **T024** `core/app.py` — 코어 부팅·이벤트 루프 조립(모든 모듈 wiring)

## Phase 6 — 대시보드 (TypeScript)

- [x] **T025** `dashboard/` — 프로젝트 스캐폴드(패키지 매니저 확정, Control API 클라이언트)
- [x] **T026** 포지션·손익·주문내역 화면
- [x] **T027** 실시간 스트림(WS) 연동 + 로그 뷰
- [x] **T028** 일시정지/재개/킬스위치 제어 UI

## Phase 7 — 안전 & 운영

- [x] **T029** Rate limit 스로틀러(KIS Adapter 내장) + 백오프
- [x] **T030** 재시작 복구: State Store에서 포지션/미체결 주문 복원
- [x] **T031** `prod` 실전 게이트(이중 확인 플래그) + 안전 게이트 테스트
- [x] **T032** 컨테이너화(Dockerfile) — 클라우드 확장 대비

---

## Phase 8 — Toss증권 어댑터 마이그레이션

> **목표:** KIS 어댑터를 Toss증권 Open API로 교체한다.
> 전략·리스크·이벤트·State Store·대시보드는 무수정. 어댑터 레이어와 시세 피드만 교체.
>
> **핵심 제약:** Toss API는 WebSocket 미지원(추후 지원 예정) → REST 폴링 방식으로 전환.
> **모의투자 구분 없음:** Toss는 단일 URL. `Env` 개념은 유지하되 Toss 어댑터는 항상 동일 엔드포인트 사용.
> **인증:** OAuth2 Client Credentials (`application/x-www-form-urlencoded`), `client_id` + `client_secret`.
> **계좌:** 앱 시작 시 `GET /api/v1/accounts` 호출 → `accountSeq` 획득 → 이후 `X-Tossinvest-Account` 헤더에 사용.

- [x] **T039** `BrokerAdapter` Protocol 도입 — `core/adapters/base.py`에 브로커 교체 가능 추상화 레이어 정의
  - `BrokerAdapter(Protocol)`: `get_price()`, `get_balance()`, `place_order()` 3개 메서드 선언 (Phase 9 T050에서 `cancel_order()` / `modify_order()` / `list_orders()` 추가 예정 — Protocol 확장 vs. TossRestClient 단독 구현 여부는 T050 시작 시 결정)
  - `MarketPoller(Protocol)`: `start()`, `stop()`, `subscribe(symbol)` — 폴링/WS 피드 추상화
  - `KisRestClient`와 `TossRestClient` 모두 이 Protocol을 만족하도록 타입 어노테이션 추가
  - `OrderAck.kis_order_id` → `broker_order_id` 필드명 변경 (하위 호환 property alias 유지)

- [x] **T040** `TossCredentials` 설정 + `core/config/settings.py` 업데이트
  - `TossCredentials(BaseModel)`: `client_id: str`, `client_secret: SecretStr`
  - `AppSettings`에 `broker: Literal["kis", "toss"] = "kis"` 필드 추가
  - `kis_devlp.yaml.example`에 `toss:` 섹션 예시 추가 (`client_id`, `client_secret`)
  - 설정 로딩 시 `broker` 값 기반으로 KIS 또는 Toss 자격증명 선택

- [x] **T041** `core/adapters/toss/auth.py` — Toss OAuth2 인증
  - `POST /oauth2/token` (`application/x-www-form-urlencoded`, `grant_type=client_credentials`)
  - 토큰 캐시: `~/toss/cache/token.json` (기존 KIS 캐시 패턴 재사용, 경로만 분리)
  - 클라이언트당 유효 토큰 1개 원칙: 재발급 시 이전 토큰 즉시 무효화 → 캐시 갱신
  - **토큰 무효화 감지:** 캐시 로드 후 API 호출 시 `401 Unauthorized` 수신 → 캐시 삭제 후 즉시 재발급. 재시작·중복 인스턴스 실행으로 서버 측에서 이전 토큰이 무효화된 상황을 처리.
  - **선제적 갱신 옵션:** `OAuth2TokenResponse.expires_in`(초) 기반으로 만료 60초 전에 백그라운드 재발급 — `401` 감지 방식과 함께 선택 구현 가능
  - `get_account_seq()` 는 `auth.py`에 두지 않음 — `TossRestClient.__init__` 또는 팩토리에서 처리 (단일 책임 원칙)

- [x] **T042** `core/adapters/toss/rest.py` — 시세 & 잔고 조회
  - `__init__` 에서 `GET /api/v1/accounts` 호출 → 첫 번째 `accountSeq` 획득 후 인스턴스 변수 저장
  - `get_price(symbol: str) -> PriceInfo`: `GET /api/v1/prices?symbols={symbol}` → `result[0].lastPrice`
  - `get_balance(symbol: str | None = None) -> BalanceInfo`: `GET /api/v1/holdings` (`X-Tossinvest-Account: {accountSeq}` 헤더) — `symbol` 파라미터로 특정 종목만 필터 가능 (전체 잔고는 생략)
  - 응답 envelope: `{"result": {...}}` → `data["result"]` 추출 헬퍼
  - 에러 처리: `{"error": {"code": ..., "message": ...}}` → `RuntimeError` 변환
  - **Rate Limit 그룹별 스로틀러 분리:** `MARKET_DATA` 그룹(시세·잔고)과 `ORDER` 그룹(주문)은 별도 `FixedIntervalThrottler` 인스턴스 사용. 주문 전송이 시세 폴링 버킷을 소모하지 않도록 격리.

- [x] **T043** `core/adapters/toss/rest.py` — 주문 생성
  - `place_order(order: Order) -> OrderAck`: `POST /api/v1/orders`
  - 요청 바디: `{clientOrderId, symbol, side, orderType, quantity, price}` (TR_ID·시장 분기 불필요)
  - `clientOrderId` 네이티브 지원 → 멱등성 Toss 서버 보장 (`409 request-in-progress` 처리)
  - `1억원 이상 주문 확인` 에러(`confirm-high-value-required`) → Risk Manager 한도에서 사전 차단

- [x] **T044** `core/marketdata/feed.py` — WebSocket → REST 폴링 전환
  - `MarketDataFeed.__init__` 인자: `KisWsClient` 제거 → `rest_client: BrokerAdapter`, `poll_interval: float = 2.0`
  - 폴링 루프: `asyncio.sleep(poll_interval)` → `GET /api/v1/prices?symbols=A,B,C` 배치 조회 → 종목별 `Tick` 생성 → 핸들러 호출
  - `subscribe(symbol)` / `start()` / `stop()` 인터페이스 유지 (Strategy Engine 무수정)
  - 종목 목록 관리: `subscribe()` 호출 시 내부 집합에 추가 → 폴링 시 콤마 조인

- [x] **T045** `core/marketdata/normalizer.py` — Toss JSON 포맷 정규화
  - 기존 KIS 파이프(`^`) 구분 파서를 **반드시 `normalizer_kis.py`로 이동** (삭제 금지 — KIS 하위 호환 및 기존 테스트 유지)
  - `normalize_toss_price(symbol: str, result: dict) -> Tick`: `lastPrice`, `timestamp` 필드 매핑
  - `normalize_toss_holdings(result: dict) -> BalanceInfo`: `items[].quantity`, `averagePurchasePrice`, `marketValue` 매핑
  - 국내·해외 통합 처리 (`marketCountry: "KR"|"US"` + `currency: "KRW"|"USD"` 필드로 구분)

- [x] **T046** `core/app.py` — Toss 어댑터 wiring + KIS 어댑터 병존
  - `broker` 설정 값 기반 분기: `"toss"` 선택 시 Toss 어댑터 조립, `"kis"` 선택 시 기존 흐름 유지
  - Toss 선택 시: `TossAuth` → `accountSeq` 획득 → `TossRestClient` → `MarketDataFeed(폴링)` 조립
  - `core/adapters/kis/` 파일 전체 보존 (KIS 하위 호환 보장)

- [x] **T047** 통합 테스트 + Toss 어댑터 단위 테스트
  - `tests/adapters/toss/test_auth.py`: 토큰 발급·캐시 로드·재발급·`401` 감지 후 재발급 흐름 (httpx mock)
  - `tests/adapters/toss/test_rest.py`: 현재가·잔고·주문 요청 파라미터 및 응답 파싱 검증, Rate Limit 그룹 격리 검증
  - `tests/marketdata/test_feed_polling.py`: 폴링 루프에서 Tick 핸들러 호출 검증
  - `tests/integration/test_toss_roundtrip.py`: 시그널 → Risk Manager → Toss 주문 라운드트립 (MockRestClient)
  - 기존 KIS 테스트 전체 유지 (병존)

- [x] **T048** `specs/2026-06-18-quanteo-architecture.md` — Toss 어댑터 기준으로 아키텍처 문서 갱신
  - KIS 전용 다이어그램·설명을 "브로커 어댑터 레이어" 추상화 기준으로 업데이트
  - Toss 어댑터 구조(REST only, 폴링 피드, Rate Limit 그룹) 반영
  - KIS 어댑터는 "기존 브로커 구현체" 섹션으로 병존 유지 명시
  - Toss API JSON 스펙은 `specs/tossinvest/` 폴더로 정리됨 (prefix 제거: `open-api.json`, `auth.json` 등)

---

## Phase 9 — Toss증권 어댑터 운영 완성

> **목표:** Phase 8에서 커버하지 못한 Toss OpenAPI 15개 엔드포인트를 구현해 실거래 운용에 필요한 안전망과 기능을 갖춘다.
>
> **커버리지 기준:** Phase 8은 인증·현재가·잔고·주문생성 5개 엔드포인트만 다룬다. Phase 9는 주문관리(취소·정정·조회), 매수가능금액, 판매가능수량, 상하한가, 캘린더, 체결내역, 종목정보, 환율, 과거 캔들 등 나머지 15개를 채운다.
>
> **우선순위:** `prod` 전환 전 필수(T049~~T053) → 선택 기능(T054~~T056).

- [x] **T049** `TossRestClient` 확장 — 매수가능금액·판매가능수량·수수료 조회
  - `get_buying_power(currency: str = "KRW") -> BuyingPowerInfo`: `GET /api/v1/buying-power?currency={currency}` → `cashBuyingPower` 필드
  - `get_sellable_quantity(symbol: str) -> int`: `GET /api/v1/sellable-quantity?symbol={symbol}` → `sellableQuantity` 필드
  - `get_commissions() -> list[Commission]`: `GET /api/v1/commissions` → `commissionRate`, `startDate`, `endDate` 필드
  - **Risk Manager 연동:** 주문 전 `get_buying_power()` / `get_sellable_quantity()` 호출하여 주문 수량·금액 사전 검증 — `insufficient-buying-power` 에러보다 앞서 차단
  - `BuyingPowerInfo`, `Commission` 내부 타입 정의 (`core/adapters/toss/models.py`)

- [x] **T050** 주문 관리 완성 — 주문 목록·단건 조회·취소·정정
  - `list_orders(status: Literal["OPEN", "CLOSED"], symbol: str | None = None, cursor: str | None = None, limit: int = 100) -> tuple[list[Order], str | None]`: `GET /api/v1/orders` — `status` 필수, 페이지네이션은 `cursor` / `nextCursor` / `hasNext` 사용 (`nextPageToken` 없음)
  - `get_order(order_id: str) -> Order`: `GET /api/v1/orders/{orderId}` → `orderId`, `status`(enum: PENDING·PARTIAL_FILLED·FILLED·CANCELED 등), `execution` 전체 필드
  - `cancel_order(order_id: str) -> OrderOperationResponse`: `POST /api/v1/orders/{orderId}/cancel` → `{ orderId }` 반환, `409` 충돌 시 재조회 후 상태 반환
  - `modify_order(order_id: str, order_type: str, quantity: int | None = None, price: Decimal | None = None, confirm_high_value: bool = False) -> OrderOperationResponse`: `POST /api/v1/orders/{orderId}/modify` — `orderType`만 필수, `quantity`·`price`·`confirmHighValueOrder` 선택
  - State Store `orders` 테이블 동기화: 취소·정정 후 DB 레코드 상태 갱신
  - `OrderAck.cancel()` / `OrderAck.modify()` 헬퍼 메서드 추가 (Order Executor 레이어)
  - **Protocol 확장 여부 결정:** T039 `BrokerAdapter`에 `cancel_order` / `modify_order` / `list_orders` 추가할지, `TossRestClient` 전용 메서드로 둘지 T050 시작 시 확정

- [x] **T051** 체결 내역 조회 — `GET /api/v1/trades`
  - `get_trades(count: int = 100) -> list[Fill]`: `price`, `volume`, `timestamp`, `currency` 필드 매핑
  - `normalize_toss_trade(result: dict) -> Fill` 정규화 함수 추가 (`core/marketdata/normalizer.py`)
  - State Store `fills` 테이블 동기화: 봇 재시작 시 미동기화 체결 복원 (`recovery.py` 연동)
  - 체결 이벤트 → Event Bus 발행 → Telegram 알림 트리거 검증 (`FillEvent` 경로)

- [x] **T052** 마켓 정보 & 캘린더 API
  - `get_price_limits(symbol: str) -> PriceLimits`: `GET /api/v1/price-limits?symbol={symbol}` → `upperLimitPrice`, `lowerLimitPrice`, `timestamp`
  - **Risk Manager 연동:** 주문 가격이 상하한가 범위 초과 시 `RiskError` 발생 — `confirm-high-value-required` 에러 이전에 차단
  - `get_market_calendar_kr(date: str | None = None) -> KrMarketCalendar`: `GET /api/v1/market-calendar/KR` → `today`, `previousBusinessDay`, `nextBusinessDay`
  - `get_market_calendar_us(date: str | None = None) -> UsMarketCalendar`: `GET /api/v1/market-calendar/US`
  - `is_market_open(market: Literal["KR", "US"]) -> bool` 헬퍼: 캘린더 기반 개장 여부 → 폴링 루프·주문 루프 진입 가드로 활용

- [x] **T053** 종목 정보 & 매수 유의사항
  - `get_stocks(symbols: list[str]) -> list[StockInfo]`: `GET /api/v1/stocks?symbols=A,B,C` → `symbol`, `name`, `market`, `status`, `currency` 등
  - `get_stock_warnings(symbol: str) -> list[StockWarning]`: `GET /api/v1/stocks/{symbol}/warnings` → `warningType`, `startDate`, `endDate`
  - **Risk Manager 연동:** `warningType` 있는 종목 주문 시 `RiskError` 발생 (매수 유의종목 차단)
  - 전략 엔진 `subscribe()` 시 종목 기본 정보 캐싱 → Strategy Plugin이 `StockInfo` 참조 가능
  - `tests/adapters/toss/test_stock_info.py`: warnings 차단 동작 검증

- [x] **T054** 환율 조회 & 해외 주식 KRW 환산
  - `get_exchange_rate(base_currency: str = "USD", quote_currency: str = "KRW") -> ExchangeRate`: `GET /api/v1/exchange-rate` → `rate`, `midRate`, `rateChangeType`, `validFrom`, `validUntil`
  - `BalanceInfo` 확장: `total_krw: Decimal` 필드 추가 — 해외 주식 보유분을 `midRate` 기준 KRW 환산합산
  - 환율 캐시: TTL 60초 인메모리 캐시 (`asyncio.Lock` 기반) — 폴링 루프마다 호출 방지
  - 대시보드 `/positions` 응답에 `krw_value` 필드 노출

- [x] **T055** 과거 캔들 데이터 & 백테스트 소스 연결
  - `get_candles(symbol: str, interval: str, count: int = 100, before: str | None = None, adjusted: bool = True) -> list[Candle]`: `GET /api/v1/candles`
  - `Candle` 내부 타입: `timestamp`, `openPrice`, `highPrice`, `lowPrice`, `closePrice`, `volume`, `currency`
  - `normalize_toss_candle(result: dict) -> Candle` 정규화 함수 추가 (`core/marketdata/normalizer.py`)
  - Strategy Engine 백테스트 하니스(T014) 에 Toss 캔들 데이터 소스 연결 — `BacktestFeed` 클래스 Toss 어댑터 지원
  - 지원 `interval` 값: 현재 스펙 enum `["1m", "1d"]` 두 가지만 확정. 추후 API 업데이트 시 확장 가능하도록 `Literal` 타입으로 정의

- [x] **T056** Control API 확장 & 대시보드 주문관리 UI
  - Control API `/market-status` 엔드포인트 추가: 국내·해외 개장 여부 + 캘린더 정보 (`KR`, `US`)
  - Control API `/risk-metrics` 확장 응답: `buyingPower`, `sellableQuantity`, `priceLimits` 포함
  - 대시보드 주문 내역 화면(T026)에 **취소** / **정정** 버튼 추가 → `cancel_order` / `modify_order` API 호출
  - 체결 내역(`/trades`) 전용 탭 추가: 체결가·수량·타임스탬프 표시
  - `tests/api/test_market_status.py`: 개장 여부 엔드포인트 응답 검증

---

## Phase 10 — 정보 수집 & 알람 시스템

> **목표:** SK하이닉스(000660) 매매 판단에 영향을 주는 국내외 뉴스·환율·실적발표·경제지표를 자동 수집하고, Claude Haiku로 중요도를 분류하여 Telegram 즉시 알람과 Google Calendar 일정 자동 저장까지 연결한다.
>
> **설계 근거:** [specs/info-alarm.md](info-alarm.md) 1~8절 전체.
> **신규 디렉토리:** `info/` — 독립 실행 가능한 정보 수집·알람 서브시스템. `core/app.py`에 선택적(`enabled` 플래그)으로 통합.
> **기존 재사용:** `core/notifier/TelegramNotifier` 주입·래핑. `core/config/settings.py` 확장. asyncio 기반 APScheduler.
>
> **단계 우선순위:** 즉시 가치(T057~~T062) → 환율 자동화(T063~~T064) → 캘린더 연동(T065~~T066) → 풀 통합(T067~~T068).

- [x] **T057** `info/` 스캐폴드 & 의존성 추가
  - `pyproject.toml`에 추가: `feedparser`, `beautifulsoup4`, `OpenDartReader`, `yfinance`, `pandas`, `gcsa`, `google-auth-oauthlib`, `icalendar`, `apscheduler` (**`schedule` 라이브러리는 추가하지 않는다** — apscheduler 단독 사용, cron 표현식 지원 필요)
  - `info/` 디렉토리 스캐폴드: `news/`, `fx/`, `calendar/`, `ai_filter/`, `telegram/` 서브패키지 생성 (`__init__.py` 포함)
  - `quanteo.yaml.example`에 `info:` 섹션 추가 — `dart.api_key`, `finnhub.api_key`, `google_calendar.credentials_path`, `anthropic.api_key`, `telegram.chat_id`
  - `core/config/settings.py`에 `InfoSettings(BaseModel)` 추가: 각 API 키·경로·알람 임계값(`fx_alert_threshold`) 로딩
  - **Google Calendar OAuth 최초 설정 절차** (`docs/setup/GOOGLE_CALENDAR_SETUP.md` 문서화):
    1. GCP 프로젝트 생성 → Calendar API 활성화
    2. OAuth2 클라이언트 자격증명 다운로드 → `~/.quanteo/google/credentials.json`
    3. 최초 실행 시 `gcsa`가 브라우저 OAuth 동의 화면 리다이렉트 → 토큰 캐시 자동 생성
    4. 이후 실행부터 캐시 토큰 자동 사용 (만료 시 자동 갱신)

- [x] **T058** AI 중요도 필터 (`info/ai_filter/claude_filter.py`)
  - `CRITICAL_KEYWORDS` 사전 필터 상수 정의 (스펙 5절 기준) — Claude 호출 전 키워드 매칭으로 LOW 사전 제거, API 비용 절감
  - `FilterResult` 데이터클래스: `score: Literal["HIGH", "MEDIUM", "LOW"]`, `reason: str`, `action: Literal["매수검토","매도검토","관망"]`
  - `ClaudeFilter.classify(title: str, body: str) -> FilterResult`: Claude Haiku(`claude-haiku-4-5-20251001`) 호출, 시스템 프롬프트는 스펙 5절 그대로 사용
  - **폴백 2단 정책 (무음 폐기 금지):**
    - 1단: Claude API 실패 → CRITICAL_KEYWORDS 매칭 수 기반 (2개↑ → MEDIUM, 미만 → LOW)
    - 2단: 키워드 매칭도 실패(예외 발생, 빈 키워드 리스트) → 운영자 긴급 알람 발송 후 LOW 반환. 뉴스를 조용히 버리지 않는다.
    - 두 단계 모두 `logger.error` 기록 + `FilterResult.reason`에 `[DEGRADED MODE]` 접두사
  - `tests/info/test_claude_filter.py`:
    - 키워드 사전 필터 경계 케이스 + Haiku JSON 응답 파싱 검증 (httpx mock)
    - **추가:** Claude API DOWN(`httpx.ConnectError`) 시 1단 폴백 동작 검증
    - **추가:** Haiku 응답 JSON 누락 필드(`score` 없음, 빈 문자열) 시 예외 처리 검증
    - **추가:** CRITICAL_KEYWORDS 빈 리스트일 때 2단 폴백 → 운영자 알람 발송 검증

- [x] **T059** 국내 뉴스 RSS 수집기 (`info/news/rss_collector.py`)
  - `NewsItem` 데이터클래스: `title`, `url`, `source`, `published_kst: datetime`, `raw_body: str`
  - `RssCollector.fetch() -> list[NewsItem]`: 한국경제·매일경제·이데일리 RSS `feedparser` 비동기 병렬 수집 (`asyncio.gather`)
  - UTC→KST 변환 (`pytz.timezone("Asia/Seoul")`)
  - **중복 제거: SQLite 영속 dedup** (`~/.quanteo/info_dedup.db`, `seen_urls` 테이블, TTL 24시간). 인메모리 set 사용 금지 — 재시작 후 중복 알람 방지
  - **부분 실패 처리:** 개별 피드 타임아웃(10초) 시 해당 피드만 스킵, 수집된 결과는 정상 반환. 전체 피드 실패 시 `logger.error` 후 빈 리스트 반환 (예외 전파 없음)
  - 수집 후 `ClaudeFilter.classify()` 호출 → HIGH만 `InfoNotifier.send_news_alert()` 발송
  - > **네이버금융 BeautifulSoup 스크래핑** (스펙 2-1절): Phase 10 범위 외. 크롤링 구조 변경 리스크를 고려해 Phase 11에서 구현 결정 예정.
  - `tests/info/test_rss_collector.py`:
    - feedparser mock으로 중복 제거·KST 변환·HIGH 필터 연동 검증
    - **추가:** 모든 RSS 피드 타임아웃 시 빈 리스트 반환·예외 미전파 검증
    - **추가:** 일부 피드 실패 + 일부 성공 시 성공 결과만 반환 검증
    - **추가:** SQLite dedup — 재시작 후 동일 URL 재수신 시 발송 차단 검증

- [x] **T060** DART 공시 수집기 (`info/news/dart_collector.py`)
  - `DartCollector.fetch(corp_code: str = "00164779") -> list[NewsItem]`: `OpenDartReader` 기반 SK하이닉스 최신 공시 조회
  - 필터 대상: 유상증자·전환사채·주요사항보고서 (`report_tp` 코드 기반)
  - 공시 수신 시 중요도 강제 HIGH → `InfoNotifier.send_news_alert()` 즉시 발송 (Claude 필터 생략)
  - **API 장애 처리:** OpenDartReader 예외 발생 시 `logger.error` 기록 후 빈 리스트 반환 (매매 시스템 중단 방지)
  - `tests/info/test_dart_collector.py`:
    - OpenDartReader mock으로 공시 유형 필터링·HIGH 강제 로직 검증
    - **추가:** OpenDartReader 예외(네트워크 오류, 인증 실패) 시 빈 리스트 반환·logger.error 호출 검증
    - **추가:** 공시 없음(빈 결과) 시 Telegram 미발송 검증

- [x] **T061** 해외 뉴스 수집기 (`info/news/finnhub_collector.py`)
  - `FinnhubCollector.fetch(symbols: list[str]) -> list[NewsItem]`: `GET https://finnhub.io/api/v1/company-news` — NVDA·MU·TSM·AMD·ASML 등 티커별 수집
  - **Rate limit + 429 처리:** `asyncio.Semaphore` + 1초 인터벌로 60 req/min 준수. 그래도 429 수신 시 지수 백오프(1s→2s→4s, 최대 3회) 재시도. 3회 소진 시 해당 심볼 스킵 + `logger.warning`
  - **5xx·빈 응답 처리:** 서버 오류나 `[]` 응답은 해당 심볼 스킵, 전체 수집 완료
  - `YahooRssCollector.fetch() -> list[NewsItem]`: Yahoo Finance RSS `feedparser` 수집 (무료, 글로벌 시황)
  - 두 소스 모두 `ClaudeFilter.classify()` 통과 후 HIGH만 Telegram 발송
  - `tests/info/test_finnhub_collector.py`:
    - httpx mock으로 응답 파싱·Rate limit Semaphore 동작 검증
    - **추가:** 429 응답 → 지수 백오프 3회 재시도 후 스킵 검증
    - **추가:** 500 오류 시 해당 심볼 스킵·빈 리스트 반환 검증
    - **추가:** 빈 배열(`[]`) 응답 시 Telegram 미발송 검증

- [x] **T062** Telegram 알람 메시지 포맷 확장 (`info/telegram/info_notifier.py`)
  - `InfoNotifier`: 기존 `core/notifier/TelegramNotifier`를 **생성자 주입**으로 받아 래핑 (중복 구현 금지)
  - **발송 실패 처리 (무음 소실 금지):** 발송 실패 시 지수 백오프(1s→2s→4s) 3회 재시도. 3회 소진 시 `logger.error` + 실패 항목을 `asyncio.Queue` 기반 dead-letter queue에 보존(최대 100건). 스케줄러 재시도 루프(5분 간격)가 큐를 소진
  - `send_news_alert(item: NewsItem, result: FilterResult)`: 스펙 4-1절 포맷 (`🚨 [HIGH]` 헤더, 분석·대응·타임스탬프)
  - `send_earnings_alert(event: EarningsEvent)`: 스펙 4-2절 포맷 (1시간 전 사전 알람, 컨센서스 EPS·매출 포함)
  - `send_fx_alert(snapshot: FxSnapshot)`: 스펙 4-3절 포맷 (`💱` 환율 급변, SK하이닉스 영향 한줄)
  - `send_fx_daily_report(report: FxDailyReport)`: 스펙 4-4절 포맷 (USD·DXY·JPY·CNY 4종 종가 리포트)
  - `send_morning_brief(events: list)`: 08:00 장전 당일 일정 브리핑
  - `tests/info/test_info_notifier.py`:
    - 각 포맷 함수 출력 문자열 스냅샷 검증 (MockTelegramNotifier)
    - **추가:** Telegram 발송 1~3회 실패 후 재시도 성공 검증
    - **추가:** 3회 모두 실패 시 dead-letter queue 적재 + logger.error 호출 검증

- [x] **T063** 환율 수집 & 급변 감지 (`info/fx/rate_monitor.py`)
  - `FxSnapshot` 데이터클래스: `usdkrw`, `dxy`, `jpykrw`, `cnykrw`, `eurusd` — 각 현재가·전일종가·일중변동률
  - `FxRateMonitor.snapshot() -> FxSnapshot`: `yfinance` 티커 배치 조회 (`USDKRW=X`, `DX-Y.NYB`, `JPYKRW=X`, `CNYKRW=X`, `EURUSD=X`)
  - **기준가 초기화 (타이밍 버그 수정):**
    - 09:00 KST 이후 기동 시: `yfinance .history(period="1d", interval="1m")`로 당일 09:00 시가를 역산해 `base_snapshot` 설정
    - 09:00 이전 기동 시: 최초 `snapshot()` 결과를 잠정 base로 사용, `base_is_provisional = True` 플래그 설정
    - yfinance None/NaN 반환 시 `logger.warning` + 해당 환율 변동률 계산 생략 (알람 오발 방지)
  - 급변 감지 임계값 (스펙 2-5절): USD/KRW ±1%↑ → 🔴 즉시 / ±0.5~1% → 🟡 일반 / DXY ±0.5% / JPY/KRW ±1.5% / CNY/KRW ±1% / EUR/USD ±0.7%
  - `tests/info/test_rate_monitor.py`:
    - yfinance mock으로 임계값 경계 케이스(±0.999%, ±1.001%) 검증
    - **추가:** 09:00 이후 기동 시 `.history()` 호출로 시가 역산 검증
    - **추가:** yfinance None/NaN 반환 시 해당 쌍 알람 미발송 + logger.warning 검증
    - **추가:** 장 마감 시간대 stale 데이터 반환 시 알람 미발송 검증

- [x] **T064** 환율 일일 마감 리포트 (`info/fx/daily_report.py`)
  - `FxDailyReport` 데이터클래스: 4종 환율 종가·일중변동률·종합 평가 텍스트
  - `FxDailyReporter.generate() -> FxDailyReport`: 오후 4시 기준 yfinance 조회
  - 원화 강세/약세 종합 평가 룰 (`rate_rule.py`): 스펙 2-5절 "환율-주가 상관 해석 룰" 테이블 구현 (상황·해석·대응 매핑)
  - 생성 후 `InfoNotifier.send_fx_daily_report()` 호출
  - `tests/info/test_daily_report.py`: 룰 매핑 경계 케이스 + 리포트 텍스트 생성 검증

- [x] **T065** Google Calendar API 연동 (`info/calendar/google_cal.py`)
  - `CalEvent` 데이터클래스: `summary`, `start: datetime`, `end: datetime`, `importance: Literal["CRITICAL","HIGH","MEDIUM","FX","KR"]`, `description: str`
  - `GoogleCalendarClient`: `gcsa` 라이브러리 OAuth2 인증 (`credentials.json` 경로는 `quanteo.yaml`)
  - **OAuth 토큰 만료 처리:** `add_event()` 중 401 수신 시 `gcsa` 자동 토큰 갱신 트리거. 갱신 실패 시 `logger.error` + 해당 이벤트 스킵 (매매 시스템 중단 없음)
  - `add_event(event: CalEvent)`: 색상 코딩 자동 적용 — CRITICAL→11(Tomato), HIGH→6(Tangerine), MEDIUM→5(Banana), FX→7(Peacock), KR→2(Sage)
  - 알람 설정 자동화: FOMC·NVDA·MU → 2중(120분+30분 전), CPI·NFP·TSM → 60분 전, 기타 → 30분 전
  - 중복 방지: 동일 `summary`+`start` 이벤트 검색 후 존재 시 스킵
  - **API 할당량 초과(429) 처리:** 지수 백오프 3회 재시도, 소진 시 `logger.error` + `bulk_add` 중단 없이 다음 이벤트 진행
  - `tests/info/test_google_cal.py`:
    - gcsa mock으로 색상·알람·중복 방지 로직 검증
    - **추가:** `add_event()` 중 401 발생 시 토큰 갱신 트리거 + 재시도 검증
    - **추가:** 429 할당량 초과 시 백오프 후 다음 이벤트 계속 처리 검증

- [x] **T066** 실적발표 & 경제지표 캘린더 데이터 (`info/calendar/earnings_data.py`, `macro_events.py`)
  - **`EarningsEvent` 타입 정의** (`CalEvent` 서브클래스, T062 `send_earnings_alert` 연동):
    - `ticker: str`, `consensus_eps: str | None`, `consensus_sales: str | None`, `timing: Literal["장전","장중","장후"]`, `sk_impact: Literal["🔴 최고","🔴 높음","🟡 중간"]`
  - `EARNINGS_SCHEDULE: list[EarningsEvent]`: 스펙 2-4절 2026 하반기 실적 하드코딩 (ASML·TSM·AMD·NVDA·AVGO·MU + AMAT·LRCX·KLAC·MRVL·META·MSFT·GOOGL·AMZN), 컨센서스 값 포함
  - `MACRO_SCHEDULE`: 미국(FOMC·CPI·NFP·PCE·PPI·GDP·ISM)·한국(기준금리·수출입)·중국(PMI) 반복 스케줄 룰 정의. **범위: 2026년 하반기(2026-07~12)만.** 2027년 이후는 Phase 11에서 자동 갱신 연동 검토
  - `next_events(days: int = 7) -> list[CalEvent]`: 오늘 기준 N일 내 이벤트 필터링
  - `today_us_earnings() -> list[EarningsEvent]`: 오늘 미국 장후(22:30~익일 08:00 KST) 발표 예정 종목 필터링 — T067 15:30 잡에서 호출
  - `GoogleCalendarClient.bulk_add(events)`: 매월 1일 00:00 다음 달 전체 일정 일괄 저장
  - `tests/info/test_calendar_data.py`:
    - 날짜 필터링·중요도 매핑·bulk_add 중복 방지 검증
    - **추가:** `today_us_earnings()` — 오늘 날짜 기준 장후 실적만 필터 검증 (경계: 22:29 vs 22:30 KST)

- [x] **T067** APScheduler 스케줄러 통합 (`info/scheduler.py`, `info/main.py`)
  - **⚠️ 타임존 필수:** `AsyncIOScheduler(timezone="Asia/Seoul")` + 각 `CronTrigger(timezone="Asia/Seoul")`. 미설정 시 UTC 기준으로 모든 잡이 KST보다 9시간 늦게 실행됨
  - `InfoScheduler`: `AsyncIOScheduler` 기반 — 아래 크론 잡 전체 등록 (스펙 7절 기준):
    - `CronTrigger(hour=8, minute=0)` KST — 장전 뉴스 수집 + 당일 일정 브리핑
    - `IntervalTrigger(minutes=5)` 09:00~15:30 — 국내 RSS 폴링 + HIGH 알람
    - `IntervalTrigger(minutes=30)` 09:00~15:30 — USD/KRW 환율 체크 + 급변 알람
    - `CronTrigger(hour=15, minute=30)` — `today_us_earnings()` 호출 → 오늘 미국 장후 실적 예정 종목만 필터링 후 Telegram 발송 (전체 스케줄 아닌 당일 건만)
    - `CronTrigger(hour=16, minute=0)` — 환율 일일 마감 리포트
    - `IntervalTrigger(minutes=10)` 22:00~06:00 — 미국 뉴스 폴링 (Finnhub·Yahoo)
    - `CronTrigger(day=1, hour=0, minute=0)` — 다음 달 캘린더 자동 저장
  - **잡 예외 처리:** `misfire_grace_time=60`, `coalesce=True` 설정. 잡 내부 예외는 `try/except`로 잡아 `logger.error` 후 다음 실행 정상 유지 (스케줄러 중단 방지)
  - `InfoSystem`: 모든 컴포넌트 wiring + `start()` / `stop()` 라이프사이클 (의존성 주입 패턴)
  - `core/app.py` 통합: `info.enabled: true` 플래그 시 `InfoSystem.start()`를 `asyncio.gather`에 추가
  - `tests/info/test_scheduler.py`:
    - APScheduler mock으로 잡 등록 수·크론 표현식·타임존(`Asia/Seoul`) 검증
    - **추가:** 잡 내부 예외 발생 시 스케줄러 계속 실행 검증 (다음 interval 정상 트리거)
    - **추가:** `today_us_earnings()` 빈 결과 시 15:30 잡이 Telegram 미발송 검증

- [x] **T068** 통합 테스트 & 문서 갱신
  - `tests/info/test_integration_news.py`: RSS 수집 → AI 필터 → Telegram 전송 엔드투엔드 (MockTelegramNotifier 사용)
  - `tests/info/test_integration_fx.py`: FxRateMonitor 급변 감지 → Telegram 알람 라운드트립
  - `tests/info/test_integration_calendar.py`: 실적발표 데이터 → Google Calendar 저장 → 중복 방지 라운드트립
  - **추가:** `tests/info/test_integration_degraded.py`: Claude API + Telegram 동시 장애 시 시스템 계속 동작 검증 (dead-letter queue 적재, 스케줄러 지속)
  - `specs/2026-06-18-quanteo-architecture.md` 갱신: Phase 10 정보 수집·알람 서브시스템 섹션 추가
  - `quanteo.yaml.example` 최종 정비: `info:` 전체 섹션 완성
  - `CLAUDE.md` 구현 상태표에 Phase 10 행 추가

---

## Phase 11 — CCI 지표 & 멀티 타임프레임 엔진

> **목표:** `specs/trading-strategy.md` 스펙의 CCI(20,20) 지표와 4단 계층(월/주/일/60분봉) 분석 인프라를 구축한다.
> 전략 의사결정에 필요한 모든 지표 계산 모듈과 타임프레임 동기화 엔진이 이 Phase의 산출물이다.
>
> **신규 디렉토리:** `core/strategy/indicators/` — 지표 계산 순수 함수 모음. `core/strategy/multi_timeframe.py` — 타임프레임 동기화 엔진.
> **기존 재사용:** `core/adapters/toss/rest.py` `get_candles()` (T055), `core/strategy/engine.py` (T012).

- [x] **T069** CCI 지표 계산 모듈 (`core/strategy/indicators/cci.py`)
  - 계산 공식 (스펙 1.1절): `TP = (high + low + close) / 3` → `SMA(20)` → `MD(20)` → `CCI = (TP - SMA) / (0.015 * MD)`
  - `calculate_cci(candles: list[Candle], period: int = 20) -> list[float]`
    - **반환 계약:** 반환 길이 = `len(candles) - (period - 1)`. `len(candles) < period`이면 `[]` 반환 (예외 미발생).
    - **⚠️ MD=0 가드 필수:** `MD < 1e-9`이면 `0.0`을 해당 봉에 기록 + `logger.warning("CCI: MD≈0, 중립값 대체")`. `inf`/`nan` 전파 금지.
  - `calculate_cci_signal(cci_values: list[float], signal_period: int = 20) -> list[float]`
  - `detect_golden_cross(cci: list[float], signal: list[float]) -> bool`
    - **검사 기준: 최신 봉만.** `cci[-2] <= signal[-2] and cci[-1] > signal[-1]`. 길이 불일치(`len(cci) != len(signal)`) 또는 길이 < 2이면 `False` 반환 + `logger.error`.
  - `detect_dead_cross(cci: list[float], signal: list[float]) -> bool` — 동일 계약 적용
  - `get_cci_zone(cci_value: float) -> Literal["과매수강", "과매수", "중립", "과매도", "과매도강"]` — ±100/±200 기준
  - `tests/strategy/test_cci.py`: 공식 수식 검증, 골든/데드크로스 경계 케이스, 데이터 부족(period-1개) 처리, **`test_cci_flat_price` (20봉 동일 가격 → MD=0 → 전체 `0.0` 반환 검증)**

- [x] **T070** 이동평균선 & 거래량 지표 모듈 (`core/strategy/indicators/ma.py`)
  - `calculate_sma(values: list[float], period: int) -> list[float]` — 범용 SMA. 반환 길이 = `len(values) - (period - 1)`.
  - `CandleClass(StrEnum)`: `BULLISH = "bullish"`, `BEARISH = "bearish"`, `DOJI = "doji"` — 한국어 Literal 대신 StrEnum 사용 (grep·API 경계 안전)
  - `PricePosition(StrEnum)`: `ABOVE = "above"`, `BETWEEN = "between"`, `BELOW = "below"`
  - `classify_candle(open_price: float, close_price: float, threshold: float = 0.001) -> CandleClass`
  - `is_large_candle(candle: Candle, body_ratio: float = 0.6) -> bool` — 장대양봉/장대음봉 판별 (몸통 비율 = `|close-open| / (high-low)`). `high == low`이면 `False` 반환 (제로 분모 방지).
  - `is_alignment_bullish(ma5: float, ma20: float) -> bool` — 정배열 판단 (5일선 > 20일선)
  - `price_position(price: float, ma5: float, ma20: float) -> PricePosition` — 스펙 3절 포지션 분류
  - `tests/strategy/test_ma.py`: 분류 경계 케이스 (십자형 threshold, 장대 ratio, `high==low` 제로 분모)

- [x] **T071** 멀티 타임프레임 데이터 동기화 (`core/strategy/multi_timeframe.py`)
  - `TimeframeState` 데이터클래스: `candles: list[Candle]`, `cci: list[float]`, `cci_signal: list[float]`, `ma5: list[float]`, `ma20: list[float]`, `volume_ma20: list[float]`, `last_updated: datetime`, `is_resampled: bool = False`
    - `__post_init__`: `len(cci) == len(cci_signal)` 검증 → `ValueError` (배열 정렬 보장)
  - **앱 시작 시 초기화:** 일봉 최근 500일치 fetch → `pandas resample`로 주봉·월봉 생성. 60분봉은 1분봉 60개 집계. 리샘플된 상태는 `is_resampled=True` 표시. Toss API가 네이티브 주봉/월봉을 지원하는 시점에 전환.
  - `MultiTimeframeLoader`: T055 `TossRestClient.get_candles()` 활용, 4개 타임프레임 병렬 조회
    - `asyncio.gather(*tasks, return_exceptions=True)` 사용 — 개별 타임프레임 실패 시 예외 전파 없이 해당 TF는 직전 캐시 유지 + `logger.warning` 기록
    - 월봉: `interval="1d"` + resample, 주봉: `interval="1d"` + resample, 일봉: `interval="1d"`, 60분봉: `interval="1m"` + 60개 집계
    - **Toss API 제약:** 현재 `["1m", "1d"]` 두 가지만 확정 (T055). 주봉·월봉·60분봉은 일봉/분봉 리샘플링(APPROXIMATION). 네이티브 지원 시 추상화 레이어만 교체.
  - `MultiTimeframeData`: 4개 `TimeframeState` 보관, `lookup_upper(date) -> UpperTimeframeState` — 일봉 시점 기준 상위 타임프레임 CCI 상태 반환 (`TypedDict`: `monthly`, `weekly`, `sixty_min` 키)
  - **TTL 캐시:** 월봉 1시간, 주봉 30분, 일봉 5분, 60분봉 1분 — 폴링 루프의 API 과호출 방지
  - `tests/strategy/test_multi_timeframe.py`: mock `get_candles()`로 4개 타임프레임 조회·지표 계산·캐시 TTL 검증; 1개 TF 실패 시 나머지 정상 반환 확인

- [x] **T072** 타임프레임 계층 방향 판단 (`core/strategy/timeframe_judge.py`)
  - `MarketDirection(enum)`: `BULLISH`, `BEARISH`, `NEUTRAL`
  - `TimeframeJudge.assess(mtf: MultiTimeframeData) -> dict[str, MarketDirection]` — 4개 타임프레임별 방향 반환
    - **데이터 미비 처리:** `TimeframeState.candles`가 비어 있거나 리샘플 캔들 수 < period(20)이면 해당 TF → `NEUTRAL` + `logger.warning(f"{timeframe} 데이터 부족 — NEUTRAL 처리")`. 결과는 반환하되 경고 기록.
  - **스펙 8.1절 1~2단계 구현:**
    - 월봉: `cci[-1] > cci_signal[-1] AND cci[-1] > 0` → BULLISH (매매 허용), 그 외 → BEARISH (관망)
    - 주봉: `cci[-1] > cci_signal[-1]` → BULLISH, 그 외 → BEARISH
  - `is_trade_allowed(direction: dict[str, MarketDirection]) -> bool` — 월봉 BULLISH일 때만 True
    - 월봉 데이터가 아예 없어 방향을 결정할 수 없는 경우: `logger.error("월봉 데이터 없음 — 거래 불가")` + `False` 반환 (raise 대신 fail-safe)
  - `tests/strategy/test_timeframe_judge.py`: 월봉 BEARISH 시 거래 금지, 경계값(`cci == 0`), 데이터 미비 시 NEUTRAL 처리

---

## Phase 12 — 박병창 매매기법 전략 플러그인

> **목표:** `specs/trading-strategy.md` 3~8절의 박병창 매수 3원칙·매도 2원칙·장중 시그널 4유형·신뢰도 스코어링을 Strategy Plugin으로 구현한다.
> Phase 11 지표 모듈을 조합하여 실제 시그널을 생성하는 플러그인이며, T011 `Strategy(Protocol)` 인터페이스를 준수한다.
>
> **신규 파일:** `core/strategy/plugins/cci_bbc_strategy.py` — 통합 플러그인 진입점.
> **보조 모듈:** `core/strategy/plugins/bbc_buy.py`, `bbc_sell.py`, `intraday_signal.py`.

- [x] **T073** 박병창 매수 3원칙 구현 (`core/strategy/plugins/bbc_buy.py`)
  - `EntryTime(StrEnum)`: `MORNING = "morning"`, `AFTERNOON = "afternoon"`
  - `BbcBuySignal` 데이터클래스: `principle: Literal[1, 2, 3]`, `entry_time: EntryTime`, `volume_ok: bool`, `reason: str`
  - **`peak_volume` 정의:** 직전 상승 국면(최근 20봉 내 최고 거래량). `if len(candles) < 20: logger.warning(...); peak_volume = max(c.volume for c in candles)`
  - **매수 제1원칙** (5일선 위): `price > ma5`. 타이밍: 오전(`current_time < time(10, 0, 0)` 정각 기준, 시가 이하 하락 후 거래량 증가하며 재돌파) / 오후(`current_time >= time(14, 0, 0)`, 거래량 증가하며 재상승). 제외: 10시 이후 하락 전환 시.
  - **매수 제2원칙** (눌림목): `ma20 <= price <= ma5`. 조건 동시 충족: 조정 구간 거래량 `< peak_volume * 0.4`, 하락폭 50% 이내, 재상승일 거래량 급증(`> volume_ma20 * 1.5`)+양봉. 금지: 거래량 증가 음봉.
  - **매수 제3원칙** (급락 저점): `price < ma20`. 조건: 거래량 최저 후 급증(`volume > volume_ma20 * 2.0`), 양봉 또는 십자형. 금지: 거래량 증가 하락.
  - `tests/strategy/test_bbc_buy.py`: 3원칙 각 조건 경계 케이스, 금지 조건 차단 검증, `peak_volume` 20봉 미만 fallback

- [x] **T074** 박병창 매도 2원칙 구현 (`core/strategy/plugins/bbc_sell.py`)
  - `SellAction(StrEnum)`: `FULL_EXIT = "full_exit"`, `PARTIAL_30PCT = "partial_30pct"`, `PARTIAL_40PCT = "partial_40pct"`, `PARTIAL_50PCT = "partial_50pct"` — `sell_ratio: float + is_full_exit: bool` 콤보 대신 단일 StrEnum으로 교체 (invalid 조합 불가)
  - `BbcSellSignal` 데이터클래스: `principle: Literal[1, 2]`, `action: SellAction`, `reason: str`
  - **매도 제1원칙** (5일선 위): 거래량급증+음봉 → `PARTIAL_40PCT`, 거래량폭증+십자형 → `PARTIAL_30PCT`, `price < ma5 AND ma5 < ma20` → `FULL_EXIT`
  - **매도 제2원칙** (5~20일선 사이): 거래량증가+음봉 → `PARTIAL_50PCT`. 특별규칙: 20일선 직상 거래량급증+장대음봉 → `FULL_EXIT`
  - `detect_45_degree_decline(candles: list[Candle], window: int = 12) -> bool` — 장중 완만 지속 하락 감지 (선형회귀 기울기 + 거래량 분산). `len(candles) < window`이면 `False + logger.warning` (조기 판단 방지)
  - `tests/strategy/test_bbc_sell.py`: 1/2원칙 `SellAction` 매핑 정확도, 전량 매도 트리거, 45도 하락 경계 케이스, 캔들 부족 시 `False` 반환

- [x] **T075** 장중 시그널 4유형 감지 (`core/strategy/plugins/intraday_signal.py`)
  - `IntradaySignalType(StrEnum)`: `TYPE_1 = "type_1"`, `TYPE_2 = "type_2"`, `TYPE_3 = "type_3"`, `TYPE_4 = "type_4"`, `NONE = "none"` — `TYPE_45DEG` 제거 (매도 방향성 패턴으로 별도 분리)
  - `SellPattern(StrEnum)`: `NORMAL = "normal"`, `FORTY_FIVE_DEGREE = "forty_five_degree"` — T074 `detect_45_degree_decline()` 결과를 담는 독립 분류
  - **입력:** 60분봉 캔들 리스트(당일), `open_price: float`, `current_time: time`
  - **①번 유형** (강세 매수): 오전(`< 10:00`) 하락→상승 전환 후 장중 박스권 유지, 장 후반(`≥ 14:00`) 거래량 증가 + 양봉
  - **②번 유형** (매도/주의): ①번과 동일 오전 흐름 후, `≥ 14:00` 시가 하향 이탈, 위꼬리 음봉 형성
  - **③번 유형** (오후 반등): 오전 내내 하락 지속, `14:00~14:30` 이후 거래량급증 + 반등 + 시가 위 마감
  - **④번 유형** (강한 매도): 패턴A(오전 급등 → 즉시 하락, 위꼬리 장대음봉) / 패턴B(오전부터 지속 하락, 장대음봉)
  - **⚠️ Look-ahead bias 방지:** `UnconfirmedSignal(type, partial_candles)` / `ConfirmedSignal(type, candles)` 두 타입으로 분리 — `is_confirmed: bool` bool flag 대신 타입 시스템으로 강제. 장 마감(`≥ 15:30`) 전에는 `UnconfirmedSignal`만 반환.
  - `tests/strategy/test_intraday_signal.py`: 유형별 60분봉 시나리오(확정/미확정 분기), `UnconfirmedSignal` 사용처에서 `ConfirmedSignal` 전달 시 타입 오류 확인

- [x] **T076** 신뢰도 스코어링 & CCI+BBC 통합 전략 플러그인 (`core/strategy/plugins/cci_bbc_strategy.py`)
  - `ReliabilityScore` 데이터클래스: `score: int`, `breakdown: dict[str, int]`, `action: Literal["적극매수", "소극매수", "관망", "매도검토"]`
  - **스코어링 (스펙 8.3절, 8점 만점 — 양성 항목 합계 최대 8점):** 월봉GC+1, 주봉GC+1, 일봉GC+2, 60분봉GC+1, 거래량1.5배+1, ①③유형+1, 정배열+1, 일봉DC-2, 45도하락-1, ④유형-2 → 합산 → 7이상 적극매수 / 4~~6 소극매수 / 0~~3 관망 / 음수 매도검토
  - **4단계 매수 의사결정 트리 (스펙 8.1절):**
    - 1단계 월봉 CCI → 2단계 주봉 CCI → 3단계 일봉+BBC 원칙 분기 → 4단계 60분봉+장중유형+거래량 확인
  - **매도 의사결정 트리 (스펙 8.2절):** 즉시전량 OR 조건, 분할매도 조건, 보유유지 조건
  - `calculate_position_size(score: int, available_capital: float) -> float` — 반환: `0.0~1.0` 비율 (`score < 0`이면 `return 0.0` 가드, 음수 스코어의 양수 비율 반환 방지). 적극: 0.30, 소극: 0.10, 관망: 0.0.
  - **`Strategy(Protocol)` 준수:** `on_tick(tick: Tick, ctx: MarketContext) -> Signal | None` — T011 Protocol 시그니처와 일치. `generate_signal(candles, current_price)` 내부 helper는 private으로 유지.
  - **BbcBuySignal → Signal 변환 브릿지:** `_to_signal(bbc: BbcBuySignal, tick: Tick, position_ratio: float) -> Signal` — 내부 전용. `Signal(symbol=tick.symbol, side="BUY", price=tick.price, quantity_ratio=position_ratio, reason=bbc.reason)`
  - `tests/strategy/test_cci_bbc_strategy.py`: 4단계 의사결정 전체 시나리오, 스코어링 합산(양성 합계 최대 8점 검증), 분할매수 수량, `score < 0` → `position_size = 0.0`
  - `tests/integration/test_cci_bbc_roundtrip.py`: 시그널 → Risk Manager → Toss 주문 라운드트립 (MockRestClient + 스펙 11절 SK하이닉스 스냅샷)

---

## Phase 13 — 백테스트 프레임워크

> **목표:** 스펙 10절 백테스트 설계 가이드를 구현하여 CCI+BBC 전략의 과거 성과를 검증한다.
> 미래참조(look-ahead bias) 방지, 수수료·슬리피지 반영, Walk-forward 검증까지 갖춘 신뢰 가능한 백테스트 환경을 구축한다.
>
> **신규 디렉토리:** `core/backtest/` — 엔진·데이터 소스·성과 지표.
> **기존 재사용:** T055 `get_candles()`, T071 `MultiTimeframeLoader`, Phase 12 전략 플러그인.

- [x] **T077** 백테스트 엔진 기반 (`core/backtest/engine.py`)
  - `BacktestEngine`: `strategy: Strategy`, `data_source: BacktestDataSource`, `commission_rate: float = 0.015 / 100`, `tax_rate: float = 0.18 / 100`, `slippage_bps: float = 2.0`
  - **수수료 정책:** 매수 수수료 0.015%, 매도 수수료 0.015% + 증권거래세 0.18% = 매도 총 0.195%. 각각 해당 거래 측에만 부과 (매도세는 매도 시에만).
  - 일봉 기준 시뮬레이션 루프 — 각 일봉 시점마다 상위 타임프레임(월/주) 상태 룩업 (`MultiTimeframeData.lookup_upper()`)
  - **미래참조 방지:** 신호 발생 다음 봉 시가(`next_open`)에 체결. 당일 장 마감 후 신호 확정.
  - 분할 매수/매도 포지션 비율 관리 (0~100% 비율 단위 시뮬레이션, 전량 단위 금지)
  - `BacktestResult`: `trades: list[Trade]`, `equity_curve: list[float]`, `metrics: PerformanceMetrics`, `unfilled_signals: list[Signal]` — 마지막 봉에서 시그널이 발생했으나 다음 봉이 없어 미체결된 시그널 목록
  - `tests/backtest/test_engine.py`: 미래참조 방지 검증, 매수·매도 수수료 분리 계산 정확도, 포지션 비율 관리, 마지막 봉 미체결 시그널 `unfilled_signals` 포함 확인

- [x] **T078** 성과 지표 계산 (`core/backtest/metrics.py`)
  - `PerformanceMetrics`: `win_rate: float`, `profit_loss_ratio: float`, `mdd: float`, `sharpe_ratio: float`, `total_trades: int`, `annualized_return: float`
  - `calculate_mdd(equity_curve: list[float]) -> float` — 최대낙폭 (고점 대비 최저점 비율)
  - `calculate_sharpe(returns: list[float], risk_free: float = 0.035) -> float` — 연환산 샤프지수 (국고채 3.5% 기준)
  - `tests/backtest/test_metrics.py`: MDD·샤프지수 수식 검증, 거래 0건 엣지 케이스

- [x] **T079** Toss 캔들 데이터 소스 & 캐싱 (`core/backtest/toss_data_source.py`)
  - `BacktestDataSource(Protocol)`: `get_candles(symbol: str, interval: str, count: int = 100, before: str | None = None, adjusted: bool = True) -> list[Candle]` — T055 `TossRestClient.get_candles()` 시그니처와 정렬 (start/end 날짜 파라미터 아님)
  - `TossBacktestDataSource`: T055 `get_candles()` 직접 위임 + SQLite 캐싱 (`~/.quanteo/backtest_cache.db`, TTL 24시간). 날짜 범위가 필요한 경우 `before` 파라미터를 이동하며 여러 번 호출하는 어댑터 메서드 `fetch_range(symbol, interval, start_date, end_date)` 제공 (캐시는 pre-backtest 역사 데이터 전용 — 라이브 시세 캐시와 분리).
  - `CSVBacktestDataSource`: 로컬 CSV 파일 소스 (오프라인 테스트·반복 최적화용)
  - `tests/backtest/test_data_source.py`: 캐시 히트/미스, API 장애 시 캐시 폴백, `fetch_range` → 여러 번 `get_candles()` 호출 조합 검증

- [x] **T080** Walk-Forward 검증 (`core/backtest/walk_forward.py`)
  - `WalkForwardValidator`: `in_sample_months: int = 12`, `out_sample_months: int = 3`
  - 인샘플 기간으로 파라미터 탐색 → 아웃샘플로 성과 검증 반복
  - **과최적화 감지:** 인샘플 대비 아웃샘플 샤프지수 저하율 30% 초과 시 경고
  - `tests/backtest/test_walk_forward.py`: 기간 분리 정확도, 과최적화 감지 임계값 검증

- [x] **T081** 헤드앤숄더 패턴 감지 (보조 신호, `core/strategy/indicators/head_shoulders.py`)
  - **적용 타임프레임:** 주봉 (스펙 7절)
  - `detect_head_shoulders(candles: list[Candle]) -> HeadShouldersResult | None`
  - `HeadShouldersResult`: `pattern_type: Literal["하락전환", "상승전환"]`, `right_shoulder_idx: int`, `neckline: float`, `volume_confirms: bool`
  - 하락 전환 조건: 오른쪽 어깨 거래량 감소 + 직전 하락폭 50% 미달 양봉 → 전량 매도 신호
  - **Override 규칙:** 헤드앤숄더(하락전환) 감지 시 — 신뢰도 스코어 무관하게 즉시 전량 매도 override. `CcibbcStrategy.on_tick()`에서 `detect_head_shoulders()` 결과를 스코어링보다 먼저 체크.
  - 상승 전환(역헤드앤숄더): 거래량 급증 + 장대양봉으로 왼쪽 고점 돌파 → 추세 상승 신호
  - `tests/strategy/test_head_shoulders.py`: 패턴 감지 경계 케이스, 거래량 조건 충족/불충족, override 시 스코어 무시 검증

- [x] **T082** 백테스트 Control API 엔드포인트 (`core/api/backtest.py`)
  - `POST /backtest/run` — 요청: `{symbol, start_date, end_date, strategy_params}` → `run_id` 반환 (비동기 실행)
  - `GET /backtest/results/{run_id}` — 결과: `PerformanceMetrics` + 거래 내역 + 에쿼티 커브
  - `GET /backtest/status/{run_id}` — 실행 상태 (`running` / `completed` / `failed`)
    - 전략은 이동평균 교차(`MACrossStrategy`) 고정. `strategy_params`: `fast_period`(기본 5)·`slow_period`(기본 20)
    - 초기 자본 1,000만원으로 전액 매수·전량 매도. 비용은 국내 수수료·거래세율 적용. 확정되지 않은 당일 봉은 제외
  - SQLite `backtest_runs` 테이블에 결과 영속화
  - `tests/api/test_backtest.py`: 비동기 실행, 상태 조회, 결과 파싱 검증

- [x] **T083** 대시보드 전략 모니터링 UI (`dashboard/src/pages/Strategy.tsx`)
  - **CCI 현황 패널:** 4개 타임프레임 CCI 값·시그널·골든/데드크로스 상태 (스펙 11절 스냅샷 형태)
  - **신뢰도 스코어 게이지:** 0~~8점 + 항목별 breakdown (7이상 녹색·4~~6 노랑·음수 빨강)
  - **실시간 시그널 알람:** `/stream` WS 구독 → 매수/매도 시그널 발생 시 토스트 알람
  - **포지션 현황:** 분할 매수/매도 비율 진행 바 (1차 30% → 2차 50% 등)
  - **백테스트 실행 UI:** 기간·종목 입력 → 결과(승률·MDD·샤프) 카드 표시
  - **킬스위치 버튼:** 클릭 시 `POST /control/kill` 호출 확인 다이얼로그 포함
  - `tests/dashboard/Strategy.test.tsx`: CCI 패널 렌더링, WS 시그널 수신 → 토스트 표시, 킬스위치 버튼 클릭 → API 호출 확인

---

---

## Phase 14 — 프론트엔드 디자인 시스템 정비

> **목표:** `PRODUCT.md` + `DESIGN.md`에 정의된 _The Silent Exchange_ 디자인 원칙을 코드에 반영한다.
> 현재 구현에서 발견된 스펙 위반 항목 수정, WCAG 2.1 AA 접근성 기준 충족, 토큰 시스템 공식화.
>
> **영향 범위:** `dashboard/src/` 전체.
> **설계 근거:** [`PRODUCT.md`](../PRODUCT.md), [`DESIGN.md`](../DESIGN.md), [`DESIGN system: The Silent Exchange`]

- [x] **T084** CSS 커스텀 프로퍼티 토큰 공식화 (`dashboard/src/index.css`)
  - `@layer base`에 `:root` 블록 추가 — 현재 `tailwind.config.js` hex 값을 CSS 변수로 이관
    ```css
    --color-space-black: #0f1117;
    --color-midnight-panel: #1a1d27;
    --color-structural-line: #2a2d3a;
    --color-signal-blue: #3b82f6;
    --color-signal-blue-deep: #2563eb;
    --color-live-green: #22c55e;
    --color-alert-red: #ef4444;
    --color-caution-amber: #f59e0b;
    --color-ghost-gray: #6b7280;
    --color-ink-white: #f1f5f9;
    ```
  - `tailwind.config.js` 컬러 값을 `var(--color-*)` 참조로 교체 (이중 정의 제거)
  - `--z-dropdown: 10; --z-sticky: 20; --z-modal-backdrop: 30; --z-modal: 40; --z-toast: 50; --z-tooltip: 60;` 시맨틱 z-index 스케일 정의
  - `SignalToasts` `z-50` → `z-[var(--z-toast)]` 적용
  - 테스트: Tailwind 빌드가 CSS 변수 참조로 정상 컴파일되는지 확인

- [x] **T085** `SignalToast` Flat-by-Default Rule 위반 수정 (`dashboard/src/pages/Strategy.tsx`)
  - `shadow-lg` 제거 — **DESIGN.md 4절 "The Flat-by-Default Rule"** 위반
  - 대신 `border` opacity를 `/40 → /60`으로 올려 가시성 확보
  - `animate-fade-in` 클래스 → Tailwind `animate-[fadeIn_0.2s_ease-out]` + 해당 keyframe을 `index.css`에 정의
  - `@media (prefers-reduced-motion: reduce)` 대안: `animate-none opacity-100` (즉시 표시)
  - 테스트: BUY/SELL 토스트 시각 확인 + DevTools에서 reduced-motion 강제 적성 → 애니메이션 없이 나타나는지 확인

- [x] **T086** 전체 인터랙티브 요소 `focus-visible` 스타일 시스템 (`dashboard/src/`)
  - **WCAG 2.1 AA SC 2.4.7** 준수 — 키보드 포커스가 화면에 보여야 한다
  - `index.css` `@layer base`에 전역 기본 포커스 링 정의:
    ```css
    :focus-visible {
      outline: 2px solid var(--color-signal-blue);
      outline-offset: 2px;
    }
    ```
  - `BacktestPanel` 입력 필드 `focus:outline-none` → 제거 (전역 스타일 활용), `focus:border-accent` 유지
  - `ControlPanel` 버튼 3종 — 각 버튼 색상에 맞는 `focus-visible:outline` 추가:
    - Pause: `focus-visible:outline-caution-amber`
    - Resume: `focus-visible:outline-live-green`
    - Kill: `focus-visible:outline-alert-red`
  - 탭 네비게이션 버튼 `focus-visible:outline-signal-blue` 추가
  - `KillSwitchButton` focus-visible 스타일 추가
  - 테스트: 모든 인터랙티브 요소를 키보드(Tab)로 순회하며 포커스 링 확인

- [x] **T087** `ConfirmDialog` 접근 가능한 확인 모달 컴포넌트 (`dashboard/src/components/ConfirmDialog.tsx`)
  - `window.confirm()` 2곳 교체 — **`ControlPanel.tsx`**(3액션), **`Strategy.tsx` `KillSwitchButton`**
  - HTML `<dialog>` 요소 기반 구현 (Tailwind 포털 불필요, native dialog API 활용)
  - Props: `open: boolean`, `title: string`, `message: string`, `confirmLabel: string`, `confirmVariant: 'warning' | 'danger'`, `onConfirm: () => void`, `onCancel: () => void`
  - Kill 액션은 `confirmVariant='danger'` → 확인 버튼을 alert-red 스타일로
  - `role="alertdialog"`, `aria-labelledby`, `aria-describedby` 속성
  - ESC 키로 취소, 배경 클릭으로 취소
  - 포커스 트랩: dialog 열릴 때 확인/취소 버튼에 포커스, 닫힐 때 trigger 버튼으로 복귀
  - `@media (prefers-reduced-motion: reduce)` 적용
  - 테스트: `Strategy.test.tsx` — 킬스위치 클릭 → dialog 열림 → 확인 → API 호출, ESC → dialog 닫힘 + API 미호출

- [x] **T088** `prefers-reduced-motion` 전역 지원 (`dashboard/src/index.css`)
  - `StreamLog` 연결 표시 `animate-pulse` — reduced-motion 시 정적 표시
  - `index.css`에 전역 규칙 추가:
    ```css
    @media (prefers-reduced-motion: reduce) {
      *,
      *::before,
      *::after {
        animation-duration: 0.01ms !important;
        animation-iteration-count: 1 !important;
        transition-duration: 0.01ms !important;
      }
    }
    ```
  - `StatusBar` 연결 상태 점 `animate-pulse` → reduced-motion 시 정적 색상만 표시
  - 테스트: DevTools에서 `prefers-reduced-motion: reduce` 강제 → 모든 애니메이션 정지 확인

- [x] **T089** `CciPanel` 중첩 카드 패턴 제거 (`dashboard/src/pages/Strategy.tsx`)
  - **DESIGN.md 5절 "Nested Cards Prohibited"** 위반: `bg-panel rounded-lg` 내부에 `bg-surface border rounded` 카드 4개
  - 4개 타임프레임 카드 → 2×2 행 레이아웃으로 교체. 각 항목은 보더로만 구분
  - 내부 아이템: 배경 제거, 상하 `py-2` + `border-b border-border last:border-0` 패턴 사용 (테이블 행과 동일한 어휘)
  - GC/DC 뱃지: `bg-surface` 배경 제거, 텍스트 색상만 유지
  - 테스트: 4개 타임프레임 CCI 값 렌더링 확인 + 중첩 배경색 부재 확인

- [x] **T090** `BacktestPanel` 메트릭 결과 레이아웃 개선 (`dashboard/src/pages/Strategy.tsx`)
  - **DESIGN.md 6절 "Don't identical card grids"** — 6칸 동일 크기 카드 그리드 (`bg-surface border rounded p-2 text-center`) 위반
  - 6개 메트릭 → 2열 `dl`(description list) 레이아웃으로 교체:
    - 좌: 레이블(ghost-gray, label weight), 우: 값(ink-white, data-emphasis weight)
    - 행 구분: `border-b border-border last:border-0`
  - 수익률/샤프지수 양수 → live-green, 음수 → alert-red (MDD는 항상 alert-red)
  - 레이블에 단위 포함 (`MDD %`, `샤프 지수` 등)으로 수치 맥락 명확화
  - 테스트: 메트릭 값 렌더링 + 수익률 양/음수 색상 분기 확인

- [x] **T091** `ReliabilityGauge` 접근성 개선 (`dashboard/src/pages/Strategy.tsx`)
  - 색상 기반 스코어 표현에 ARIA 레이블 추가 — **The No-Ambiguity Rule** 준수
  - 프로그레스 바에 `role="progressbar"`, `aria-valuenow`, `aria-valuemin="0"`, `aria-valuemax="8"`, `aria-label="신뢰도 스코어"` 추가
  - 스코어 숫자 옆에 텍스트 상태 뱃지 추가: `7이상 → 적극매수(live-green)`, `4-6 → 소극매수(caution-amber)`, `0-3 → 관망(ghost-gray)`, `음수 → 매도검토(alert-red)`
  - breakdown 체크리스트: `✓` → `aria-hidden="true"` + `<span class="sr-only">통과</span>` 보조 텍스트
  - 테스트: score=7 → 뱃지 "적극매수" + live-green 확인, score=null → "—" 표시 확인

- [x] **T092** 킬스위치 중복 통합 (`dashboard/src/components/`, `dashboard/src/pages/Strategy.tsx`)
  - 현재: `ControlPanel.tsx`에 Kill 버튼, `Strategy.tsx`에 독립적인 `KillSwitchButton` 컴포넌트 — 동일 API 호출 로직 중복
  - `KillSwitchButton`을 `dashboard/src/components/KillSwitchButton.tsx`로 독립 파일로 추출
  - `ControlPanel`의 Kill 버튼 → 새 `KillSwitchButton` 컴포넌트로 교체 (T087 ConfirmDialog 통합 포함)
  - `StrategyPage`의 인라인 `KillSwitchButton` → import로 교체
  - Props 인터페이스: `onSuccess?: () => void`, `disabled?: boolean`, `fullWidth?: boolean`
  - 테스트: ControlPanel + StrategyPage 양쪽에서 동일 컴포넌트가 렌더링되는지, API 중복 호출 없는지 확인

---

## Phase 15 — 단일종목 레버리지/인버스 전략 플러그인

설계 근거: [`specs/trade.md`](trade.md) (SK하이닉스 등 단일종목 2배 레버리지/인버스 5분봉 매매 로직 명세서)

- [x] **T093** `core/strategy/indicators/dema.py` — EMA·DEMA 계산 + 기울기 전환(우상향/하향) 감지 함수
- [x] **T094** `core/strategy/indicators/stochastic.py` — Stochastic %K/%D 계산 + 과매수/과매도 반전 감지 함수
- [x] **T095** `core/strategy/indicators/swing.py` — 직전 고점/저점 탐색, 피봇 저점(Higher Low), 강세 다이버전스, 투매 거래량 캔들 패턴 감지
- [x] **T096** `core/strategy/plugins/leverage_inverse_conditions.py` — `LeverageInverseParams`(spec 1장 파라미터), 레버리지/인버스 진입 3-of-3 판정(`evaluate_leverage_entry`/`evaluate_inverse_entry`), 저점 신뢰도 평가(`assess_low_point`, spec 6장)
- [x] **T097** `core/strategy/plugins/leverage_inverse_strategy.py` — `LeverageInverseStrategy` (Strategy Protocol 구현). 상태머신(관망→레버리지/인버스 보유→1차 부분익절→2차 확정청산→관망 복귀, spec 4·8장). 기초자산 심볼로 지표 계산, 레버리지/인버스 상품 심볼로 주문
  - NOTE: Stochastic %K 기간은 스펙에 명시되지 않아 업계 표준(14)을 기본값으로 사용 — 실거래 전 백테스트 재검증 필요 (spec 9장)
  - NOTE: 포지션 수량은 전략 내부에서 낙관적으로 추정(체결 피드백 없음, base.py 단방향 흐름 원칙) — Risk Manager/실제 체결 수량과 괴리 가능성 있음, 운영 투입 전 검증 필요
  - 테스트: `tests/strategy/test_dema.py`, `test_stochastic.py`, `test_swing.py`, `tests/strategy/plugins/test_leverage_inverse_conditions.py`, `test_leverage_inverse_strategy.py` (56개, 전체 통과)

---

## Phase 16 — 일일 종목 추천 시스템 (Stock Miner)

> **목표:** 장 마감 후(15:40 KST) 코스피/코스닥 전 종목을 정량 필터로 압축 → 5축 스코어링으로 랭킹 →
> 상위 종목에 대해 LLM이 근거 요약을 생성해 텔레그램으로 발송한다. 매매 자동 실행은 하지 않으며,
> "워치리스트 등록"만 사용자 승인(인라인 버튼)을 거쳐 상태를 변경하는 **bounded autonomy** 패턴을 따른다.
>
> **설계 근거:** [`specs/stock-miner.md`](stock-miner.md) 전체.
> **신규 디렉토리:** `screener/` — 독립 실행 가능한 종목 발굴 서브시스템 (`info/`와 동일하게 `core/`와
> 분리된 최상위 모듈). `core/app.py`에는 통합하지 않고 별도 프로세스/엔트리포인트(`screener/main.py`)로 실행.
> **기존 재사용:** `core/notifier/TelegramNotifier`(발송 큐·재시도), `info/ai_filter/claude_filter.py`의
> Claude 호출·폴백 패턴, `info/news/dart_collector.py`의 `OpenDartReader` 연동, `info/scheduler.py`의
> `AsyncIOScheduler(timezone="Asia/Seoul")` 패턴, `core/store/`의 SQLite 스키마·마이그레이션 관례.
>
> **구현 순서:** 스펙 8절 그대로 따른다 — Screener(T099~~T101, LLM 없이 로컬 검증) → Scorer(T102~~T104,
> CSV 수동 검증) → Reporter(T105, 정량 데이터만) → Analyst(T106, LLM 요약 추가) → Scheduler(T107, 자동화) →
> 워치리스트 인터랙션(T108).

- [x] **T098** `screener/` 스캐폴드 & 의존성 추가
  - `pyproject.toml`에 추가: `pykrx` (KRX 시세·시총·PER/PBR·수급·공매도 소스). `DART`는 T057에서 이미
    `OpenDartReader` 도입 완료 — 재사용, 재설치 불필요
  - 디렉토리 스캐폴드: `screener/config/`, `screener/data/collectors/`, `screener/data/cache/`,
    `screener/pipeline/`, `screener/agents/`, `screener/notify/`, `screener/scheduler/` (`__init__.py` 포함).
    `data/cache/`는 `.gitignore`에 추가 (parquet 캐시 파일 커밋 금지)
  - `screener/config/settings.yaml` — 스펙 9절 예시 그대로 스캐폴드 (`universe`, `scoring_weights`,
    `report`, `llm` 섹션)
  - `core/config/settings.py`에 `ScreenerSettings(BaseModel)` 추가: `settings.yaml` 경로 로딩(기본
    `screener/config/settings.yaml`, `SCREENER_CONFIG_PATH` 환경변수로 재지정 가능) + `enabled: bool = False`
  - `quanteo.yaml.example`에 `screener:` 섹션 추가 — `dart.api_key`(기존 `info.dart.api_key`와 공유 여부
    결정 필요 — 동일 DART 앱키 재사용을 기본으로 함), `anthropic.api_key`, `telegram.chat_id`

- [x] **T099** `data/collectors/pykrx_client.py` — 시세·시총·밸류에이션·수급 수집
  - `PykrxClient.fetch_universe(date: str) -> pd.DataFrame`: `get_market_ohlcv`, `get_market_cap`,
    `get_market_fundamental`(PER/PBR/배당수익률) 코스피+코스닥 통합 조회
  - `fetch_investor_trading(date: str) -> pd.DataFrame`: `get_market_trading_value_by_investor` — 외인/기관
    순매수 (수급 필터 레이어용)
  - `fetch_short_balance(date: str) -> pd.DataFrame`: `get_shorting_balance_by_date`
  - **휴장일 처리:** pykrx가 빈 DataFrame 반환 시 직전 영업일로 자동 폴백 + `logger.warning`
  - **캐싱:** 시세/수급은 일별 parquet 캐시(`screener/data/cache/{date}_ohlcv.parquet` 등), 당일 캐시 존재 시
    재호출 생략
  - `tests/screener/test_pykrx_client.py`: pykrx mock으로 통합 조회·휴장일 폴백·캐시 히트 검증

- [x] **T100** `pipeline/screener.py` — 유니버스 1차 필터 (결정론적)
  - `ScreenerConfig`: `settings.yaml`의 `universe` 섹션 로딩(`min_market_cap`, `min_avg_trading_value_20d`,
    `exclude_administrative`)
  - `filter_universe(df: pd.DataFrame, config: ScreenerConfig) -> pd.DataFrame`: 관리종목·거래정지·시총·
    20일 평균 거래대금 필터 순차 적용, 각 필터 단계별 제외 종목 수 `logger.info` 기록(디버깅용)
  - **20일 평균 거래대금 계산:** `pykrx_client.fetch_universe()`로 최근 20 거래일 조회 후 평균
  - 입력 ~2000개 → 출력 ~50개 수준으로 압축 (스펙 2절 목표치, 하드코딩 임계값 아님 — 설정 기반)
  - `tests/screener/test_screener.py`: 각 필터 조건 경계 케이스, 필터 후 종목 수 로깅 검증

- [x] **T101** Phase 1 로컬 검증 스크립트 (`screener/scripts/verify_screener.py`)
  - CLI: `uv run python -m screener.scripts.verify_screener --date 2026-07-21` — 유니버스 필터 결과를
    콘솔/CSV로 출력 (LLM·텔레그램 미사용, 순수 파이프라인 검증)
  - 스펙 8절 "Phase 1" 완료 기준: LLM 없이 로컬 실행으로 필터링 결과 수동 확인 가능해야 함

- [x] **T102** `data/collectors/dart_client.py` — 재무제표 & 공시 수집
  - `DartClient.fetch_financials(corp_code: str, years: int = 3) -> FinancialStatement`: `OpenDartReader`로
    최근 3개년 매출·영업이익·순이익·부채·유동자산/부채·영업활동현금흐름 조회 (T060
    `info/news/dart_collector.py`와 동일한 `OpenDartReader` 인스턴스 재사용 패턴, 단 조회 대상은 전체
    유니버스로 확장)
  - `fetch_recent_disclosures(corp_code: str, days: int = 30) -> list[Disclosure]`: 자사주 취득/처분·
    유상증자·주요계약·실적 정정 등 필터링 (T060의 `report_tp` 필터 로직 재사용)
  - **분기 캐시:** 재무제표는 `screener/data/cache/{corp_code}_financials_{quarter}.parquet`, 갱신일 체크
    후 캐시 히트 시 API 미호출 (분기당 1회만 갱신, 스펙 4.4절)
  - **API 장애 처리:** `OpenDartReader` 예외 시 `logger.error` + 해당 종목 스코어링에서 재무 축 `None`
    처리(전체 파이프라인 중단 금지) — T060과 동일한 장애 격리 원칙. 단, 재무제표가 빈 종목이 30%를
    넘으면 `DailyJob`이 추천을 중단하고 Telegram으로 알린다
  - `tests/screener/test_dart_client.py`: 분기 캐시 히트/미스, API 예외 시 격리 처리 검증

- [x] **T103** `pipeline/scorer.py` — 5축 스코어링 (성장성/수익성/현금흐름/재무안정성/상대가치)
  - `SectorPercentileScorer`: 섹터 내 percentile 기반 1~5점 산출 공통 헬퍼 (`scipy.stats.rankdata` 또는
    `pandas.rank(pct=True)`)
  - `score_growth(df) -> pd.Series`: 매출 YoY, 영업이익 YoY, EPS YoY — 최근 분기 vs 전년동기
  - `score_profitability(df) -> pd.Series`: ROE, 영업이익률, 영업이익률 3분기 추세 기울기
  - `score_cashflow(df) -> pd.Series`: 영업활동현금흐름/순이익 비율, FCF 전환율(`FCF = 영업CF - CapEx`)
  - `score_stability(df) -> pd.Series`: 부채비율, 유동비율, 이자보상배율 + Altman Z-Score 병기(보조 지표,
    스코어 미반영)
  - `score_valuation(df) -> pd.Series`: PER/PBR/PSR/EV-EBITDA 섹터 대비 + 자체 5년 밴드 위치, **역방향
    정규화**(낮을수록 고득점)
  - **재무 데이터 결측 처리:** T102에서 `None` 처리된 종목은 해당 축 스코어를 섹터 중앙값(3점)으로
    대체 + `logger.warning` (전체 제외 대신 중립값 부여 — 다른 4축으로 랭킹 가능하도록)
  - `calculate_weighted_score(scores: pd.DataFrame, weights: dict) -> pd.Series`: `settings.yaml`
    `scoring_weights` 기반 가중합 (기본 균등 20%씩)
  - `tests/screener/test_scorer.py`: 5축 각 계산식 검증, 역방향 정규화(밸류에이션) 방향성 확인, 결측치
    중앙값 대체 검증

- [x] **T104** `pipeline/ranker.py` — 랭킹 산출 + 필터 레이어(수급/기술/모멘텀)
  - `rank_top_n(scored_df: pd.DataFrame, top_n: int = 50) -> pd.DataFrame`: 가중합 스코어 기준 상위
    30~50개 + 원본 지표값 반환
  - **필터 레이어(스코어 미합산, 부가 정보 전용, 스펙 5절):**
    - `foreign_institution_streak(df) -> pd.Series`: 외인+기관 동반 순매수 연속일수 (T099
      `fetch_investor_trading()` 활용)
    - `volume_surge_ratio(df) -> pd.Series`: 거래량 급증 배수(20일 평균 대비)
    - `earnings_surprise_flag(df) -> pd.Series`: 최근 실적 서프라이즈 여부
    - `has_recent_disclosure(df) -> pd.Series`: T102 `fetch_recent_disclosures()` 발생 여부
  - 동점자(가중합 스코어 동일) 우선순위: 수급 연속일수 → 거래량 급증 배수 순으로 정렬
  - `tests/screener/test_ranker.py`: 랭킹 정렬 정확도, 동점자 우선순위, 필터 레이어 값이 최종 스코어에
    영향을 주지 않음을 검증(회귀 방지)

- [x] **T105** `notify/telegram_reporter.py` — 정량 데이터 리포트 발송 (LLM 요약 없음)
  - `ScreenerNotifier`: `core/notifier/TelegramNotifier`를 **생성자 주입**으로 받아 래핑 (T062
    `InfoNotifier`와 동일한 중복 구현 금지 원칙)
  - `send_daily_report(ranked: pd.DataFrame, top_n: int = 10)`: 스펙 7.2절 포맷에서 LLM 요약 항목
    (`💡`, `✅`, `⚠️`) 제외한 정량 데이터만 발송 — 순위·스코어·핵심 지표(PER, 수급)
  - **발송 실패 처리:** T062와 동일한 지수 백오프 3회 재시도 → dead-letter queue 정책 재사용
  - 스펙 8절 "Phase 3" 완료 기준: LLM 요약 없이 정량 데이터만으로 텔레그램 발송 확인
  - `tests/screener/test_telegram_reporter.py`: MockTelegramNotifier로 포맷 스냅샷 검증

- [x] **T106** `agents/analyst_agent.py` — LLM 근거 요약 생성 (Claude API)
  - `StockSummary` 데이터클래스(스펙 6절 JSON 스키마 그대로): `ticker`, `name`, `one_line_thesis`,
    `protips: list[str]`, `risk_flags: list[str]`, `score_breakdown: dict[str, int]`
  - `AnalystAgent.summarize(stock: RankedStock, disclosures: list[Disclosure]) -> StockSummary`: Claude API
    호출(`settings.yaml` `llm.model`, `llm.max_tokens_per_stock`), **출력 JSON 강제**(structured output 또는
    프롬프트 지시 + JSON 파싱)
  - **프롬프트 제약(스펙 6절 필수):** "사실 요약만 생성, 매수/매도 판단 문구 금지"를 시스템 프롬프트에
    명시. 응답에 매수/매도/투자권유 표현 포함 시 후처리 필터로 재검증(간단 키워드 블록리스트) 후
    위반 시 `risk_flags`에 `[REVIEW REQUIRED]` 추가하고 해당 문장 제거
  - **API 실패 폴백:** T058 `ClaudeFilter`와 동일한 2단 폴백 원칙 — Claude 실패 시 정량 데이터만으로
    `one_line_thesis` 대체 문구("정량 지표 기준 상위 랭크") 생성, 무음 누락 금지
  - 호출 대상은 T105 Reporter가 이미 걸러낸 상위 N개(기본 10개)로 한정 — 비용 통제
  - 스펙 8절 "Phase 4" 완료 기준: 정량 리포트에 LLM 요약 항목 추가
  - `tests/screener/test_analyst_agent.py`: JSON 파싱 검증(httpx/anthropic mock), 매수/매도 문구 차단
    필터 검증, API 실패 시 폴백 문구 생성 검증

- [x] **T107** `scheduler/daily_job.py` — 전체 파이프라인 오케스트레이션 + 크론 등록
  - `DailyJob.run(date: str | None = None)`: T099~~T106 파이프라인 순차 실행
    (Collector → Screener → Scorer → Ranker → AnalystAgent → Reporter)
  - **⚠️ 타임존 필수:** `AsyncIOScheduler(timezone="Asia/Seoul")` — T067과 동일 원칙(미설정 시 UTC로 9시간
    밀려 실행)
  - `CronTrigger(hour=15, minute=40)` KST, 평일만(`day_of_week="mon-fri"`) — 장 마감 후 트리거
  - **재시도 정책:** 파이프라인 전체 실패 시(수집 API 장애 등) 지수 백오프 3회 재시도, 소진 시
    `ScreenerNotifier`를 통해 별도 에러 알림 발송(정상 리포트와 구분되는 `🚨 파이프라인 실패` 메시지)
  - `misfire_grace_time=300, coalesce=True` 설정 (T067과 동일)
  - `screener/main.py`: `DailyJob` + 스케줄러 wiring, 독립 프로세스 엔트리포인트(`uv run python -m
screener.main`). `core/app.py`와는 별도 프로세스로 기동 (info/main.py와 동일한 독립 실행 패턴)
  - `tests/screener/test_daily_job.py`: 크론 표현식·타임존 검증, 파이프라인 실패 시 재시도·에러 알림
    발송 검증, 개별 단계 mock으로 전체 흐름 검증

- [x] **T108** 워치리스트 등록 인터랙션 (bounded autonomy)
  - `core/store/` `watchlist` 테이블 추가(`symbol`, `name`, `added_at`, `source: Literal["screener"]`,
    `score_snapshot: dict`) — 기존 마이그레이션 관례(T006) 준수
  - `screener/notify/callback_handler.py`: aiogram `CallbackQueryHandler` — 리포트 메시지의 "워치리스트
    등록" 인라인 버튼 콜백 처리
  - 콜백 데이터에 `ticker` 인코딩(`watchlist_add:{ticker}`) → 핸들러가 T108 신규 테이블에 upsert
  - "상세보기" 버튼: 해당 종목의 `StockSummary` 전체 JSON을 별도 메시지로 재발송(스코어 breakdown +
    risk_flags 전체)
  - "무시" 버튼: 별도 상태 변경 없음(로그만 기록, 스펙 7.3절 — 정보 제공 목적이므로 무시 액션은
    부작용 없음이 원칙)
  - **자동 매매 연동 금지 명시:** 워치리스트 등록은 상태 기록만 수행 — `core/execution/` Order
    Executor 호출 경로 없음 (스펙 7.3절 경계 준수, 실수로라도 자동 매매와 연결되지 않도록 모듈 경계
    분리 유지)
  - `tests/screener/test_callback_handler.py`: 콜백 파싱·upsert 검증, "무시" 버튼 상태 미변경 검증,
    Order Executor import 부재 정적 검증(경계 위반 회귀 방지)

- [x] **T109** 통합 테스트 & 문서 갱신
  - `tests/screener/test_integration_pipeline.py`: Collector→Screener→Scorer→Ranker→AnalystAgent→Reporter
    엔드투엔드 (pykrx/DART/Claude/Telegram 전부 mock)
  - `tests/screener/test_integration_degraded.py`: DART API + Claude API 동시 장애 시 파이프라인이
    정량 데이터만으로 리포트 발송까지 완주하는지 검증(무음 실패 금지 원칙, T058/T102 폴백 조합)
  - `specs/2026-06-18-quanteo-architecture.md` 갱신: Phase 16 종목 발굴 서브시스템 섹션 추가(`info/`와의
    관계 — 완전 독립 프로세스, 매매 코어 미연동 명시)
  - `quanteo.yaml.example` 최종 정비: `screener:` 전체 섹션 완성
  - `CLAUDE.md` 구현 상태표에 Phase 16 행 추가

---

## Phase 17 — 종목 상세 차트 페이지

> **목표:** 종목을 선택하면 캔들(가격) 차트를 볼 수 있는 화면을 대시보드에 추가한다.
> **설계 근거:** [`specs/stock-detail-chart-page.md`](stock-detail-chart-page.md).
>
> **설계 문서 대비 정정 사항 (구현 착수 전 확인 완료):**
>
> - 설계 문서가 참조하는 `specs/investor-flow-chart.md`와 "Phase 16 T103"(투자자 수급
>   엔드포인트 근거)은 실제 저장소에 존재하지 않는다(작업 디렉토리·git 히스토리 모두 없음).
>   Phase 16 T098~T109는 전부 종목 추천 스크리너(Stock Miner) 관련 태스크이며 프론트엔드나
>   `GET /api/investor-flow`와 무관하다. **따라서 이번 Phase는 가격 차트만 다루고
>   InvestorFlowPanel(하단 수급 패널) 연동은 범위에서 제외한다** — 사용자 확인 완료.
> - 설계 문서가 "이미 분리돼 있다"고 서술한 `MARKET_DATA_CHART` 스로틀러 그룹은 코드에
>   존재하지 않는다. `TossRestClient.get_candles()`는 현재 `_request_market()`을 통해 기존
>   `_market_throttler`(시세·잔고 공용, 5 cps)를 그대로 사용한다. `CLAUDE.md`의 Rate Limit
>   규칙은 `MARKET_DATA`/`ORDER` 버킷 분리만 요구하므로, 실제 폭주가 관측되기 전까지는
>   차트 전용 버킷을 신설하지 않는다(T110 참고).
> - 캔들 API(`TossRestClient.get_candles()`, `core/adapters/toss/rest.py:925`)는 이미 구현돼
>   백테스트 등에서 사용 중이지만, Control API에는 이를 노출하는 라우트가 아직 없다 —
>   T110에서 신규로 추가한다.

- [x] **T110** `core/api/routes/candles.py` — `GET /candles` 프록시 라우트 (신규 파일)
  - `core/api/models.py`에 `CandleItem`(timestamp, open, high, low, close, volume), `CandleList`
    (items) 응답 모델 추가
  - `GET /candles?symbol=005930&interval=1d&count=100&before=&adjusted=true` — `interval`은
    `Literal["1m", "1d"]`로 검증(그 외 값은 422), `count`는 `Query(..., le=200)`로 상한 적용
  - `container.broker`가 `None`이면 503 (`market.py`의 기존 브로커 부재 처리 패턴 재사용)
  - `TossRestClient.get_candles()` 호출, 예외 시 502 (`market.py`의 기존 예외 처리 패턴 재사용)
  - 신규 스로틀러 버킷은 만들지 않음 — 기존 `_market_throttler` 공유(위 정정 사항 참고)
  - `core/api/app.py`에 `app.include_router(candles.router, tags=["차트"])` 등록
  - `tests/api/test_candles.py`: 정상 응답 파싱, `interval` 검증(422), `count` 상한, 브로커
    `None` → 503, 어댑터 예외 → 502

- [x] **T111** `dashboard/src/components/TabNav.tsx` — Tab Navigation 최초 구현 + `App.tsx` 통합
  - `DESIGN.md` §5 "Tab Navigation" 스펙(현재 문서만 존재, 구현 없음) 최초 구현: active
    `border-accent text-white`, inactive `border-transparent text-muted hover:text-white`
  - `App.tsx` 최상단에 탭 2개 추가 — **"운용현황"**(기존 렌더링 내용 전부 이동) /
    **"종목상세"**(T114에서 채울 placeholder). 탭 상태는 로컬 `useState`, 신규 의존성 없음
  - `StatusBar`는 탭 밖 공통 영역에 유지(탭 전환과 무관하게 봇 상태 인지 유지, `PRODUCT.md`
    "화면 전환보다 현재 상태 파악이 우선" 원칙)
  - 키보드 접근성: `focus-visible:outline-signal-blue` (T086 패턴 재사용)
  - `tests/components/TabNav.test.tsx`: 탭 클릭 시 콘텐츠 전환, active 스타일 클래스 검증,
    키보드 포커스 확인

- [x] **T112** `lightweight-charts` 도입 + `PriceChart` 컴포넌트
  - `dashboard/package.json`에 `lightweight-charts` 의존성 추가(`npm install`)
  - `dashboard/src/components/chart/PriceChart.tsx` — `useRef` + `useEffect`로 `createChart()`
    래핑(언마운트 시 `chart.remove()`), 캔들 시리즈 + 거래량 시리즈를 같은 시간축의 별도
    pane으로 구성
  - 색상 매핑(설계 문서 §3): 상승 `#22c55e`(live-green), 하락 `#ef4444`(alert-red), 배경
    투명, 그리드 `#1f2630`(graphite-line), 크로스헤어 `#10b981`(emerald-signal), 거래량
    `#6b7280`(ghost-gray)
  - 크로스헤어 호버 시 OHLC 수치 텍스트 툴팁 노출 — 캔들 색상만으로 등락을 구분하는 것에
    대한 No-Ambiguity Rule 예외의 접근성 완화책(T115에서 `DESIGN.md`에 근거 기록)
  - `dashboard/src/api/candles.ts` — `GET /api/candles` 클라이언트
  - `dashboard/src/hooks/useCandles.ts` — `symbol`/`interval` 변경 시 재조회, 폴링 없음(수동
    갱신)
  - `tests/hooks/useCandles.test.ts`: symbol/interval 변경 시 재요청 검증(fetch mock).
    `tests/components/chart/PriceChart.test.tsx`: 컨테이너 렌더 + 언마운트 시 `chart.remove()`
    호출 검증

- [x] **T113** `SymbolQuickPick` / `IntervalToggle` 컴포넌트
  - `dashboard/src/components/chart/SymbolQuickPick.tsx` — `useStockNames` 캐시(App.tsx에서
    이미 사용 중)를 재사용한 최근/보유 종목 chip 리스트 + 종목코드 직접 입력
    (`Strategy.tsx` `BacktestPanel`의 `<input placeholder="005930">` 패턴 재사용)
  - `dashboard/src/components/chart/IntervalToggle.tsx` — 1분봉/일봉 토글(Toss가 지원하는
    두 interval만 노출, 5분봉·주봉 등 존재하지 않는 옵션 없음)
  - `tests/components/chart/SymbolQuickPick.test.tsx`,
    `tests/components/chart/IntervalToggle.test.tsx`: chip 클릭 시 symbol 변경 콜백, 코드
    직접 입력 유효성(6자리 숫자), 토글 전환 검증

- [x] **T114** `dashboard/src/pages/StockDetail.tsx` — 종목상세 페이지 조립
  - `SymbolQuickPick` + `IntervalToggle` + `PriceChart`를 기존 `Panel` 컴포넌트 안에 조합
    (`Nested Cards Prohibited` 규칙 준수 — 차트는 Panel 콘텐츠지 별도 패널이 아님)
  - `App.tsx` "종목상세" 탭(T111 placeholder)을 이 페이지로 교체
  - 초기 상태(종목 미선택): 안내 텍스트만 표시. 종목 선택 시 `useCandles` 트리거
  - **범위 제외:** 하단 수급(InvestorFlowPanel) 연동은 `GET /api/investor-flow` 백엔드가
    없어 이번 Phase에서 제외(위 정정 사항 참고) — 별도 Phase에서 그 백엔드부터 설계
  - 수동 QA: `npm run dev`로 실행해 종목 선택 → 차트 로드 → interval 전환 → 재조회까지
    브라우저에서 직접 확인

- [x] **T115** `DESIGN.md` 갱신
  - §5 Components에 "Price Chart (Candlestick)" 항목 추가 — T112 색상 매핑 표 + "No-Ambiguity
    Rule의 의도된 예외"임을 명시(캔들 등락은 색상으로만 구분하는 업계 표준 관행, 호버
    툴팁이 접근성 완화책이라는 근거 포함)
  - 기존 "Tab Navigation" 스펙(§5)에 "최초 구현: T111" 각주 추가, 실제 구현 후 클래스명 등
    문법 차이가 있으면 반영

---

## 자동 매도 연결 (PR #84 리뷰 후속)

`--with-trading`이면 `core/execution/holding_sell_monitor.py`가 1분마다 보유 종목의 일봉을 조회해
매도 규칙을 판단하고 `RiskManager.evaluate()` → `OrderExecutor.submit()`으로 주문한다. 대상은
`quanteo.yaml`의 `trading.auto_sell_symbols`에 적은 종목뿐이며 기본값은 없음이다.

- [x] 미체결 매도가 있는 종목의 중복 매도 방지 (주문 직전에 브로커의 미체결 주문 확인)
- [x] 매도 수량을 매도 가능 수량(`get_sellable_quantity`)으로 제한
- [x] 분할 매도 하루 1회 제한을 DB(`partial_sells`)에 기록하고 재시작 후 복원 — 브로커가 명확히
  거절했을 때만 지우고, 타임아웃처럼 결과를 모르면 접수된 것으로 본다
- [x] 일일 주문 한도(`max_daily_orders`)는 매수에만 적용
- [x] 거부된 매도 시그널을 로그와 알림으로 노출
- [x] 당일 거래량 확보 — 현재가 대신 당일 일봉의 누적 거래량을 쓴다

남은 과제:

- [ ] 지정가(시그널 시점 가격) 매도가 체결되지 않으면 그대로 남고, 그동안 추가 매도도 하지 않는다 —
  일정 시간 후 취소·재주문할지 결정
- [ ] ④번·②번 유형, 45도 하락(장중 봉)과 헤드앤숄더(주봉)는 실주문에서 제외 —
  `CciBbcStrategy`는 봉 종류를 구분하지 않으므로 맞는 봉을 공급한 뒤 연결
- [ ] `RiskManager.check_exit()`(손절 -5%·익절 +15%) 미연결
- [ ] 자동 매수 미연결. `MultiTimeframeLoader`는 일봉 500개·1분봉 3,600개를 한 번에 요청하지만
  Toss는 200개까지만 허용해 400 오류가 난다 (페이지 나눠 조회 필요)
- [ ] 해외 주문의 노출·종목 한도 통화 환산 — 한도는 원화인데 `signal.price`는 달러라 한도가 사실상 적용되지 않는다
- [ ] 체결 알림 누락 — `OrderHistorySyncFeed`(60초)가 `OrderSyncFeed`(30초)보다 먼저 봇 주문을 종료
  상태로 바꾸면 체결·취소 알림이 오지 않는다 (주문내역은 정확하다)
- [x] 1억원 이상 매도 허용 — 매도 주문에만 `confirmHighValueOrder: true`를 보낸다. 30억원 이상은 이
  값과 무관하게 Toss가 거절한다(422)
- [ ] 미국 소수점 보유분의 소수 부분 청산 — 지정가로 정수 주만 팔아 5.5주 중 0.5주가 남는다. Toss는
  소수점 수량을 시장가 매도에만 허용한다
- [ ] 1주 미만 소수점 보유분의 청산 — 비율 매도는 거부되고 `check_exit()`는 `ValueError`가 난다

---

## 다음 단계

구현을 시작하려면 "Phase 16 진행해줘" 또는 "T098까지 진행해줘"로 요청.
프론트엔드 태스크 설계 근거: [`PRODUCT.md`](../PRODUCT.md), [`DESIGN.md`](../DESIGN.md)
