from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException

from app import database
from app.routers import products


@asynccontextmanager
async def lifespan(app: FastAPI):
    await database.connect()  # 연결 + 인덱스 생성
    yield
    database.close()


app = FastAPI(
    title="Product Catalog API",
    description="FastAPI + MongoDB로 만든 유연한 스펙의 상품 카탈로그 CRUD API",
    version="1.0.0",
    lifespan=lifespan,
)
app.include_router(products.router)


@app.get("/health", tags=["health"], summary="서버 및 MongoDB 연결 상태 확인")
async def health():
    try:
        await database.get_db().command("ping")
    except Exception:
        raise HTTPException(503, "MongoDB unavailable")
    return {"status": "ok", "mongo": "ok"}
