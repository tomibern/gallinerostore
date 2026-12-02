"""Fotos de producto desde el panel: POST /admin/products/{code}/images,
DELETE …/images/{id} y PUT …/images/order.

La API convierte cada foto a WebP de 1600 y 400 px, con un nombre único en el bucket.
Un producto tiene hasta 6; la primera es la portada y el texto alternativo es su nombre.
"""

import io
from typing import Any

import httpx
import pytest
from PIL import Image
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.storage import ObjectStorage
from app.modules.auth.service import create_admin
from tests.conftest import FIXTURES

EMAIL = "admin@tienda.test"
PASSWORD = "una-clave-larga"
CSRF = {"X-Requested-With": "fetch"}


def _jpeg(width: int = 2048, height: int = 1536, color: str = "red") -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), color).save(buffer, format="JPEG", quality=85)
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


@pytest.fixture
async def code(client: httpx.AsyncClient, admin: None, seeded: None) -> str:
    """Un borrador nuevo, sin fotos."""
    response = await client.post(
        "/admin/products", json={"name": "Remera nueva", "category": "remeras"}, headers=CSRF
    )
    assert response.status_code == 201, response.text
    product_code: str = response.json()["code"]
    return product_code


async def _upload(
    client: httpx.AsyncClient,
    code: str,
    data: bytes,
    filename: str = "foto.jpg",
    content_type: str = "image/jpeg",
) -> httpx.Response:
    return await client.post(
        f"/admin/products/{code}/images",
        files={"file": (filename, data, content_type)},
        headers=CSRF,
    )


async def _uploaded(client: httpx.AsyncClient, code: str, data: bytes) -> list[dict[str, Any]]:
    response = await _upload(client, code, data)
    assert response.status_code == 201, response.text
    images: list[dict[str, Any]] = response.json()
    return images


def _key(path: str) -> str:
    return path.removeprefix("/media/")


async def test_upload_stores_both_sizes_and_returns_the_photos(
    client: httpx.AsyncClient, storage: ObjectStorage, code: str
) -> None:
    images = await _uploaded(client, code, _jpeg())

    assert len(images) == 1
    image = images[0]
    assert image["alt"] == "Remera nueva"
    assert (image["width"], image["height"]) == (1600, 1200)
    assert image["full"].endswith("-1600.webp") and image["thumb"].endswith("-400.webp")
    assert storage.exists(_key(image["full"])) and storage.exists(_key(image["thumb"]))
    product = (await client.get(f"/admin/products/{code}")).json()
    assert product["images"] == images


async def test_heic_is_accepted(
    client: httpx.AsyncClient, storage: ObjectStorage, code: str
) -> None:
    response = await _upload(
        client, code, (FIXTURES / "photo.heic").read_bytes(), "foto.heic", "image/heic"
    )

    assert response.status_code == 201, response.text
    image = response.json()[0]
    assert (image["width"], image["height"]) == (64, 48)
    assert storage.exists(_key(image["full"]))


async def test_a_file_that_is_not_an_image_is_rejected(
    client: httpx.AsyncClient, storage: ObjectStorage, code: str
) -> None:
    response = await _upload(client, code, b"no soy una foto", "notas.txt", "text/plain")

    assert response.status_code == 422
    assert response.json()["detail"][0]["type"] == "not_an_image"
    assert storage.list_keys(f"products/{code}/") == []


async def test_a_product_has_at_most_six_photos(client: httpx.AsyncClient, code: str) -> None:
    for _ in range(6):
        await _uploaded(client, code, _jpeg(200, 200))

    response = await _upload(client, code, _jpeg(200, 200))

    assert response.status_code == 422
    assert response.json()["detail"][0]["type"] == "too_many_images"
    assert len((await client.get(f"/admin/products/{code}")).json()["images"]) == 6


async def test_the_first_photo_is_the_cover_in_the_store(
    client: httpx.AsyncClient, code: str
) -> None:
    await _uploaded(client, code, _jpeg(color="red"))
    images = await _uploaded(client, code, _jpeg(color="blue"))

    admin_list = (await client.get("/admin/products", params={"q": "Remera nueva"})).json()
    cover = next(p["cover"] for p in admin_list["items"] if p["code"] == code)
    assert cover["full"] == images[0]["full"]


