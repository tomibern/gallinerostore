"""Fotos de los carruseles de la home desde el panel: subir, borrar, ordenar y editar el
texto alternativo.

Cada bloque lo declara la configuración de la tienda (``[home] blocks``); uno que no
está ahí no existe. Hasta 4 fotos por bloque. Como las fotos de producto, cada una
tiene un nombre único en el bucket.
"""

from collections.abc import Sequence
from uuid import uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import StoreConfig
from app.core.storage import ObjectStorage
from app.modules.media import repository
from app.modules.media.admin_service import MAX_UPLOAD_BYTES, InvalidImageError
from app.modules.media.schemas import AdminHomeBlock, AdminSlide
from app.modules.media.service import NotAnImageError, store_home_slide
from app.modules.settings.models import HomeSlide
from app.modules.settings.service import MAX_SLIDES_PER_BLOCK


class BlockNotFoundError(LookupError):
    pass


class SlideNotFoundError(LookupError):
    pass


def _check_block(config: StoreConfig, block: str) -> None:
    if block not in config.home.blocks:
        raise BlockNotFoundError(block)


def _out(slides: Sequence[HomeSlide], media_base_url: str) -> list[AdminSlide]:
    base = media_base_url.rstrip("/")
    return [
        AdminSlide(id=slide.id, full=f"{base}/{slide.path_full}", alt=slide.alt) for slide in slides
    ]


def _renumber(slides: Sequence[HomeSlide]) -> None:
    for position, slide in enumerate(slides):
        slide.sort_order = position


async def home_blocks(
    session: AsyncSession, config: StoreConfig, media_base_url: str
) -> list[AdminHomeBlock]:
    """Los bloques de la configuración, en su orden, con todas sus fotos."""
    return [
        AdminHomeBlock(
            key=block, slides=_out(await repository.block_slides(session, block), media_base_url)
        )
        for block in config.home.blocks
    ]


async def add_slide(
    session: AsyncSession,
    storage: ObjectStorage,
    config: StoreConfig,
    media_base_url: str,
    block: str,
    data: bytes,
    alt: str,
) -> list[AdminSlide]:
    """Suma una foto al final del carrusel y devuelve todas, en orden."""
    _check_block(config, block)
    slides = await repository.block_slides(session, block)
    if len(slides) >= MAX_SLIDES_PER_BLOCK:
        raise InvalidImageError(
            "file", "too_many_images", f"Un bloque tiene hasta {MAX_SLIDES_PER_BLOCK} fotos."
        )
    if len(data) > MAX_UPLOAD_BYTES:
        raise InvalidImageError("file", "too_large", "La foto pesa demasiado.")
    try:
        path = store_home_slide(storage, block, len(slides), data, name=uuid4().hex)
    except NotAnImageError as error:
        raise InvalidImageError("file", "not_an_image", "El archivo no es una imagen.") from error
    slide = HomeSlide(block=block, path_full=path, alt=alt.strip(), sort_order=len(slides))
    repository.add(session, slide)
    await repository.commit(session)
    return _out([*slides, slide], media_base_url)


async def _slide(
    session: AsyncSession, block: str, slide_id: int
) -> tuple[list[HomeSlide], HomeSlide]:
    slides = await repository.block_slides(session, block)
    slide = next((s for s in slides if s.id == slide_id), None)
    if slide is None:
        raise SlideNotFoundError(slide_id)
    return slides, slide


async def delete_slide(
    session: AsyncSession,
    storage: ObjectStorage,
    config: StoreConfig,
    media_base_url: str,
    block: str,
    slide_id: int,
) -> list[AdminSlide]:
    """Borra la foto y su archivo. Las demás conservan su orden."""
    _check_block(config, block)
    slides, slide = await _slide(session, block, slide_id)
    await repository.delete(session, slide)
    rest = [s for s in slides if s.id != slide_id]
    _renumber(rest)
    await repository.commit(session)
    storage.delete([slide.path_full])
    return _out(rest, media_base_url)


async def reorder_slides(
    session: AsyncSession,
    config: StoreConfig,
    media_base_url: str,
    block: str,
    ids: Sequence[int],
) -> list[AdminSlide]:
    """Pone las fotos en el orden de ``ids``, que tiene que nombrarlas a todas una vez."""
    _check_block(config, block)
    slides = await repository.block_slides(session, block)
    by_id = {slide.id: slide for slide in slides}
    if sorted(ids) != sorted(by_id):
        raise InvalidImageError(
            "ids", "order_mismatch", "El orden tiene que incluir cada foto una sola vez."
        )
    ordered = [by_id[slide_id] for slide_id in ids]
    _renumber(ordered)
    await repository.commit(session)
    return _out(ordered, media_base_url)


async def set_alt(
    session: AsyncSession,
    config: StoreConfig,
    media_base_url: str,
    block: str,
    slide_id: int,
    alt: str,
) -> list[AdminSlide]:
    """Cambia el texto alternativo de una foto."""
    _check_block(config, block)
    slides, slide = await _slide(session, block, slide_id)
    slide.alt = alt.strip()
    await repository.commit(session)
    return _out(slides, media_base_url)
