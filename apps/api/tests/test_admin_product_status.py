"""Estado de un producto desde el panel: PATCH /admin/products/{code} con ``status`` y
DELETE /admin/products/{code}.

Glosario, «Estado»: borrador → publicado ↔ oculto → archivado; archivado → oculto al
desarchivar. Nada vuelve a borrador. Publicar exige una foto; archivar quita el
destacado. Solo un borrador se borra.
"""

import io
from typing import Any

import httpx
import pytest
from PIL import Image
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.storage import ObjectStorage
from app.modules.auth.service import create_admin

EMAIL = "admin@tienda.test"
PASSWORD = "una-clave-larga"
CSRF = {"X-Requested-With": "fetch"}


def _jpeg() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (200, 200), "red").save(buffer, format="JPEG")
    return buffer.getvalue()


@pytest.fixture
async def admin(client: httpx.AsyncClient, db_session: AsyncSession) -> None:
    await create_admin(db_session, EMAIL, PASSWORD)
    response = await client.post(
        "/admin/session",
        json={"email": EMAIL, "password": PASSWORD, "remember": False},
        headers=CSRF,
    )
    assert response.status_code == 200, response.text


async def _draft(client: httpx.AsyncClient, *, photo: bool = True) -> str:
    response = await client.post(
        "/admin/products", json={"name": "Remera estado", "category": "remeras"}, headers=CSRF
    )
    assert response.status_code == 201, response.text
    code: str = response.json()["code"]
    if photo:
        upload = await client.post(
            f"/admin/products/{code}/images",
            files={"file": ("foto.jpg", _jpeg(), "image/jpeg")},
            headers=CSRF,
        )
        assert upload.status_code == 201, upload.text
    return code


async def _set(client: httpx.AsyncClient, code: str, status: str) -> httpx.Response:
    return await client.patch(f"/admin/products/{code}", json={"status": status}, headers=CSRF)


async def _go(client: httpx.AsyncClient, code: str, *statuses: str) -> dict[str, Any]:
    body: dict[str, Any] = {}
    for status in statuses:
        response = await _set(client, code, status)
        assert response.status_code == 200, response.text
        body = response.json()
    return body


async def _in_store(client: httpx.AsyncClient, code: str) -> bool:
    detail = await client.get(f"/products/{code.lower()}")
    listed = (await client.get("/products", params={"limit": 100})).json()["items"]
    in_listing = any(p["code"] == code for p in listed)
    assert (detail.status_code == 200) == in_listing
    return in_listing


@pytest.mark.parametrize(
    "path",
    [
        ["published"],
        ["published", "hidden"],
        ["published", "hidden", "published"],
        ["published", "archived"],
        ["published", "hidden", "archived"],
        ["published", "archived", "hidden"],
        ["published", "archived", "hidden", "published"],
    ],
)
async def test_valid_transitions(
    client: httpx.AsyncClient, seeded: None, admin: None, path: list[str]
) -> None:
    code = await _draft(client)

    product = await _go(client, code, *path)

    assert product["status"] == path[-1]
    assert (await client.get(f"/admin/products/{code}")).json()["status"] == path[-1]


@pytest.mark.parametrize(
    ("path", "wanted"),
    [
        ([], "hidden"),
        ([], "archived"),
        (["published"], "draft"),
        (["published", "hidden"], "draft"),
        (["published", "archived"], "published"),
        (["published", "archived"], "draft"),
    ],
)
async def test_invalid_transitions_are_rejected(
    client: httpx.AsyncClient, seeded: None, admin: None, path: list[str], wanted: str
) -> None:
    code = await _draft(client)
    await _go(client, code, *path)

    response = await _set(client, code, wanted)

    assert response.status_code == 422
    error = response.json()["detail"][0]
    assert (error["loc"], error["type"]) == (["body", "status"], "invalid_transition")
    expected = path[-1] if path else "draft"
    assert (await client.get(f"/admin/products/{code}")).json()["status"] == expected