async def test_reorder_changes_the_cover_without_touching_files(
    client: httpx.AsyncClient, storage: ObjectStorage, code: str
) -> None:
    for color in ("red", "green", "blue"):
        images = await _uploaded(client, code, _jpeg(300, 300, color))
    files_before = storage.list_keys(f"products/{code}/")
    new_order = [images[2]["id"], images[0]["id"], images[1]["id"]]

    response = await client.put(
        f"/admin/products/{code}/images/order", json={"ids": new_order}, headers=CSRF
    )

    assert response.status_code == 200, response.text
    reordered = response.json()
    assert [image["id"] for image in reordered] == new_order
    assert reordered[0]["full"] == images[2]["full"]
    assert storage.list_keys(f"products/{code}/") == files_before
    # Las rutas siguen siendo las de cada foto: reordenar no pisa archivos.
    assert {i["id"]: i["full"] for i in reordered} == {i["id"]: i["full"] for i in images}


@pytest.mark.parametrize("case", ["empty", "missing", "repeated", "foreign"])
async def test_reorder_must_name_each_photo_once(
    client: httpx.AsyncClient, code: str, case: str
) -> None:
    for _ in range(2):
        images = await _uploaded(client, code, _jpeg(200, 200))
    first, second = images[0]["id"], images[1]["id"]
    body = {
        "empty": [],
        "missing": [first],
        "repeated": [first, first],
        "foreign": [first, second, 999_999],
    }[case]

    response = await client.put(
        f"/admin/products/{code}/images/order", json={"ids": body}, headers=CSRF
    )

    assert response.status_code == 422
    assert response.json()["detail"][0]["type"] == "order_mismatch"


async def test_delete_removes_the_photo_and_its_files(
    client: httpx.AsyncClient, storage: ObjectStorage, code: str
) -> None:
    for color in ("red", "green", "blue"):
        images = await _uploaded(client, code, _jpeg(300, 300, color))
    gone = images[1]

    response = await client.delete(f"/admin/products/{code}/images/{gone['id']}", headers=CSRF)

    assert response.status_code == 200, response.text
    assert [i["id"] for i in response.json()] == [images[0]["id"], images[2]["id"]]
    assert not storage.exists(_key(gone["full"]))
    assert not storage.exists(_key(gone["thumb"]))
    assert len(storage.list_keys(f"products/{code}/")) == 4
    # Subir otra después de borrar no pisa los archivos de las que quedan.
    after = await _uploaded(client, code, _jpeg(300, 300, "white"))
    assert len({i["full"] for i in after}) == 3
    assert len(storage.list_keys(f"products/{code}/")) == 6


async def test_deleting_a_photo_of_another_product_is_not_found(
    client: httpx.AsyncClient, code: str
) -> None:
    other = (
        await client.post(
            "/admin/products", json={"name": "Otra", "category": "remeras"}, headers=CSRF
        )
    ).json()["code"]
    image = (await _uploaded(client, other, _jpeg(200, 200)))[0]

    response = await client.delete(f"/admin/products/{code}/images/{image['id']}", headers=CSRF)

    assert response.status_code == 404


async def test_renaming_the_product_updates_the_alt_text(
    client: httpx.AsyncClient, code: str
) -> None:
    await _uploaded(client, code, _jpeg(200, 200))

    response = await client.patch(
        f"/admin/products/{code}", json={"name": "Remera renombrada"}, headers=CSRF
    )

    assert response.status_code == 200, response.text
    assert [i["alt"] for i in response.json()["images"]] == ["Remera renombrada"]


async def test_unknown_product_is_not_found(client: httpx.AsyncClient, admin: None) -> None:
    response = await _upload(client, "TP-999", _jpeg(200, 200))

    assert response.status_code == 404


async def test_without_session_is_401(client: httpx.AsyncClient) -> None:
    upload = await _upload(client, "TP-001", _jpeg(200, 200))
    delete = await client.delete("/admin/products/TP-001/images/1", headers=CSRF)
    order = await client.put("/admin/products/TP-001/images/order", json={"ids": []}, headers=CSRF)

    assert (upload.status_code, delete.status_code, order.status_code) == (401, 401, 401)


async def test_without_csrf_header_is_403(client: httpx.AsyncClient, code: str) -> None:
    response = await client.post(
        f"/admin/products/{code}/images", files={"file": ("foto.jpg", _jpeg(200, 200))}
    )

    assert response.status_code == 403
