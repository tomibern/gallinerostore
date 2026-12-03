"""Fotos de los carruseles de la home desde el panel: GET /admin/home-blocks y
POST/DELETE/PUT/PATCH /admin/home-blocks/{block}/slides.

Los bloques los declara la configuración (el fixture: «galeria» y «sin-fotos»). Hasta 4
fotos por bloque; borrar una borra su archivo; la home muestra el orden nuevo.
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
BLOCK = "sin-fotos"


def _jpeg(color: str = "red") -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (400, 300), color).save(buffer, format="JPEG")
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


async def _upload(
    client: httpx.AsyncClient, block: str = BLOCK, alt: str = "Una foto", color: str = "red"
) -> httpx.Response:
    return await client.post(
        f"/admin/home-blocks/{block}/slides",
        files={"file": ("foto.jpg", _jpeg(color), "image/jpeg")},
        data={"alt": alt},
        headers=CSRF,
    )


async def _uploaded(client: httpx.AsyncClient, alt: str) -> list[dict[str, Any]]:
    response = await _upload(client, alt=alt)
    assert response.status_code == 201, response.text
    slides: list[dict[str, Any]] = response.json()
    return slides


async def _home_slides(client: httpx.AsyncClient, block: str = BLOCK) -> list[dict[str, Any]]:
    blocks = (await client.get("/store")).json()["home_blocks"]
    slides: list[dict[str, Any]] = next(b for b in blocks if b["key"] == block)["slides"]
    return slides


async def test_blocks_follow_the_config(client: httpx.AsyncClient, admin: None) -> None:
    response = await client.get("/admin/home-blocks")

    assert response.status_code == 200
    assert [block["key"] for block in response.json()] == ["galeria", "sin-fotos"]


async def test_upload_adds_at_the_end_and_shows_in_the_home(
    client: httpx.AsyncClient, storage: ObjectStorage, admin: None
) -> None:
    await _uploaded(client, "Primera")
    slides = await _uploaded(client, "Segunda")

    assert [s["alt"] for s in slides] == ["Primera", "Segunda"]
    for slide in slides:
        assert slide["full"].endswith("-1600.webp")
        assert storage.exists(slide["full"].removeprefix("/media/"))
    assert await _home_slides(client) == [{"full": s["full"], "alt": s["alt"]} for s in slides]


async def test_at_most_four_per_block(client: httpx.AsyncClient, admin: None) -> None:
    for n in range(4):
        await _uploaded(client, f"Foto {n}")

    response = await _upload(client)

    assert response.status_code == 422
    assert response.json()["detail"][0]["type"] == "too_many_images"


async def test_not_an_image_is_rejected(client: httpx.AsyncClient, admin: None) -> None:
    response = await client.post(
        f"/admin/home-blocks/{BLOCK}/slides",
        files={"file": ("notas.txt", b"hola", "text/plain")},
        headers=CSRF,
    )

    assert response.status_code == 422
    assert response.json()["detail"][0]["type"] == "not_an_image"


async def test_reorder_changes_the_home(client: httpx.AsyncClient, admin: None) -> None:
    for alt in ("A", "B", "C"):
        slides = await _uploaded(client, alt)
    ids = [s["id"] for s in slides]

    response = await client.put(
        f"/admin/home-blocks/{BLOCK}/slides/order",
        json={"ids": [ids[2], ids[0], ids[1]]},
        headers=CSRF,
    )

    assert response.status_code == 200, response.text
    assert [s["alt"] for s in response.json()] == ["C", "A", "B"]
    assert [s["alt"] for s in await _home_slides(client)] == ["C", "A", "B"]

    bad = await client.put(
        f"/admin/home-blocks/{BLOCK}/slides/order", json={"ids": ids[:2]}, headers=CSRF
    )
    assert bad.status_code == 422
    assert bad.json()["detail"][0]["type"] == "order_mismatch"


async def test_delete_removes_the_file(
    client: httpx.AsyncClient, storage: ObjectStorage, admin: None
) -> None:
    for alt in ("A", "B"):
        slides = await _uploaded(client, alt)
    gone = slides[0]

    response = await client.delete(f"/admin/home-blocks/{BLOCK}/slides/{gone['id']}", headers=CSRF)

    assert response.status_code == 200, response.text
    assert [s["alt"] for s in response.json()] == ["B"]
    assert not storage.exists(gone["full"].removeprefix("/media/"))
    assert [s["alt"] for s in await _home_slides(client)] == ["B"]


async def test_edit_the_alt_text(client: httpx.AsyncClient, admin: None) -> None:
    slide = (await _uploaded(client, "Vieja"))[0]

    response = await client.patch(
        f"/admin/home-blocks/{BLOCK}/slides/{slide['id']}",
        json={"alt": "  La hinchada en la tribuna  "},
        headers=CSRF,
    )

    assert response.status_code == 200, response.text
    assert response.json()[0]["alt"] == "La hinchada en la tribuna"
    assert (await _home_slides(client))[0]["alt"] == "La hinchada en la tribuna"


async def test_a_slide_of_another_block_is_not_found(
    client: httpx.AsyncClient, admin: None
) -> None:
    slide = (await _uploaded(client, "Mía"))[0]

    response = await client.delete(f"/admin/home-blocks/galeria/slides/{slide['id']}", headers=CSRF)

    assert response.status_code == 404


async def test_unknown_block_is_404(client: httpx.AsyncClient, admin: None) -> None:
    upload = await _upload(client, block="no-existe")
    order = await client.put(
        "/admin/home-blocks/no-existe/slides/order", json={"ids": []}, headers=CSRF
    )

    assert (upload.status_code, order.status_code) == (404, 404)


async def test_without_session_is_401(client: httpx.AsyncClient) -> None:
    listing = await client.get("/admin/home-blocks")
    upload = await _upload(client)
    alt = await client.patch(
        f"/admin/home-blocks/{BLOCK}/slides/1", json={"alt": "x"}, headers=CSRF
    )

    assert (listing.status_code, upload.status_code, alt.status_code) == (401, 401, 401)
