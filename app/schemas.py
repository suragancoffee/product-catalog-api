from datetime import datetime
from typing import Annotated, Any

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field

# MongoDB의 ObjectId를 API 응답에서는 문자열로 내보낸다.
PyObjectId = Annotated[str, BeforeValidator(str)]

EXAMPLE = {
    "name": "MacBook Air 13 M3",
    "category": "laptop",
    "price": 1590000,
    "tags": ["apple", "ultrabook"],
    "specs": {"cpu": "M3", "ram_gb": 16, "storage_gb": 512, "weight_kg": 1.24},
}


class ProductCreate(BaseModel):
    # 앞뒤 공백을 제거한 뒤 min_length를 검사하므로 "   " 같은 값은 422로 거부된다.
    model_config = ConfigDict(str_strip_whitespace=True, json_schema_extra={"example": EXAMPLE})

    name: str = Field(min_length=1, max_length=100)
    category: str = Field(min_length=1, max_length=50)
    price: int = Field(ge=0, description="원 단위 가격")
    tags: list[str] = Field(default_factory=list)
    # 카테고리마다 구조가 다른 속성. 스키마를 고정하지 않는 것이 MongoDB를 쓰는 이유.
    specs: dict[str, Any] = Field(default_factory=dict)


class ProductUpdate(BaseModel):
    """PATCH용: 보낸 필드만 수정한다. 모두 선택값."""

    model_config = ConfigDict(
        str_strip_whitespace=True, json_schema_extra={"example": {"price": 1490000, "tags": ["apple", "sale"]}}
    )

    name: str | None = Field(default=None, min_length=1, max_length=100)
    category: str | None = Field(default=None, min_length=1, max_length=50)
    price: int | None = Field(default=None, ge=0)
    tags: list[str] | None = None
    specs: dict[str, Any] | None = None


class ProductResponse(ProductCreate):
    # DB 문서의 `_id`를 읽어서 응답에서는 `id`로 내보낸다.
    id: PyObjectId = Field(validation_alias="_id")
    created_at: datetime
    updated_at: datetime


class PaginatedResponse(BaseModel):
    items: list[ProductResponse]
    total: int
    page: int
    limit: int
