"""Destacados desde el panel: ``featured`` en PATCH /admin/products/{code} y
GET/PUT /admin/featured.

Un destacado nuevo va al final; desmarcarlo lo saca de la lista. Ocultar conserva la
marca y el lugar; archivar los quita. La home muestra solo los publicados, en ese
orden, y ordenar los destacados no cambia el orden de las secciones.
"""

from typing import Any

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.auth.service import create_admin
from app.modules.catalog.models import Product

EMAIL = "admin@tienda.test"
PASSWORD = "una-clave-larga"
CSRF = {"X-Requested-With": "fetch"}
# Destacados del fixture en el orden de la home; remera-oculta es destacada pero oculta.
HOME = ["remera-basica", "buzo-a-pedido", "gorra-en-stock"]


@pytest.fixture
async def admin(client: httpx.AsyncClient, db_session: AsyncSession) -> None:
    await create_admin(db_session, EMAIL, PASSWORD)
    response = await client.post(
        "/admin/session",
        json={"email": EMAIL, "password": PASSWORD, "remember": False},
        headers=CSRF,
    )
    assert response.status_code == 200, response.text


async def _code(db_session: AsyncSession, slug: str) -> str:
    code = await db_session.scalar(select(Product.code).where(Product.slug == slug))
    assert code is not None
    return code


async def _home(client: httpx.AsyncClient) -> list[str]:
    response = await client.get("/products", params={"featured": "true"})
    return [p["slug"] for p in response.json()["items"]]


async def _admin_list(client: httpx.AsyncClient) -> list[dict[str, Any]]:
    response = await client.get("/admin/featured")
    assert response.status_code == 200, response.text
    items: list[dict[str, Any]] = response.json()["items"]
    return items


async def _patch(client: httpx.AsyncClient, code: str, **body: Any) -> httpx.Response:
    return await client.patch(f"/admin/products/{code}", json=body, headers=CSRF)


async def test_the_list_has_every_featured_in_home_order_hidden_included(
    client: httpx.AsyncClient, db_session: AsyncSession, seeded: None, admin: None
) -> None:
    items = await _admin_list(client)

    codes = [item["code"] for item in items]
    home_codes = [await _code(db_session, slug) for slug in HOME]
    assert [c for c in codes if c in home_codes] == home_codes
    hidden = await _code(db_session, "remera-oculta")
    assert next(i for i in items if i["code"] == hidden)["status"] == "hidden"
    assert await _home(client) == HOME


async def test_marking_puts_it_last_and_unmarking_removes_it(
    client: httpx.AsyncClient, db_session: AsyncSession, seeded: None, admin: None
) -> None:
    code = await _code(db_session, "campera-en-stock")

    marked = await _patch(client, code, featured=True)

    assert marked.status_code == 200, marked.text
    assert marked.json()["featured"] is True
    assert (await _admin_list(client))[-1]["code"] == code
    assert await _home(client) == [*HOME, "campera-en-stock"]

    unmarked = await _patch(client, code, featured=False)

    assert unmarked.json()["featured"] is False
    assert code not in [item["code"] for item in await _admin_list(client)]
    assert await _home(client) == HOME


async def test_marking_again_keeps_the_place(
    client: httpx.AsyncClient, db_session: AsyncSession, seeded: None, admin: None
) -> None:
    first = await _code(db_session, "remera-basica")

    await _patch(client, first, featured=True)

    assert await _home(client) == HOME


async def test_reorder_changes_the_home_but_not_the_sections(
    client: httpx.AsyncClient, db_session: AsyncSession, seeded: None, admin: None
) -> None:
    sections_before = {
        section: (await client.get("/products", params={"section": section})).json()["items"]
        for section in ("stock", "on_order")
    }
    codes = [item["code"] for item in await _admin_list(client)]

    response = await client.put(
        "/admin/featured", json={"codes": list(reversed(codes))}, headers=CSRF
    )

    assert response.status_code == 200, response.text
    assert [i["code"] for i in response.json()["items"]] == list(reversed(codes))
    assert await _home(client) == list(reversed(HOME))
    for section, before in sections_before.items():
        after = (await client.get("/products", params={"section": section})).json()["items"]
        assert after == before


@pytest.mark.parametrize("case", ["missing", "repeated", "foreign"])
async def test_reorder_must_name_each_featured_once(
    client: httpx.AsyncClient, db_session: AsyncSession, seeded: None, admin: None, case: str
) -> None:
    codes = [item["code"] for item in await _admin_list(client)]
    other = await _code(db_session, "campera-en-stock")
    body = {
        "missing": codes[1:],
        "repeated": [*codes, codes[0]],
        "foreign": [*codes, other],
    }[case]

    response = await client.put("/admin/featured", json={"codes": body}, headers=CSRF)

    assert response.status_code == 422
    assert response.json()["detail"][0]["type"] == "order_mismatch"


async def test_hiding_keeps_the_mark_and_place(
    client: httpx.AsyncClient, db_session: AsyncSession, seeded: None, admin: None
) -> None:
    code = await _code(db_session, "buzo-a-pedido")
    before = [item["code"] for item in await _admin_list(client)]

    await _patch(client, code, status="hidden")

    assert await _home(client) == ["remera-basica", "gorra-en-stock"]
    assert [item["code"] for item in await _admin_list(client)] == before

    await _patch(client, code, status="published")

    assert await _home(client) == HOME


async def test_archiving_removes_the_mark_and_cannot_be_featured(
    client: httpx.AsyncClient, db_session: AsyncSession, seeded: None, admin: None
) -> None:
    code = await _code(db_session, "buzo-a-pedido")

    archived = await _patch(client, code, status="archived")

    assert archived.json()["featured"] is False
    assert code not in [item["code"] for item in await _admin_list(client)]
    assert await _home(client) == ["remera-basica", "gorra-en-stock"]

    again = await _patch(client, code, featured=True)

    assert again.status_code == 422
    assert again.json()["detail"][0]["type"] == "archived"

    # Al desarchivar (queda oculto) se puede volver a destacar: va al final.
    await _patch(client, code, status="hidden")
    await _patch(client, code, featured=True, status="published")
    assert await _home(client) == ["remera-basica", "gorra-en-stock", "buzo-a-pedido"]


async def test_without_session_is_401(client: httpx.AsyncClient) -> None:
    get = await client.get("/admin/featured")
    put = await client.put("/admin/featured", json={"codes": []}, headers=CSRF)

    assert (get.status_code, put.status_code) == (401, 401)
