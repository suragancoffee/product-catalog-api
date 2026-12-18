from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorCollection, AsyncIOMotorDatabase

from app.config import settings

# 앱 전체에서 하나의 클라이언트(내부 커넥션 풀)를 공유한다. lifespan에서 생성/종료.
client: AsyncIOMotorClient | None = None


async def connect() -> None:
    global client
    client = AsyncIOMotorClient(settings.mongo_uri, tz_aware=True)
    products = get_db()["products"]
    # 목록 API의 필터/정렬 조건에 맞춘 인덱스. 이미 있으면 no-op.
    await products.create_index("category")
    await products.create_index("tags")
    await products.create_index("price")
    await products.create_index("created_at")


def close() -> None:
    if client is not None:
        client.close()


def get_db() -> AsyncIOMotorDatabase:
    return client[settings.mongo_db]


def get_collection() -> AsyncIOMotorCollection:
    """FastAPI 의존성: 라우터는 이 함수로 컬렉션을 주입받는다."""
    return get_db()["products"]
