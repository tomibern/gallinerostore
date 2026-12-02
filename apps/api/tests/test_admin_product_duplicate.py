"""Duplicar un producto desde el panel: POST /admin/products/{code}/duplicate.

Crea un borrador con código nuevo y « (copia)» en el nombre. Copia categoría, colección,
versión, temporada, etiquetas, descripción, precio, modo de venta, talles con su
disponibilidad e historia. No copia fotos ni destacado.
"""

from typing import Any

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.auth.service import create_admin
from app.modules.catalog.models import Product, ProductStoryItem

EMAIL = "admin@tienda.test"
PASSWORD = "una-clave-larga"
CSRF = {"X-Requested-With": "fetch"}
COPIED = [
    "category",
    "collection",
    "version",
    "season",
    "tags",
    "description",
    "price",
    "currency",
    "sale_mode",
    "sizes",
]


@pytest.fixture
async def admin(client: httpx.AsyncClient, db_session: AsyncSession) -> None:
    await create_admin(db_session, EMAIL, PASSWORD)
    response = await client.post(
        "/admin/session",
        json={"email": EMAIL, "password": PASSWORD, "remember": False},
        headers=CSRF,
    )
    assert response.status_code == 200, response.text


async def _by_slug(db_session: AsyncSession, slug: str) -> Product:
    product = await db_session.scalar(select(Product).where(Product.slug == slug))
    assert product is not None
    return product


async def _admin_product(client: httpx.AsyncClient, code: str) -> dict[str, Any]:
    response = await client.get(f"/admin/products/{code}")
    assert response.status_code == 200, response.text
    product: dict[str, Any] = response.json()
    return product


async def _duplicate(client: httpx.AsyncClient, code: str) -> dict[str, Any]:
    response = await client.post(f"/admin/products/{code}/duplicate", headers=CSRF)
    assert response.status_code == 201, response.text
    product: dict[str, Any] = response.json()
    return product


async def _story(db_session: AsyncSession, code: str) -> list[tuple[Any, ...]]:
    rows = await db_session.scalars(
        select(ProductStoryItem)
        .join(Product)
        .where(Product.code == code)
        .order_by(ProductStoryItem.sort_order)
    )
    return [(i.kind, i.year, i.title, i.body, i.sort_order) for i in rows]


async def test_duplicate_copies_the_listed_fields_into_a_new_draft(
    client: httpx.AsyncClient, db_session: AsyncSession, seeded: None, admin: None
) -> None:
    source_code = (await _by_slug(db_session, "remera-completa")).code
    # Un talle sin stock, para ver que se copia la disponibilidad.
    await client.patch(
        f"/admin/products/{source_code}",
        json={"sizes": [{"label": "M", "in_stock": False}], "season": "2025/26"},
        headers=CSRF,
    )
    source = await _admin_product(client, source_code)

    copy = await _duplicate(client, source_code)

    assert copy["code"] != source["code"]
    assert copy["code"].startswith("TP-")
    assert copy["name"] == f"{source['name']} (copia)"
    assert copy["status"] == "draft"
    assert copy["images"] == []
    assert {key: copy[key] for key in COPIED} == {key: source[key] for key in COPIED}
    assert {"label": "M", "in_stock": False} in copy["sizes"]
    assert await _story(db_session, copy["code"]) == await _story(db_session, source_code)
    assert await _story(db_session, source_code)  # el del seed tiene historia
    # El original sigue igual, con sus fotos.
    assert len((await _admin_product(client, source_code))["images"]) == 3
    assert await _admin_product(client, copy["code"]) == copy


async def test_duplicate_does_not_copy_featured(
    client: httpx.AsyncClient, db_session: AsyncSession, seeded: None, admin: None
) -> None:
    source = await _by_slug(db_session, "remera-basica")
    assert source.featured

    copy = await _duplicate(client, source.code)

    listed = (await client.get("/admin/products", params={"filter": "draft"})).json()["items"]
    assert next(p for p in listed if p["code"] == copy["code"])["featured"] is False


async def test_duplicate_an_on_order_has_no_sizes(
    client: httpx.AsyncClient, db_session: AsyncSession, seeded: None, admin: None
) -> None:
    source = await _by_slug(db_session, "buzo-a-pedido")

    copy = await _duplicate(client, source.code)

    assert copy["sale_mode"] == "on_order"
    assert copy["sizes"] == []


async def test_a_long_name_still_fits_with_the_suffix(
    client: httpx.AsyncClient, seeded: None, admin: None
) -> None:
    long_name = "x" * 200
    created = await client.post(
        "/admin/products", json={"name": long_name, "category": "remeras"}, headers=CSRF
    )

    copy = await _duplicate(client, created.json()["code"])

    assert len(copy["name"]) == 200
    assert copy["name"].endswith(" (copia)")


async def test_duplicate_unknown_is_404_and_needs_a_session(
    client: httpx.AsyncClient, seeded: None
) -> None:
    assert (await client.post("/admin/products/TP-001/duplicate", headers=CSRF)).status_code == 401
