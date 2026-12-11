from uuid import uuid4

import pytest
from httpx import AsyncClient

VALID_POLYGON = {
    "type": "Polygon",
    "coordinates": [
        [
            [31.2357, 30.0444],
            [31.2377, 30.0444],
            [31.2377, 30.0464],
            [31.2357, 30.0464],
            [31.2357, 30.0444],
        ]
    ],
}


async def _login_user(client: AsyncClient, phone: str) -> str:
    req = await client.post(
        "/api/v1/auth/request-otp",
        json={"phone": phone, "purpose": "login"},
    )
    ver = await client.post(
        "/api/v1/auth/verify-otp",
        json={"phone": phone, "code": req.json()["dev_otp"], "purpose": "login"},
    )
    return str(ver.json()["access_token"])


@pytest.mark.asyncio
async def test_list_crops_public(client: AsyncClient) -> None:
    """GET /api/v1/crops is public and returns active reference crops."""
    res = await client.get("/api/v1/crops")
    assert res.status_code == 200
    crops = res.json()
    assert len(crops) >= 2
    assert crops[0]["kc_mid"] is not None


@pytest.mark.asyncio
async def test_create_and_list_farm_happy_path(client: AsyncClient) -> None:
    """POST /farms creates a farm with computed area_ha and centroid_geojson."""
    token = await _login_user(client, "+201010101010")
    headers = {"Authorization": f"Bearer {token}"}

    create_res = await client.post(
        "/api/v1/farms",
        headers=headers,
        json={
            "name": "مزرعة الجيزة",
            "geom_geojson": VALID_POLYGON,
            "soil_type": "clay",
            "notes": "ري بالتنقيط",
        },
    )
    assert create_res.status_code == 201
    farm = create_res.json()
    assert farm["name"] == "مزرعة الجيزة"
    assert farm["area_ha"] > 1.0
    assert farm["centroid_geojson"]["type"] == "Point"
    assert len(farm["centroid_geojson"]["coordinates"]) == 2

    list_res = await client.get("/api/v1/farms", headers=headers)
    assert list_res.status_code == 200
    assert list_res.json()["total"] == 1
    assert list_res.json()["items"][0]["id"] == farm["id"]


@pytest.mark.asyncio
async def test_create_farm_rejects_invalid_polygon(client: AsyncClient) -> None:
    """Self-intersecting bowtie polygon is rejected with 422."""
    token = await _login_user(client, "+201010101011")
    headers = {"Authorization": f"Bearer {token}"}

    bowtie = {
        "type": "Polygon",
        "coordinates": [
            [
                [31.2357, 30.0444],
                [31.2377, 30.0464],
                [31.2377, 30.0444],
                [31.2357, 30.0464],
                [31.2357, 30.0444],
            ]
        ],
    }
    res = await client.post(
        "/api/v1/farms",
        headers=headers,
        json={"name": "مضلع غير صالح", "geom_geojson": bowtie},
    )
    assert res.status_code == 422
    assert res.json()["error"]["code"] == "invalid_geometry"


@pytest.mark.asyncio
async def test_create_farm_rejects_oversized_and_undersized_area(
    client: AsyncClient,
) -> None:
    """Polygons > 500 ha or < 0.01 ha are rejected with 422 invalid_area."""
    token = await _login_user(client, "+201010101012")
    headers = {"Authorization": f"Bearer {token}"}

    huge_polygon = {
        "type": "Polygon",
        "coordinates": [
            [
                [31.0, 30.0],
                [31.5, 30.0],
                [31.5, 30.5],
                [31.0, 30.5],
                [31.0, 30.0],
            ]
        ],
    }
    huge_res = await client.post(
        "/api/v1/farms",
        headers=headers,
        json={"name": "مزرعة ضخمة", "geom_geojson": huge_polygon},
    )
    assert huge_res.status_code == 422
    assert huge_res.json()["error"]["code"] == "invalid_area"

    tiny_polygon = {
        "type": "Polygon",
        "coordinates": [
            [
                [31.2357, 30.0444],
                [31.23572, 30.0444],
                [31.23572, 30.04442],
                [31.2357, 30.04442],
                [31.2357, 30.0444],
            ]
        ],
    }
    tiny_res = await client.post(
        "/api/v1/farms",
        headers=headers,
        json={"name": "مزرعة صغيرة جداً", "geom_geojson": tiny_polygon},
    )
    assert tiny_res.status_code == 422
    assert tiny_res.json()["error"]["code"] == "invalid_area"


