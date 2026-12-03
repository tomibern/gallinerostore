"""Acceso a datos de las fotos de producto."""

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.modules.catalog.models import Product
from app.modules.settings.models import HomeSlide


async def product_with_images(session: AsyncSession, code: str) -> Product | None:
    """El producto con ese código (sin distinguir mayúsculas) y sus fotos en orden."""
    stmt = (
        select(Product)
        .where(func.lower(Product.code) == code.lower())
        .options(selectinload(Product.images))
    )
    return await session.scalar(stmt)


async def block_slides(session: AsyncSession, block: str) -> list[HomeSlide]:
    """Las fotos de un bloque, en orden."""
    stmt = (
        select(HomeSlide)
        .where(HomeSlide.block == block)
        .order_by(HomeSlide.sort_order, HomeSlide.id)
    )
    return list((await session.scalars(stmt)).all())


def add(session: AsyncSession, slide: HomeSlide) -> None:
    session.add(slide)


async def delete(session: AsyncSession, slide: HomeSlide) -> None:
    await session.delete(slide)


async def commit(session: AsyncSession) -> None:
    await session.commit()
