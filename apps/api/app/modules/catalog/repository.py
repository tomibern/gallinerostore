"""Acceso a datos del catálogo con SQLAlchemy."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from sqlalchemy import ColumnElement, Select, case, exists, func, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload, selectinload

from app.core.models import Base
from app.modules.catalog.models import (
    PRODUCT_CODE_SEQUENCE,
    AdminFilter,
    Category,
    Collection,
    Product,
    ProductImage,
    ProductSize,
    ProductSort,
    ProductStatus,
    ProductTag,
    SaleMode,
    Section,
    Size,
    Tag,
    Version,
    catalog_products,
)


async def next_code_number(session: AsyncSession) -> int:
    """Próximo número de la secuencia de códigos. Nunca se repite, aunque haya rollback."""
    result = await session.execute(text(f"SELECT nextval('{PRODUCT_CODE_SEQUENCE}')"))
    return int(result.scalar_one())


def _section_column(sold_out_goes_on_order: bool) -> ColumnElement[str]:
    """La sección derivada: encargue, o stock agotado si los encargues están activos."""
    goes_on_order: ColumnElement[bool] = Product.sale_mode == SaleMode.ON_ORDER
    if sold_out_goes_on_order:
        goes_on_order = or_(goes_on_order, catalog_products.c.sold_out)
    return case((goes_on_order, Section.ON_ORDER.value), else_=Section.STOCK.value)


class Filter(StrEnum):
    """Filtros del listado, por el nombre que tienen en la query string."""

    CATEGORY = "category"
    VERSION = "version"
    COLLECTION = "collection"
    TAG = "tag"
    SIZE = "size"


@dataclass(frozen=True)
class ListingQuery:
    """Qué productos publicados se listan. Los filtros ya vienen limpios (el service
    saca los que no aplican); un filtro sin valores no filtra. ``search`` son las
    palabras que se buscan: todas tienen que aparecer, en el nombre o en el código."""

    section: Section | None
    sold_out_goes_on_order: bool
    featured: bool = False
    filters: Mapping[Filter, Sequence[str]] = field(default_factory=dict)
    search: Sequence[str] = ()


def _facet_model(facet: Filter) -> type[Version | Collection | Tag]:
    models: dict[Filter, type[Version | Collection | Tag]] = {
        Filter.VERSION: Version,
        Filter.COLLECTION: Collection,
        Filter.TAG: Tag,
    }
    return models[facet]


def _ids_by_slug(model: type[Version | Collection | Tag], slugs: Sequence[str]) -> Select[Any]:
    return select(model.id).where(model.slug.in_(slugs))


def _filter_condition(name: Filter, values: Sequence[str]) -> ColumnElement[bool]:
    """Condición de un filtro: sus valores se suman (O)."""
    match name:
        case Filter.CATEGORY:
            # Una categoría de nivel 1 incluye a sus hijas (hay dos niveles como máximo).
            chosen = select(Category.id).where(Category.slug.in_(values))
            return Product.category_id.in_(
                select(Category.id).where(
                    or_(Category.id.in_(chosen), Category.parent_id.in_(chosen))
                )
            )
        case Filter.VERSION:
            return Product.version_id.in_(_ids_by_slug(Version, values))
        case Filter.COLLECTION:
            return Product.collection_id.in_(_ids_by_slug(Collection, values))
        case Filter.TAG:
            return exists().where(
                ProductTag.product_id == Product.id,
                ProductTag.tag_id.in_(_ids_by_slug(Tag, values)),
            )
        case Filter.SIZE:
            # Por etiqueta: «M» matchea en todos los grupos de talles. Solo talles disponibles.
            return exists().where(
                ProductSize.product_id == Product.id,
                ProductSize.in_stock,
                ProductSize.size_id.in_(select(Size.id).where(Size.label.in_(values))),
            )


def _escape_like(text: str) -> str:
    """El texto tal cual dentro de un patrón de LIKE: sin comodines."""
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _search_condition(word: str) -> ColumnElement[bool]:
    """La palabra en el nombre o en el código, sin distinguir mayúsculas ni acentos."""
    pattern = func.unaccent(f"%{_escape_like(word)}%")
    return or_(
        *(
            func.unaccent(column).ilike(pattern, escape="\\")
            for column in (Product.name, Product.code)
        )
    )


def _conditions(query: ListingQuery, *, skip: Filter | None = None) -> list[ColumnElement[bool]]:
    """Publicado, de la sección, destacado si se pide, con cada filtro y cada palabra
    de la búsqueda (se cruzan: Y).
    ``skip`` deja uno afuera: cada faceta se cuenta sin su propio filtro, para poder
    sumar valores."""
    conditions: list[ColumnElement[bool]] = [Product.status == ProductStatus.PUBLISHED]
    if query.section is not None:
        section = _section_column(query.sold_out_goes_on_order)
        conditions.append(section == query.section.value)
    if query.featured:
        conditions.append(Product.featured.is_(True))
    conditions.extend(
        _filter_condition(name, values)
        for name, values in query.filters.items()
        if values and name is not skip
    )
    conditions.extend(_search_condition(word) for word in query.search)
    return conditions


def _order_by(sort: ProductSort) -> list[ColumnElement[Any]]:
    """Siempre termina en el id: un orden total, así la paginación no repite ni saltea."""
    match sort:
        case ProductSort.MANUAL:
            return [Product.sort_order.asc(), Product.created_at.desc(), Product.id.desc()]
        case ProductSort.NEWEST:
            return [Product.created_at.desc(), Product.id.desc()]
        case ProductSort.PRICE_ASC:
            return [Product.price.asc(), Product.id.asc()]
        case ProductSort.PRICE_DESC:
            return [Product.price.desc(), Product.id.desc()]


async def published_products(
    session: AsyncSession, query: ListingQuery, sort: ProductSort, *, limit: int, offset: int
) -> tuple[list[tuple[Product, Section, bool]], bool]:
    """Una página de productos publicados que cumplen la consulta, con su sección y si
    están agotados, y si hay más después. Pide una fila de más para saberlo sin contar."""
    section_column = _section_column(query.sold_out_goes_on_order).label("section")
    stmt = (
        select(Product, section_column, catalog_products.c.sold_out)
        .join(catalog_products, catalog_products.c.id == Product.id)
        .where(*_conditions(query))
        .options(selectinload(Product.images))
        # Los destacados van en su orden propio (el de la home), antes que el pedido.
        .order_by(
            *([Product.featured_position.asc().nulls_last()] if query.featured else []),
            *_order_by(sort),
        )
        .limit(limit + 1)
        .offset(offset)
    )
    result = (await session.execute(stmt)).all()
    rows = [
        (product, Section(section_value), bool(sold_out))
        for product, section_value, sold_out in result[:limit]
    ]
    return rows, len(result) > limit


async def count_published(session: AsyncSession, query: ListingQuery) -> int:
    """Cuántos productos publicados cumplen la consulta (todas las páginas)."""
    stmt = (
        select(func.count())
        .select_from(Product)
        .join(catalog_products, catalog_products.c.id == Product.id)
        .where(*_conditions(query))
    )
    return int(await session.scalar(stmt) or 0)


async def published_product_by_code(
    session: AsyncSession, code: str, sold_out_goes_on_order: bool
) -> tuple[Product, Section, bool] | None:
    """El producto publicado con ese código (sin distinguir mayúsculas), con su sección,
    si está agotado, y con fotos, talles, categoría, colección y versión ya cargados."""
    query = ListingQuery(section=None, sold_out_goes_on_order=sold_out_goes_on_order)
    section_column = _section_column(sold_out_goes_on_order).label("section")
    stmt = (
        select(Product, section_column, catalog_products.c.sold_out)
        .join(catalog_products, catalog_products.c.id == Product.id)
        .where(*_conditions(query), func.lower(Product.code) == code.lower())
        .options(
            selectinload(Product.images),
            selectinload(Product.sizes).joinedload(ProductSize.size),
            selectinload(Product.story_items),
            joinedload(Product.category),
            joinedload(Product.collection),
            joinedload(Product.version),
        )
    )
    row = (await session.execute(stmt)).first()
    if row is None:
        return None
    product, section_value, sold_out = row
    return product, Section(section_value), bool(sold_out)


async def published_products_with_sizes(
    session: AsyncSession, sold_out_goes_on_order: bool, *, limit: int
) -> list[tuple[Product, Section, bool]]:
    """Los primeros productos publicados (orden de «Destacados»), con su sección, si
    están agotados, y con sus talles y su categoría ya cargados."""
    query = ListingQuery(section=None, sold_out_goes_on_order=sold_out_goes_on_order)
    section_column = _section_column(sold_out_goes_on_order).label("section")
    stmt = (
        select(Product, section_column, catalog_products.c.sold_out)
        .join(catalog_products, catalog_products.c.id == Product.id)
        .where(*_conditions(query))
        .options(
            selectinload(Product.sizes).joinedload(ProductSize.size),
            joinedload(Product.category),
        )
        .order_by(*_order_by(ProductSort.MANUAL))
        .limit(limit)
    )
    result = (await session.execute(stmt)).all()
    return [(product, Section(section), bool(sold_out)) for product, section, sold_out in result]


@dataclass(frozen=True)
class AdminListingQuery:
    """Qué productos lista el admin: cualquier estado, con el filtro y cada palabra de
    la búsqueda (en el nombre o en el código)."""

    filter: AdminFilter
    sold_out_goes_on_order: bool
    search: Sequence[str] = ()


def _admin_conditions(query: AdminListingQuery) -> list[ColumnElement[bool]]:
    """Las condiciones del listado del admin: el filtro y cada palabra de la búsqueda."""
    conditions: list[ColumnElement[bool]] = [_search_condition(word) for word in query.search]
    match query.filter:
        case AdminFilter.DRAFT | AdminFilter.HIDDEN | AdminFilter.ARCHIVED:
            conditions.append(Product.status == ProductStatus(query.filter.value))
            return conditions
        case AdminFilter.STOCK | AdminFilter.ON_ORDER:
            section = _section_column(query.sold_out_goes_on_order)
            conditions.append(section == Section(query.filter.value).value)
        case AdminFilter.SOLD_OUT:
            conditions.append(catalog_products.c.sold_out)
        case AdminFilter.ALL:
            pass
    conditions.append(Product.status != ProductStatus.ARCHIVED)
    return conditions


async def admin_products(
    session: AsyncSession, query: AdminListingQuery, *, limit: int, offset: int
) -> tuple[list[tuple[Product, Section, bool]], bool]:
    """Una página del listado del admin (cualquier estado), del más nuevo al más viejo,
    con su sección, si está agotado y si hay más después. Trae fotos, talles y categoría."""
    section_column = _section_column(query.sold_out_goes_on_order).label("section")
    stmt = (
        select(Product, section_column, catalog_products.c.sold_out)
        .join(catalog_products, catalog_products.c.id == Product.id)
        .where(*_admin_conditions(query))
        .options(
            selectinload(Product.images),
            selectinload(Product.sizes).joinedload(ProductSize.size),
            joinedload(Product.category),
        )
        .order_by(Product.created_at.desc(), Product.id.desc())
        .limit(limit + 1)
        .offset(offset)
    )
    result = (await session.execute(stmt)).all()
    rows = [
        (product, Section(section_value), bool(sold_out))
        for product, section_value, sold_out in result[:limit]
    ]
    return rows, len(result) > limit


async def count_admin_products(session: AsyncSession, query: AdminListingQuery) -> int:
    """Cuántos productos tiene el listado del admin con ese filtro y esa búsqueda."""
    stmt = (
        select(func.count())
        .select_from(Product)
        .join(catalog_products, catalog_products.c.id == Product.id)
        .where(*_admin_conditions(query))
    )
    return int(await session.scalar(stmt) or 0)


async def sizes_in_group(session: AsyncSession, group: str) -> Sequence[Size]:
    """Los talles de un grupo, en su orden."""
    stmt = select(Size).where(Size.size_group == group).order_by(Size.sort_order, Size.id)
    return (await session.scalars(stmt)).all()


def _count_stmt(query: ListingQuery, skip: Filter) -> Select[Any]:
    """Base de una faceta: cuenta productos distintos con los demás filtros."""
    return (
        select()
        .select_from(Product)
        .join(catalog_products, catalog_products.c.id == Product.id)
        .where(*_conditions(query, skip=skip))
    )


async def count_by_category(session: AsyncSession, query: ListingQuery) -> dict[int, int]:
    """Productos por categoría asignada (sin sumar las hijas), sin el filtro de categoría."""
    stmt = (
        _count_stmt(query, Filter.CATEGORY)
        .add_columns(Product.category_id, func.count(Product.id.distinct()))
        .group_by(Product.category_id)
    )
    return {category_id: count for category_id, count in (await session.execute(stmt)).all()}


async def all_categories(session: AsyncSession) -> Sequence[Category]:
    return (await session.scalars(select(Category).order_by(Category.sort_order))).all()


async def count_collections(session: AsyncSession) -> int:
    return int(await session.scalar(select(func.count()).select_from(Collection)) or 0)


async def existing_values(
    session: AsyncSession, facet: Filter, values: Sequence[str]
) -> list[tuple[str, str]]:
    """(valor, nombre) de los valores pedidos que existen; los desconocidos no vuelven."""
    if facet is Filter.SIZE:
        stmt = select(Size.label, Size.label).where(Size.label.in_(values)).distinct()
    else:
        model = _facet_model(facet)
        stmt = (
            select(model.slug, model.name)
            .where(model.slug.in_(values))
            .order_by(model.sort_order, model.id)
        )
    return [(value, name) for value, name in (await session.execute(stmt)).all()]


async def facet_values(
    session: AsyncSession, query: ListingQuery, facet: Filter
) -> list[tuple[str, str, int]]:
    """(valor, nombre, productos) de una faceta con resultados, sin su propio filtro."""
    count = func.count(Product.id.distinct())
    stmt = _count_stmt(query, facet)
    match facet:
        case Filter.VERSION | Filter.COLLECTION:
            model = Version if facet is Filter.VERSION else Collection
            key = Product.version_id if facet is Filter.VERSION else Product.collection_id
            stmt = (
                stmt.join(model, model.id == key)
                .add_columns(model.slug, model.name, count)
                .group_by(model.id)
                .order_by(model.sort_order, model.id)
            )
        case Filter.TAG:
            stmt = (
                stmt.join(ProductTag, ProductTag.product_id == Product.id)
                .join(Tag, Tag.id == ProductTag.tag_id)
                .add_columns(Tag.slug, Tag.name, count)
                .group_by(Tag.id)
                .order_by(Tag.sort_order, Tag.id)
            )
        case Filter.SIZE:
            # Por etiqueta, sumando grupos; en el orden de carga de los talles.
            stmt = (
                stmt.join(ProductSize, ProductSize.product_id == Product.id)
                .join(Size, Size.id == ProductSize.size_id)
                .where(ProductSize.in_stock)
                .add_columns(Size.label, Size.label, count)
                .group_by(Size.label)
                .order_by(func.min(Size.id))
            )
        case Filter.CATEGORY:
            raise ValueError("La faceta de categoría se arma con count_by_category.")
    return [(value, name, n) for value, name, n in (await session.execute(stmt)).all()]


async def all_sizes(session: AsyncSession) -> Sequence[Size]:
    return (await session.scalars(select(Size))).all()


async def find_by_slug[T: (Category, Collection, Tag, Version)](
    session: AsyncSession, model: type[T], slug: str
) -> T | None:
    return await session.scalar(select(model).where(model.slug == slug))


async def products_with_slug(session: AsyncSession, slug: str) -> Sequence[Product]:
    """Todos los productos con ese slug (no es único: puede haber más de uno)."""
    stmt = (
        select(Product)
        .where(Product.slug == slug)
        .options(
            selectinload(Product.sizes),
            selectinload(Product.tags),
            selectinload(Product.story_items),
        )
    )
    return (await session.scalars(stmt)).all()


async def has_images(session: AsyncSession, product_id: int) -> bool:
    stmt = select(exists().where(ProductImage.product_id == product_id))
    return bool(await session.scalar(stmt))


def add(session: AsyncSession, instance: Base) -> None:
    session.add(instance)


async def flush(session: AsyncSession) -> None:
    await session.flush()


# --- Admin: editor de producto --------------------------------------------------------


async def admin_product_by_code(session: AsyncSession, code: str) -> Product | None:
    """El producto con ese código (sin distinguir mayúsculas), en cualquier estado, con
    categoría, colección, versión, etiquetas, talles, fotos e historia ya cargados."""
    stmt = (
        select(Product)
        .where(func.lower(Product.code) == code.lower())
        .options(
            selectinload(Product.sizes).joinedload(ProductSize.size),
            selectinload(Product.tags),
            selectinload(Product.images),
            selectinload(Product.story_items),
            joinedload(Product.category),
            joinedload(Product.collection),
            joinedload(Product.version),
        )
    )
    return await session.scalar(stmt)


async def all_ordered[T: (Collection, Tag, Version)](
    session: AsyncSession, model: type[T]
) -> Sequence[T]:
    """Todas las filas de una tabla de opciones, en su orden."""
    return (await session.scalars(select(model).order_by(model.sort_order, model.id))).all()


async def sizes_by_group(session: AsyncSession) -> dict[str, list[Size]]:
    """Los talles de cada grupo, en su orden."""
    sizes = await session.scalars(select(Size).order_by(Size.sort_order, Size.id))
    groups: dict[str, list[Size]] = {}
    for size in sizes:
        groups.setdefault(size.size_group, []).append(size)
    return groups


async def default_collection(session: AsyncSession) -> Collection | None:
    return await session.scalar(select(Collection).where(Collection.is_default))


async def tags_by_slug(session: AsyncSession, slugs: Sequence[str]) -> dict[str, Tag]:
    """Las etiquetas pedidas que existen, por slug."""
    tags = await session.scalars(select(Tag).where(Tag.slug.in_(slugs)))
    return {tag.slug: tag for tag in tags}


async def delete(session: AsyncSession, instance: Base) -> None:
    await session.delete(instance)


async def last_featured_position(session: AsyncSession) -> int | None:
    stmt = select(func.max(Product.featured_position))
    return await session.scalar(stmt)


async def featured_products(session: AsyncSession) -> Sequence[Product]:
    """Los destacados en cualquier estado (los archivados no tienen marca), en su orden,
    con sus fotos."""
    stmt = (
        select(Product)
        .where(Product.featured.is_(True))
        .options(selectinload(Product.images))
        .order_by(Product.featured_position.asc().nulls_last(), Product.id)
    )
    return (await session.scalars(stmt)).all()


async def commit(session: AsyncSession) -> None:
    await session.commit()
