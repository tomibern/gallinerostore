"""Historia del producto desde el editor: ``story`` en PATCH /admin/products/{code}.

La historia viaja entera y reemplaza la anterior, en el orden del pedido. Un hito lleva
año, título y anécdota; hasta 3 cifras y un dato curioso. Vacía, no aparece en la tienda.
"""

from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_store_config
from app.modules.auth.service import create_admin
from app.modules.catalog.models import Product, ProductStoryItem

EMAIL = "admin@tienda.test"
PASSWORD = "una-clave-larga"
CSRF = {"X-Requested-With": "fetch"}

MILESTONE_1 = {"kind": "milestone", "year": 1986, "title": "La primera", "body": "Se estrenó."}
MILESTONE_2 = {"kind": "milestone", "year": 1996, "title": "La segunda", "body": "Volvió."}
STAT = {"kind": "stat", "year": None, "title": "3", "body": "títulos con esta"}
FUN_FACT = {"kind": "fun_fact", "year": None, "title": "Tenía botones.", "body": None}


@pytest.fixture
def story_on(app: FastAPI, settings: Settings) -> None:
    """La historia prendida (el fixture de la tienda la tiene apagada)."""
    features = settings.store_config.features.model_copy(update={"product_story": True})
    store = settings.store_config.model_copy(update={"features": features})
    app.dependency_overrides[get_store_config] = lambda: store


@pytest.fixture
async def admin(client: httpx.AsyncClient, db_session: AsyncSession) -> None:
    await create_admin(db_session, EMAIL, PASSWORD)
    response = await client.post(
        "/admin/session",
        json={"email": EMAIL, "password": PASSWORD, "remember": False},
        headers=CSRF,
    )
    assert response.status_code == 200, response.text


async def _slug_code(db_session: AsyncSession, slug: str) -> str:
    code = await db_session.scalar(select(Product.code).where(Product.slug == slug))
    assert code is not None
    return code


async def _story(client: httpx.AsyncClient, code: str, story: list[Any]) -> httpx.Response:
    return await client.patch(f"/admin/products/{code}", json={"story": story}, headers=CSRF)


async def test_save_and_read_back_in_order(
    client: httpx.AsyncClient,
    db_session: AsyncSession,
    seeded: None,
    admin: None,
    story_on: None,
) -> None:
    code = await _slug_code(db_session, "remera-basica")
    story = [MILESTONE_1, MILESTONE_2, STAT, FUN_FACT]

    response = await _story(client, code, story)

    assert response.status_code == 200, response.text
    assert response.json()["story"] == story
    assert (await client.get(f"/admin/products/{code}")).json()["story"] == story
    public = (await client.get(f"/products/{code.lower()}")).json()["story"]
    titles = [item["title"] for item in public]
    assert titles == ["La primera", "La segunda", "3", "Tenía botones."]


async def test_reorder_and_delete_milestones(
    client: httpx.AsyncClient, db_session: AsyncSession, seeded: None, admin: None
) -> None:
    code = await _slug_code(db_session, "remera-basica")
    await _story(client, code, [MILESTONE_1, MILESTONE_2, STAT])

    reordered = await _story(client, code, [MILESTONE_2, MILESTONE_1, STAT])
    assert [i["title"] for i in reordered.json()["story"]] == ["La segunda", "La primera", "3"]

    deleted = await _story(client, code, [MILESTONE_2])
    assert deleted.json()["story"] == [MILESTONE_2]
    rows = await db_session.scalar(
        select(func.count()).select_from(ProductStoryItem).join(Product).where(Product.code == code)
    )
    assert rows == 1


async def test_empty_story_leaves_no_rows_and_is_not_shown(
    client: httpx.AsyncClient,
    db_session: AsyncSession,
    seeded: None,
    admin: None,
    story_on: None,
) -> None:
    code = await _slug_code(db_session, "remera-completa")  # el seed le da historia
    assert (await client.get(f"/admin/products/{code}")).json()["story"]

    response = await _story(client, code, [])

    assert response.json()["story"] == []
    rows = await db_session.scalar(
        select(func.count()).select_from(ProductStoryItem).join(Product).where(Product.code == code)
    )
    assert rows == 0
    assert (await client.get(f"/products/{code.lower()}")).json()["story"] == []


async def test_a_patch_without_story_keeps_it(
    client: httpx.AsyncClient, db_session: AsyncSession, seeded: None, admin: None
) -> None:
    code = await _slug_code(db_session, "remera-basica")
    await _story(client, code, [MILESTONE_1])

    response = await client.patch(f"/admin/products/{code}", json={"price": 1}, headers=CSRF)

    assert response.json()["story"] == [MILESTONE_1]


async def test_at_most_three_stats_and_one_fun_fact(
    client: httpx.AsyncClient, db_session: AsyncSession, seeded: None, admin: None
) -> None:
    code = await _slug_code(db_session, "remera-basica")

    stats = await _story(client, code, [STAT] * 4)
    facts = await _story(client, code, [FUN_FACT, FUN_FACT])
    ok = await _story(client, code, [STAT] * 3 + [FUN_FACT])

    assert stats.status_code == 422
    assert stats.json()["detail"][0]["type"] == "too_many_stats"
    assert facts.status_code == 422
    assert facts.json()["detail"][0]["type"] == "too_many_fun_facts"
    assert ok.status_code == 200, ok.text


@pytest.mark.parametrize(
    ("item", "loc", "type_"),
    [
        ({**MILESTONE_1, "year": None}, ["body", "story", 1, "year"], "missing"),
        ({**MILESTONE_1, "body": "  "}, ["body", "story", 1, "body"], "missing"),
        ({**MILESTONE_1, "title": ""}, ["body", "story", 1, "title"], "string_too_short"),
        ({**MILESTONE_1, "year": 99}, ["body", "story", 1, "year"], "greater_than_equal"),
        ({**STAT, "title": "x" * 201}, ["body", "story", 1, "title"], "string_too_long"),
        ({**STAT, "kind": "otra"}, ["body", "story", 1, "kind"], "enum"),
    ],
)
async def test_errors_point_to_the_field(
    client: httpx.AsyncClient,
    db_session: AsyncSession,
    seeded: None,
    admin: None,
    item: dict[str, Any],
    loc: list[Any],
    type_: str,
) -> None:
    code = await _slug_code(db_session, "remera-basica")

    response = await _story(client, code, [MILESTONE_2, item])

    assert response.status_code == 422
    error = response.json()["detail"][0]
    assert (error["loc"], error["type"]) == (loc, type_)


async def test_stats_and_fun_facts_drop_the_year(
    client: httpx.AsyncClient, db_session: AsyncSession, seeded: None, admin: None
) -> None:
    code = await _slug_code(db_session, "remera-basica")

    response = await _story(client, code, [{**STAT, "year": 2000}])

    assert response.json()["story"] == [STAT]