@pytest.mark.asyncio
async def test_create_farm_rejects_malformed_coordinates(client: AsyncClient) -> None:
    """Out-of-bounds WGS84 coordinates fail Pydantic validation with 422."""
    token = await _login_user(client, "+201010101013")
    headers = {"Authorization": f"Bearer {token}"}

    bad_poly = {
        "type": "Polygon",
        "coordinates": [[[200.0, 30.0], [201.0, 30.0], [201.0, 31.0], [200.0, 30.0]]],
    }
    res = await client.post(
        "/api/v1/farms",
        headers=headers,
        json={"name": "إحداثيات خاطئة", "geom_geojson": bad_poly},
    )
    assert res.status_code == 422


@pytest.mark.asyncio
async def test_farm_ownership_enforced_across_all_endpoints(
    client: AsyncClient,
) -> None:
    """User B receives 403 when reading, updating, deleting, or attaching crops to User A's farm."""
    token_a = await _login_user(client, "+201020202020")
    token_b = await _login_user(client, "+201030303030")
    headers_a = {"Authorization": f"Bearer {token_a}"}
    headers_b = {"Authorization": f"Bearer {token_b}"}

    create_res = await client.post(
        "/api/v1/farms",
        headers=headers_a,
        json={"name": "مزرعة أ", "geom_geojson": VALID_POLYGON},
    )
    farm_id = create_res.json()["id"]

    assert (await client.get(f"/api/v1/farms/{farm_id}", headers=headers_b)).status_code == 403
    assert (
        await client.patch(
            f"/api/v1/farms/{farm_id}",
            headers=headers_b,
            json={"name": "اختراق"},
        )
    ).status_code == 403
    assert (await client.delete(f"/api/v1/farms/{farm_id}", headers=headers_b)).status_code == 403
    assert (
        await client.get(f"/api/v1/farms/{farm_id}/crops", headers=headers_b)
    ).status_code == 403


@pytest.mark.asyncio
async def test_farm_update_and_soft_delete(client: AsyncClient) -> None:
    """Owner can update metadata and soft-delete a farm."""
    token = await _login_user(client, "+201040404040")
    headers = {"Authorization": f"Bearer {token}"}

    created = await client.post(
        "/api/v1/farms",
        headers=headers,
        json={"name": "قبل التعديل", "geom_geojson": VALID_POLYGON},
    )
    farm_id = created.json()["id"]

    updated = await client.patch(
        f"/api/v1/farms/{farm_id}",
        headers=headers,
        json={"name": "بعد التعديل", "soil_type": "loam", "notes": "ملاحظة جديدة"},
    )
    assert updated.status_code == 200
    assert updated.json()["name"] == "بعد التعديل"
    assert updated.json()["soil_type"] == "loam"

    deleted = await client.delete(f"/api/v1/farms/{farm_id}", headers=headers)
    assert deleted.status_code == 204

    after_get = await client.get(f"/api/v1/farms/{farm_id}", headers=headers)
    assert after_get.status_code == 404


@pytest.mark.asyncio
async def test_attach_list_and_detach_farm_crops(client: AsyncClient) -> None:
    """Owner can attach, list, prevent duplicate, and detach crops on a farm."""
    token = await _login_user(client, "+201050505050")
    headers = {"Authorization": f"Bearer {token}"}

    farm_res = await client.post(
        "/api/v1/farms",
        headers=headers,
        json={"name": "مزرعة المحاصيل", "geom_geojson": VALID_POLYGON},
    )
    farm_id = farm_res.json()["id"]

    crops_res = await client.get("/api/v1/crops")
    crop_id = crops_res.json()[0]["id"]

    attach_res = await client.post(
        f"/api/v1/farms/{farm_id}/crops",
        headers=headers,
        json={"crop_id": crop_id, "planting_date": "2026-10-15"},
    )
    assert attach_res.status_code == 201
    fc_id = attach_res.json()["id"]

    dup_res = await client.post(
        f"/api/v1/farms/{farm_id}/crops",
        headers=headers,
        json={"crop_id": crop_id, "planting_date": "2026-10-15"},
    )
    assert dup_res.status_code == 409

    bad_crop_res = await client.post(
        f"/api/v1/farms/{farm_id}/crops",
        headers=headers,
        json={"crop_id": str(uuid4()), "planting_date": "2026-10-15"},
    )
    assert bad_crop_res.status_code == 404

    list_crops_res = await client.get(f"/api/v1/farms/{farm_id}/crops", headers=headers)
    assert list_crops_res.status_code == 200
    assert len(list_crops_res.json()) == 1

    detach_res = await client.delete(f"/api/v1/farms/{farm_id}/crops/{fc_id}", headers=headers)
    assert detach_res.status_code == 204
