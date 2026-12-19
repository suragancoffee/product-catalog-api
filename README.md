# Product Catalog API

[![CI](https://github.com/suragancoffee/product-catalog-api/actions/workflows/ci.yml/badge.svg)](https://github.com/suragancoffee/product-catalog-api/actions/workflows/ci.yml)

FastAPI + MongoDB + Docker로 만든 **상품 카탈로그 CRUD API**입니다.
카테고리마다 서로 다른 상품 스펙을 하나의 컬렉션에 유연하게 저장합니다.

- **Stack**: Python 3.11, FastAPI, Pydantic v2, Motor(비동기 MongoDB 드라이버), MongoDB 7, Docker Compose
- **Test**: Pytest + httpx + mongomock-motor (MongoDB 없이 실행)

## 왜 MongoDB인가?

상품 카탈로그는 카테고리마다 속성이 완전히 다릅니다.

```jsonc
// 노트북
{ "category": "laptop",   "specs": { "cpu": "M3", "ram_gb": 16, "weight_kg": 1.24 } }
// 의류
{ "category": "clothing", "specs": { "size": ["S", "M", "L"], "color": "white" } }
```

관계형 DB였다면 카테고리별 테이블을 나누거나, EAV(속성-값) 테이블 / JSON 컬럼으로 우회해야 합니다.
MongoDB는 문서마다 구조가 달라도 되므로 **`specs: dict[str, Any]`를 그대로 저장**하고,
새 카테고리가 생겨도 마이그레이션이 필요 없습니다.

대신 공통 필드(`name`, `category`, `price`, `tags`)는 **Pydantic 스키마로 API 경계에서 검증**해서,
"스키마가 없다"가 "데이터가 엉망이다"가 되지 않도록 했습니다.
`tags`는 배열 필드에 인덱스를 걸어(multikey index) 태그 필터를 빠르게 처리합니다.

## 아키텍처

```
Client ──HTTP──▶ FastAPI (uvicorn) ──Motor(async)──▶ MongoDB 7
                   │
                   ├─ schemas.py   요청/응답 검증 (Pydantic v2)
                   ├─ routers/     엔드포인트
                   └─ database.py  클라이언트 1개 공유 + 컬렉션 의존성 주입
```

```
.
├── app/
│   ├── main.py              # FastAPI 앱, lifespan(연결/인덱스 생성/종료), /health
│   ├── config.py            # pydantic-settings 환경변수 관리
│   ├── database.py          # MongoDB 클라이언트, 컬렉션 의존성
│   ├── schemas.py           # Create / Update / Response / PaginatedResponse
│   └── routers/products.py  # CRUD 엔드포인트
├── tests/
│   ├── conftest.py          # mongomock 클라이언트 주입
│   └── test_products.py
├── Dockerfile
├── docker-compose.yml
├── requirements.txt         # 런타임 의존성
└── requirements-dev.txt     # + 테스트 의존성
```

### 설계 포인트

| 항목 | 내용 |
|---|---|
| ObjectId 처리 | 응답에서는 `_id` → 문자열 `id`로 변환. 24자리 hex가 아니면 `400`, 없으면 `404` |
| 부분 수정 | `model_dump(exclude_unset=True)`로 **보낸 필드만** `$set`, `updated_at` 자동 갱신 |
| 키워드 검색 | 사용자 입력을 `re.escape`한 뒤 `$regex` (정규식 주입 방지) |
| 페이지네이션 | `skip/limit` + 정렬 키에 `_id`를 보조 키로 추가해 페이지 간 중복/누락 방지 |
| 시간 | UTC, 밀리초 단위로 저장 (BSON datetime 정밀도에 맞춤) |
| 인덱스 | 앱 시작 시 `category`, `tags`, `price`, `created_at` 인덱스 생성 |

## 실행 방법

```bash
docker compose up --build
```

- Swagger UI: http://localhost:8000/docs
- Health check: http://localhost:8000/health

로컬 MongoDB 설치는 필요 없습니다. 데이터는 `mongo-data` 볼륨에 유지됩니다.

## API

| Method | Path | 설명 |
|---|---|---|
| GET | `/health` | 서버 + MongoDB `ping` 확인 |
| POST | `/api/v1/products` | 상품 생성 (`201`) |
| GET | `/api/v1/products` | 목록 조회 (필터/검색/페이지네이션/정렬) |
| GET | `/api/v1/products/{id}` | 단건 조회 |
| PATCH | `/api/v1/products/{id}` | 부분 수정 |
| DELETE | `/api/v1/products/{id}` | 삭제 (`204`) |

목록 조회 쿼리 파라미터: `category`, `tags`(반복 가능, 모두 포함), `q`(상품명 키워드),
`min_price`, `max_price`, `page`(기본 1), `limit`(기본 20, 최대 100),
`sort`(`created_at` / `price` / `name`, 앞에 `-`를 붙이면 내림차순, 기본 `-created_at`)

### curl 예시

```bash
# 1) 상품 생성
curl -X POST http://localhost:8000/api/v1/products \
  -H "Content-Type: application/json" \
  -d '{"name":"MacBook Air 13","category":"laptop","price":1590000,
       "tags":["apple","ultrabook"],"specs":{"cpu":"M3","ram_gb":16}}'

# 2) 목록 조회: laptop 카테고리, 200만원 이하, 가격 오름차순, 1페이지 10개
curl "http://localhost:8000/api/v1/products?category=laptop&max_price=2000000&sort=price&page=1&limit=10"

# 3) 부분 수정: 가격만 변경
curl -X PATCH http://localhost:8000/api/v1/products/<id> \
  -H "Content-Type: application/json" \
  -d '{"price":1490000}'

# 4) 삭제
curl -X DELETE http://localhost:8000/api/v1/products/<id> -i
```

## 테스트

MongoDB 없이 `mongomock-motor`(인메모리)로 실행됩니다.

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
pytest -v
```

검증 범위: 생성 → 조회 → 필터(카테고리/태그/키워드/가격) → 페이지네이션·정렬 → 부분 수정 → 삭제,
그리고 입력 검증(`422`, 공백만 있는 이름 포함), 잘못된 ObjectId(`400`), 없는 ID(`404`), DB 장애 시 헬스체크(`503`).
push마다 GitHub Actions가 `pytest`와 `docker build`를 자동으로 실행합니다.

## 의도적으로 제외한 것

포트폴리오 범위를 작게 유지하기 위해 인증, 캐시, 별도 서비스 레이어는 넣지 않았습니다.
데이터가 커지면 `$regex` 검색을 MongoDB text index나 Atlas Search로 교체하는 것이 다음 단계입니다.
