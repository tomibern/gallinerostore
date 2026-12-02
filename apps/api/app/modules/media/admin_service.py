"""Fotos de producto desde el panel: subir, borrar y ordenar.

Reglas: de 0 a 6 fotos por producto (publicar exige al menos una, eso lo valida
``catalog``); la primera por orden es la portada; el texto alternativo es el nombre
del producto. Cada foto subida tiene un nombre único en el bucket, así reordenar o
borrar nunca pisa archivos de otra.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from uuid import uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.storage import ObjectStorage
from app.modules.catalog.models import Product, ProductImage
from app.modules.media import repository
from app.modules.media.schemas import AdminImage
from app.modules.media.service import NotAnImageError, store_product_image

MAX_PRODUCT_IMAGES = 6
# Lo que llega ya viene achicado por el panel (ADR 0007); esto solo corta abusos.
MAX_UPLOAD_BYTES = 10 * 1024 * 1024


@dataclass(frozen=True)
class InvalidImageError(ValueError):
    """Un pedido de fotos que no se puede aplicar. ``type`` va al error 422."""

    field: str
    type: str
    message: str


class ProductNotFoundError(LookupError):
    pass


class ImageNotFoundError(LookupError):
    pass


def images_out(images: Sequence[ProductImage], media_base_url: str) -> list[AdminImage]:
    base = media_base_url.rstrip("/")
    return [
        AdminImage(
            id=image.id,
            full=f"{base}/{image.path_full}",
            thumb=f"{base}/{image.path_thumb}",
            alt=image.alt,
            width=image.width,
            height=image.height,
        )
        for image in images
    ]


async def _product(session: AsyncSession, code: str) -> Product:
    product = await repository.product_with_images(session, code)
    if product is None:
        raise ProductNotFoundError(code)
    return product


def _renumber(product: Product) -> None:
    for position, image in enumerate(product.images):
        image.sort_order = position


async def add_image(
    session: AsyncSession, storage: ObjectStorage, media_base_url: str, code: str, data: bytes
) -> list[AdminImage]:
    """Procesa la foto, la sube al final y devuelve todas las fotos en orden."""
    product = await _product(session, code)
    if len(product.images) >= MAX_PRODUCT_IMAGES:
        raise InvalidImageError(
            "file", "too_many_images", f"Un producto tiene hasta {MAX_PRODUCT_IMAGES} fotos."
        )
    if len(data) > MAX_UPLOAD_BYTES:
        raise InvalidImageError("file", "too_large", "La foto pesa demasiado.")
    try:
        stored = store_product_image(
            storage, product.code, len(product.images), data, name=uuid4().hex
        )
    except NotAnImageError as error:
        raise InvalidImageError("file", "not_an_image", "El archivo no es una imagen.") from error
    product.images.append(ProductImage.from_stored(product.id, stored, alt=product.name))
    await repository.commit(session)
    return images_out(product.images, media_base_url)


async def delete_image(
    session: AsyncSession, storage: ObjectStorage, media_base_url: str, code: str, image_id: int
) -> list[AdminImage]:
    """Borra la foto y sus dos archivos. Las demás conservan su orden."""
    product = await _product(session, code)
    image = next((i for i in product.images if i.id == image_id), None)
    if image is None:
        raise ImageNotFoundError(image_id)
    product.images.remove(image)
    _renumber(product)
    await repository.commit(session)
    # Después del commit: si falla el bucket, queda un archivo huérfano, no una foto rota.
    storage.delete([image.path_full, image.path_thumb])
    return images_out(product.images, media_base_url)


async def reorder_images(
    session: AsyncSession, media_base_url: str, code: str, ids: Sequence[int]
) -> list[AdminImage]:
    """Pone las fotos en el orden de ``ids``, que tiene que nombrarlas a todas una vez."""
    product = await _product(session, code)
    by_id = {image.id: image for image in product.images}
    if sorted(ids) != sorted(by_id):
        raise InvalidImageError(
            "ids", "order_mismatch", "El orden tiene que incluir cada foto una sola vez."
        )
    product.images = [by_id[image_id] for image_id in ids]
    _renumber(product)
    await repository.commit(session)
    return images_out(product.images, media_base_url)