async def test_staying_in_the_same_status_is_fine(
    client: httpx.AsyncClient, seeded: None, admin: None
) -> None:
    code = await _draft(client)

    product = await _go(client, code, "draft", "published", "published")

    assert product["status"] == "published"


async def test_publishing_needs_a_photo(
    client: httpx.AsyncClient, seeded: None, admin: None
) -> None:
    code = await _draft(client, photo=False)

    response = await _set(client, code, "published")

    assert response.status_code == 422
    assert response.json()["detail"][0]["type"] == "no_images"


async def test_save_and_publish_in_one_request(
    client: httpx.AsyncClient, seeded: None, admin: None
) -> None:
    code = await _draft(client)

    response = await client.patch(
        f"/admin/products/{code}",
        json={"name": "Remera lista", "status": "published"},
        headers=CSRF,
    )

    assert response.status_code == 200, response.text
    assert (response.json()["name"], response.json()["status"]) == ("Remera lista", "published")


async def test_a_new_product_cannot_be_created_published(
    client: httpx.AsyncClient, seeded: None, admin: None
) -> None:
    response = await client.post(
        "/admin/products",
        json={"name": "Directo", "category": "remeras", "status": "published"},
        headers=CSRF,
    )

    assert response.status_code == 422
    assert response.json()["detail"][0]["type"] == "no_images"


async def test_the_store_shows_only_published_products(
    client: httpx.AsyncClient, seeded: None, admin: None
) -> None:
    code = await _draft(client)
    assert not await _in_store(client, code)

    await _go(client, code, "published")
    assert await _in_store(client, code)

    await _go(client, code, "hidden")
    assert not await _in_store(client, code)

    await _go(client, code, "published", "archived")
    assert not await _in_store(client, code)

    await _go(client, code, "hidden")
    assert not await _in_store(client, code)


async def test_archived_leaves_all_and_shows_in_archived(
    client: httpx.AsyncClient, seeded: None, admin: None
) -> None:
    code = await _draft(client)
    await _go(client, code, "published", "archived")

    async def codes(filter_: str) -> set[str]:
        response = await client.get(
            "/admin/products", params={"filter": filter_, "q": "Remera estado"}
        )
        return {p["code"] for p in response.json()["items"]}

    assert code not in await codes("all")
    assert code in await codes("archived")


async def test_archiving_removes_the_featured_mark(
    client: httpx.AsyncClient, seeded: None, admin: None
) -> None:
    listed = (await client.get("/admin/products", params={"filter": "all", "limit": 100})).json()
    featured = next(p for p in listed["items"] if p["featured"] and p["status"] == "published")

    await _go(client, featured["code"], "archived")

    archived = (await client.get("/admin/products", params={"filter": "archived"})).json()
    assert next(p for p in archived["items"] if p["code"] == featured["code"])["featured"] is False


async def test_delete_a_draft_with_its_photos(
    client: httpx.AsyncClient, storage: ObjectStorage, seeded: None, admin: None
) -> None:
    code = await _draft(client)
    assert storage.list_keys(f"products/{code}/")

    response = await client.delete(f"/admin/products/{code}", headers=CSRF)

    assert response.status_code == 204
    assert (await client.get(f"/admin/products/{code}")).status_code == 404
    assert storage.list_keys(f"products/{code}/") == []


@pytest.mark.parametrize(
    "path", [["published"], ["published", "hidden"], ["published", "archived"]]
)
async def test_a_product_that_was_published_is_never_deleted(
    client: httpx.AsyncClient, seeded: None, admin: None, path: list[str]
) -> None:
    code = await _draft(client)
    await _go(client, code, *path)

    response = await client.delete(f"/admin/products/{code}", headers=CSRF)

    assert response.status_code == 409
    assert (await client.get(f"/admin/products/{code}")).status_code == 200


async def test_delete_needs_a_session(client: httpx.AsyncClient, seeded: None) -> None:
    assert (await client.delete("/admin/products/TP-001", headers=CSRF)).status_code == 401


async def test_delete_unknown_is_404(client: httpx.AsyncClient, admin: None) -> None:
    assert (await client.delete("/admin/products/TP-999", headers=CSRF)).status_code == 404
