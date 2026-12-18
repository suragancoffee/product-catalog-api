import pytest
from httpx import ASGITransport, AsyncClient
from mongomock_motor import AsyncMongoMockClient

from app import database
from app.main import app


@pytest.fixture
async def client(monkeypatch):
    # 실제 MongoDB 대신 인메모리 mock 클라이언트를 주입. 테스트마다 새로 만들어 격리된다.
    monkeypatch.setattr(database, "client", AsyncMongoMockClient(tz_aware=True))
    # ASGITransport는 lifespan을 실행하지 않으므로 실제 DB 연결을 시도하지 않는다.
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c
