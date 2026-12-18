import re
from datetime import datetime, timezone
from typing import Literal

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from motor.motor_asyncio import AsyncIOMotorCollection
from pymongo import ASCENDING, DESCENDING, ReturnDocument

from app.database import get_collection
from app.schemas import PaginatedResponse, ProductCreate, ProductResponse, ProductUpdate

router = APIRouter(prefix="/api/v1/products", tags=["products"])

Collection = AsyncIOMotorCollection


def parse_object_id(product_id: str) -> ObjectId:
    # ObjectId.is_valid()는 임의의 12글자 문자열도 통과시키므로 24자리 hex만 허용한다.
    if not re.fullmatch(r"[0-9a-fA-F]{24}", product_id):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Invalid product id: {product_id}")
    return ObjectId(product_id)


def utcnow() -> datetime:
    # BSON datetime은 밀리초 정밀도라서, 응답 값과 DB 저장 값이 같도록 미리 잘라 둔다.
    now = datetime.now(timezone.utc)
    return now.replace(microsecond=now.microsecond // 1000 * 1000)


def not_found(product_id: str) -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, f"Product not found: {product_id}")


@router.post(
    "",
    response_model=ProductResponse,
    status_code=status.HTTP_201_CREATED,
    summary="상품 생성",
    description="`specs`에는 카테고리별로 자유로운 속성을 넣을 수 있습니다.",
)
async def create_product(body: ProductCreate, products: Collection = Depends(get_collection)):
    now = utcnow()
    doc = body.model_dump() | {"created_at": now, "updated_at": now}
    result = await products.insert_one(doc)
    return doc | {"_id": result.inserted_id}


@router.get(
    "",
    response_model=PaginatedResponse,
    summary="상품 목록 조회",
    description="카테고리/태그/키워드/가격 범위 필터와 페이지네이션, 정렬을 지원합니다. "
    "`tags`를 여러 개 주면 모두 포함한 상품만 반환합니다.",
)
async def list_products(
    category: str | None = None,
    tags: list[str] | None = Query(default=None, description="예: ?tags=apple&tags=sale"),
    q: str | None = Query(default=None, description="상품명 키워드 (대소문자 무시)"),
    min_price: int | None = Query(default=None, ge=0),
    max_price: int | None = Query(default=None, ge=0),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=100),
    sort: Literal["created_at", "-created_at", "price", "-price", "name", "-name"] = "-created_at",
    products: Collection = Depends(get_collection),
):
    if min_price is not None and max_price is not None and min_price > max_price:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "min_price must be <= max_price")

    query: dict = {}
    if category:
        query["category"] = category
    if tags:
        query["tags"] = {"$all": tags}
    if q:
        # 사용자 입력을 그대로 정규식에 넣지 않도록 escape.
        # shortcut: $regex는 인덱스를 못 탄다. 데이터가 커지면 text index나 Atlas Search로 교체.
        query["name"] = {"$regex": re.escape(q), "$options": "i"}
    price_range = {}
    if min_price is not None:
        price_range["$gte"] = min_price
    if max_price is not None:
        price_range["$lte"] = max_price
    if price_range:
        query["price"] = price_range

    field = sort.lstrip("-")
    direction = DESCENDING if sort.startswith("-") else ASCENDING

    total = await products.count_documents(query)
    cursor = (
        products.find(query)
        .sort([(field, direction), ("_id", direction)])  # _id로 동률 정렬을 고정해 페이지 간 중복/누락 방지
        .skip((page - 1) * limit)
        .limit(limit)
    )
    items = await cursor.to_list(length=limit)
    return {"items": items, "total": total, "page": page, "limit": limit}


@router.get(
    "/{product_id}",
    response_model=ProductResponse,
    summary="상품 단건 조회",
    responses={400: {"description": "잘못된 ObjectId 형식"}, 404: {"description": "상품 없음"}},
)
async def get_product(product_id: str, products: Collection = Depends(get_collection)):
    doc = await products.find_one({"_id": parse_object_id(product_id)})
    if doc is None:
        raise not_found(product_id)
    return doc


@router.patch(
    "/{product_id}",
    response_model=ProductResponse,
    summary="상품 부분 수정",
    description="보낸 필드만 수정하고 `updated_at`을 갱신합니다. `specs`는 통째로 교체됩니다.",
    responses={400: {"description": "잘못된 ObjectId 또는 빈 요청"}, 404: {"description": "상품 없음"}},
)
async def update_product(
    product_id: str, body: ProductUpdate, products: Collection = Depends(get_collection)
):
    oid = parse_object_id(product_id)
    # exclude_none: {"name": null} 처럼 필수 필드를 비우는 요청은 무시한다.
    changes = body.model_dump(exclude_unset=True, exclude_none=True)
    if not changes:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "No fields to update")
    changes["updated_at"] = utcnow()

    doc = await products.find_one_and_update(
        {"_id": oid}, {"$set": changes}, return_document=ReturnDocument.AFTER
    )
    if doc is None:
        raise not_found(product_id)
    return doc


@router.delete(
    "/{product_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="상품 삭제",
    responses={400: {"description": "잘못된 ObjectId 형식"}, 404: {"description": "상품 없음"}},
)
async def delete_product(product_id: str, products: Collection = Depends(get_collection)):
    result = await products.delete_one({"_id": parse_object_id(product_id)})
    if result.deleted_count == 0:
        raise not_found(product_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
