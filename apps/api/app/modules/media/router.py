"""Endpoints HTTP de las fotos de producto del admin. Sin lógica: delegan en el service."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.exceptions import RequestValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.db import get_session
from app.core.storage import Storage
from app.modules.auth.dependencies import AdminAccess, CsrfChecked
from app.modules.media import admin_service as service
from app.modules.media import home_slides
from app.modules.media.schemas import (
    AdminHomeBlock,
    AdminImage,
    AdminSlide,
    ImageOrder,
    SlideAlt,
)

admin_router = APIRouter(prefix="/admin/products/{code}/images", tags=["admin-media"])

_RESPONSES: dict[int | str, dict[str, Any]] = {
    401: {"description": "Sin sesión vigente."},
    404: {"description": "No hay un producto (o una foto del producto) con ese código o id."},
    422: {
        "description": (
            "Pedido inválido (``type``): ``not_an_image``, ``too_large``, "
            "``too_many_images`` (hasta 6) u ``order_mismatch``."
        )
    },
}


def _as_validation_error(error: service.InvalidImageError) -> RequestValidationError:
    return RequestValidationError(
        [{"loc": ("body", error.field), "msg": error.message, "type": error.type}]
    )


def _not_found() -> HTTPException:
    return HTTPException(status_code=404, detail="Producto o foto no encontrado.")


@admin_router.post("", status_code=201, dependencies=[CsrfChecked], responses=_RESPONSES)
async def upload_product_image(
    code: str,
    file: Annotated[UploadFile, File(description="La foto: JPEG, PNG, WebP o HEIC.")],
    admin: AdminAccess,
    session: Annotated[AsyncSession, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    storage: Storage,
) -> list[AdminImage]:
    """Suma una foto al final (la primera es la portada) y devuelve todas, en orden. La API
    la guarda en WebP de 1600 y 400 px."""
    data = await file.read(service.MAX_UPLOAD_BYTES + 1)
    try:
        return await service.add_image(session, storage, settings.media_base_url, code, data)
    except service.ProductNotFoundError as error:
        raise _not_found() from error
    except service.InvalidImageError as error:
        raise _as_validation_error(error) from error


@admin_router.delete("/{image_id}", dependencies=[CsrfChecked], responses=_RESPONSES)
async def delete_product_image(
    code: str,
    image_id: int,
    admin: AdminAccess,
    session: Annotated[AsyncSession, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    storage: Storage,
) -> list[AdminImage]:
    """Borra la foto y sus archivos. Devuelve las que quedan, en orden."""
    try:
        return await service.delete_image(session, storage, settings.media_base_url, code, image_id)
    except (service.ProductNotFoundError, service.ImageNotFoundError) as error:
        raise _not_found() from error


@admin_router.put("/order", dependencies=[CsrfChecked], responses=_RESPONSES)
async def reorder_product_images(
    code: str,
    body: ImageOrder,
    admin: AdminAccess,
    session: Annotated[AsyncSession, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> list[AdminImage]:
    """Ordena las fotos según ``ids``; la primera queda de portada."""
    try:
        return await service.reorder_images(session, settings.media_base_url, code, body.ids)
    except service.ProductNotFoundError as error:
        raise _not_found() from error
    except service.InvalidImageError as error:
        raise _as_validation_error(error) from error


home_router = APIRouter(prefix="/admin/home-blocks", tags=["admin-media"])

_BLOCK_RESPONSES: dict[int | str, dict[str, Any]] = {
    401: {"description": "Sin sesión vigente."},
    404: {"description": "El bloque no está en la configuración, o la foto no es suya."},
    422: {
        "description": (
            "Pedido inválido (``type``): ``not_an_image``, ``too_large``, "
            "``too_many_images`` (hasta 4) u ``order_mismatch``."
        )
    },
}


def _block_not_found() -> HTTPException:
    return HTTPException(status_code=404, detail="Bloque o foto no encontrado.")


@home_router.get("", responses={401: {"description": "Sin sesión vigente."}})
async def get_home_blocks(
    admin: AdminAccess,
    session: Annotated[AsyncSession, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> list[AdminHomeBlock]:
    """Los bloques de la home declarados en la configuración, con todas sus fotos."""
    return await home_slides.home_blocks(session, settings.store_config, settings.media_base_url)


@home_router.post(
    "/{block}/slides", status_code=201, dependencies=[CsrfChecked], responses=_BLOCK_RESPONSES
)
async def upload_home_slide(
    block: str,
    file: Annotated[UploadFile, File(description="La foto: JPEG, PNG, WebP o HEIC.")],
    admin: AdminAccess,
    session: Annotated[AsyncSession, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    storage: Storage,
    alt: Annotated[str, Form(max_length=300, description="Texto alternativo.")] = "",
) -> list[AdminSlide]:
    """Suma una foto al final del carrusel del bloque (hasta 4) y devuelve todas."""
    data = await file.read(service.MAX_UPLOAD_BYTES + 1)
    try:
        return await home_slides.add_slide(
            session, storage, settings.store_config, settings.media_base_url, block, data, alt
        )
    except home_slides.BlockNotFoundError as error:
        raise _block_not_found() from error
    except service.InvalidImageError as error:
        raise _as_validation_error(error) from error


@home_router.delete(
    "/{block}/slides/{slide_id}", dependencies=[CsrfChecked], responses=_BLOCK_RESPONSES
)
async def delete_home_slide(
    block: str,
    slide_id: int,
    admin: AdminAccess,
    session: Annotated[AsyncSession, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    storage: Storage,
) -> list[AdminSlide]:
    """Borra la foto y su archivo. Devuelve las que quedan, en orden."""
    try:
        return await home_slides.delete_slide(
            session, storage, settings.store_config, settings.media_base_url, block, slide_id
        )
    except (home_slides.BlockNotFoundError, home_slides.SlideNotFoundError) as error:
        raise _block_not_found() from error


@home_router.put("/{block}/slides/order", dependencies=[CsrfChecked], responses=_BLOCK_RESPONSES)
async def reorder_home_slides(
    block: str,
    body: ImageOrder,
    admin: AdminAccess,
    session: Annotated[AsyncSession, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> list[AdminSlide]:
    """Ordena las fotos del carrusel según ``ids``."""
    try:
        return await home_slides.reorder_slides(
            session, settings.store_config, settings.media_base_url, block, body.ids
        )
    except home_slides.BlockNotFoundError as error:
        raise _block_not_found() from error
    except service.InvalidImageError as error:
        raise _as_validation_error(error) from error


@home_router.patch(
    "/{block}/slides/{slide_id}", dependencies=[CsrfChecked], responses=_BLOCK_RESPONSES
)
async def update_home_slide(
    block: str,
    slide_id: int,
    body: SlideAlt,
    admin: AdminAccess,
    session: Annotated[AsyncSession, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> list[AdminSlide]:
    """Cambia el texto alternativo de una foto. Devuelve todas las del bloque."""
    try:
        return await home_slides.set_alt(
            session, settings.store_config, settings.media_base_url, block, slide_id, body.alt
        )
    except (home_slides.BlockNotFoundError, home_slides.SlideNotFoundError) as error:
        raise _block_not_found() from error
