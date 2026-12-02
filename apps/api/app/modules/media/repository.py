"""Acceso a datos de las fotos de producto."""

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.modules.catalog.models import Product


async def product_with_images(session: AsyncSession, code: str) -> Product | None:
    """El producto con ese código (sin distinguir mayúsculas) y sus fotos en orden."""
    stmt = (
        select(Product)
        .where(func.lower(Product.code) == code.lower())
        .options(selectinload(Product.images))
    )
    return await session.scalar(stmt)


async def commit(session: AsyncSession) -> None:
    await session.commit()
