from app import database

URL = "/api/v1/products"

LAPTOP = {
    "name": "MacBook Air 13",
    "category": "laptop",
    "price": 1590000,
    "tags": ["apple", "ultrabook"],
    "specs": {"cpu": "M3", "ram_gb": 16},
}
SHIRT = {
    "name": "Oxford Shirt",
    "category": "clothing",
    "price": 49000,
    "tags": ["cotton", "sale"],
    "specs": {"size": ["S", "M", "L"], "color": "white"},
}
MISSING_ID = "0" * 24


async def create(client, payload):
    res = await client.post(URL, json=payload)
    assert res.status_code == 201, res.text
    return res.json()


async def test_health(client):
    res = await client.get("/health")
    assert res.status_code == 200
    assert res.json() == {"status": "ok", "mongo": "ok"}


async def test_health_returns_503_when_db_down(client, monkeypatch):
    class DownDB:
        async def command(self, *args):
            raise ConnectionError("mongo is down")

    monkeypatch.setattr(database, "get_db", lambda: DownDB())
    res = await client.get("/health")
    assert res.status_code == 503


async def test_create_and_get(client):
    created = await create(client, LAPTOP)
    assert len(created["id"]) == 24
    assert created["specs"] == LAPTOP["specs"]
    assert created["created_at"] == created["updated_at"]

    res = await client.get(f"{URL}/{created['id']}")
    assert res.status_code == 200
    assert res.json()["name"] == LAPTOP["name"]


async def test_create_validation_error(client):
    res = await client.post(URL, json={**LAPTOP, "price": -1})
    assert res.status_code == 422


async def test_whitespace_only_name_is_rejected(client):
    res = await client.post(URL, json={**LAPTOP, "name": "   "})
    assert res.status_code == 422

    created = await create(client, {**LAPTOP, "name": "  MacBook  "})
    assert created["name"] == "MacBook"  # 앞뒤 공백 제거


async def test_list_filters(client):
    await create(client, LAPTOP)
    await create(client, SHIRT)
    await create(client, {**SHIRT, "name": "Linen Shirt", "price": 89000, "tags": ["linen"]})

    async def names(**params):
        res = await client.get(URL, params=params)
        assert res.status_code == 200
        return sorted(p["name"] for p in res.json()["items"])

    assert await names(category="laptop") == ["MacBook Air 13"]
    assert await names(tags="sale") == ["Oxford Shirt"]
    assert await names(tags=["cotton", "sale"]) == ["Oxford Shirt"]
    assert await names(q="shirt") == ["Linen Shirt", "Oxford Shirt"]  # 대소문자 무시
    assert await names(q="(") == []  # 정규식 특수문자가 에러를 내지 않음
    assert await names(min_price=50000, max_price=100000) == ["Linen Shirt"]


async def test_list_invalid_price_range(client):
    res = await client.get(URL, params={"min_price": 10, "max_price": 1})
    assert res.status_code == 400


async def test_list_pagination_and_sort(client):
    for price in [300, 100, 500, 200, 400]:
        await create(client, {**SHIRT, "name": f"item-{price}", "price": price})

    res = await client.get(URL, params={"sort": "price", "page": 1, "limit": 2})
    body = res.json()
    assert body["total"] == 5
    assert body["page"] == 1 and body["limit"] == 2
    assert [p["price"] for p in body["items"]] == [100, 200]

    res = await client.get(URL, params={"sort": "price", "page": 3, "limit": 2})
    assert [p["price"] for p in res.json()["items"]] == [500]

    res = await client.get(URL, params={"sort": "-price", "limit": 1})
    assert res.json()["items"][0]["price"] == 500

    res = await client.get(URL, params={"sort": "unknown"})
    assert res.status_code == 422


async def test_partial_update(client):
    created = await create(client, LAPTOP)

    res = await client.patch(f"{URL}/{created['id']}", json={"price": 1490000})
    assert res.status_code == 200
    updated = res.json()
    assert updated["price"] == 1490000
    assert updated["name"] == LAPTOP["name"]  # 보내지 않은 필드는 유지
    assert updated["updated_at"] >= created["updated_at"]  # 같은 ms 안이면 같을 수 있음
    assert updated["created_at"] == created["created_at"]


async def test_update_empty_body(client):
    created = await create(client, LAPTOP)
    res = await client.patch(f"{URL}/{created['id']}", json={})
    assert res.status_code == 400


async def test_delete(client):
    created = await create(client, LAPTOP)

    res = await client.delete(f"{URL}/{created['id']}")
    assert res.status_code == 204
    assert res.content == b""

    res = await client.get(f"{URL}/{created['id']}")
    assert res.status_code == 404


async def test_invalid_object_id_returns_400(client):
    for bad_id in ["not-an-id", "abcdefghijkl"]:  # 12글자 문자열도 거부해야 함
        assert (await client.get(f"{URL}/{bad_id}")).status_code == 400
        assert (await client.patch(f"{URL}/{bad_id}", json={"price": 1})).status_code == 400
        assert (await client.delete(f"{URL}/{bad_id}")).status_code == 400


async def test_missing_id_returns_404(client):
    assert (await client.get(f"{URL}/{MISSING_ID}")).status_code == 404
    assert (await client.patch(f"{URL}/{MISSING_ID}", json={"price": 1})).status_code == 404
    assert (await client.delete(f"{URL}/{MISSING_ID}")).status_code == 404
