"""Tablas del catálogo: productos, talles, categorías, colecciones y versiones."""

from datetime import datetime
from enum import StrEnum

from sqlalchemy import (
    BigInteger,
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Table,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.models import Base, text_enum
from app.modules.media.service import StoredImage


class SaleMode(StrEnum):
    """Modo de venta: define en qué sección aparece el producto."""

    STOCK = "stock"
    ON_ORDER = "on_order"


class Section(StrEnum):
    """Sección del catálogo público. Se calcula, no se guarda: un producto de stock
    agotado aparece en Por encargue."""

    STOCK = "stock"
    ON_ORDER = "on_order"


class Availability(StrEnum):
    """Disponibilidad del producto de cara al cliente, ya calculada."""

    IN_STOCK = "in_stock"
    ON_ORDER = "on_order"
    # Agotado que pasó a Por encargue.
    SOLD_OUT_ON_ORDER = "sold_out_on_order"
    # Agotado con los encargues apagados: sigue en En stock.
    SOLD_OUT = "sold_out"


class SizeStatus(StrEnum):
    """Estado de un talle en el detalle, ya calculado. Todos son elegibles."""

    IN_STOCK = "in_stock"
    # De stock y sin stock: se muestra tachado, pero se puede consultar.
    OUT_OF_STOCK = "out_of_stock"
    # Encargue, o agotado que pasó a Por encargue: se pide en cualquier talle del grupo.
    ON_ORDER = "on_order"


class ProductSort(StrEnum):
    """Orden del listado. ``manual`` es el que el visitante ve como «Destacados»."""

    MANUAL = "manual"  # orden manual del admin y, a igual orden, el más nuevo
    NEWEST = "newest"
    PRICE_ASC = "price_asc"
    PRICE_DESC = "price_desc"


class AdminFilter(StrEnum):
    """Filtro del listado del admin. Los de sección y «agotados» dejan afuera a los
    archivados, igual que «todos»; los de estado traen solo ese estado."""

    ALL = "all"
    STOCK = "stock"
    ON_ORDER = "on_order"
    SOLD_OUT = "sold_out"
    DRAFT = "draft"
    HIDDEN = "hidden"
    ARCHIVED = "archived"


class ProductStatus(StrEnum):
    """Estado: borrador → publicado ↔ oculto → archivado."""

    DRAFT = "draft"
    PUBLISHED = "published"
    HIDDEN = "hidden"
    ARCHIVED = "archived"


class Size(Base):
    __tablename__ = "sizes"
    __table_args__ = (UniqueConstraint("size_group", "label"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    label: Mapped[str] = mapped_column(String(20))
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    size_group: Mapped[str] = mapped_column(String(40))


class Category(Base):
    __tablename__ = "categories"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    slug: Mapped[str] = mapped_column(String(100), unique=True)
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("categories.id"))
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    size_group: Mapped[str] = mapped_column(String(40))


class Collection(Base):
    __tablename__ = "collections"
    __table_args__ = (
        # Una sola colección por defecto: índice único sobre las filas con is_default.
        Index(
            "uq_collections_single_default",
            "is_default",
            unique=True,
            postgresql_where=text("is_default"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    slug: Mapped[str] = mapped_column(String(100), unique=True)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)


class Version(Base):
    __tablename__ = "versions"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    slug: Mapped[str] = mapped_column(String(100), unique=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)


class Product(Base):
    __tablename__ = "products"

    id: Mapped[int] = mapped_column(primary_key=True)
    # Código permanente (ABC-014, con el prefijo de config/store.toml): lo asigna el
    # service al crear el producto.
    code: Mapped[str] = mapped_column(String(20), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    # No es único: el producto se identifica por código (renombrar no rompe links).
    slug: Mapped[str] = mapped_column(String(220), index=True)
    description: Mapped[str | None] = mapped_column(Text)
    category_id: Mapped[int] = mapped_column(ForeignKey("categories.id"))
    collection_id: Mapped[int] = mapped_column(ForeignKey("collections.id"))
    version_id: Mapped[int | None] = mapped_column(ForeignKey("versions.id"))
    season: Mapped[str | None] = mapped_column(String(40))
    sale_mode: Mapped[SaleMode] = mapped_column(text_enum(SaleMode, "sale_mode"))
    # En la unidad menor de la moneda (ADR 0002).
    price: Mapped[int] = mapped_column(BigInteger)
    compare_at_price: Mapped[int | None] = mapped_column(BigInteger)
    status: Mapped[ProductStatus] = mapped_column(
        text_enum(ProductStatus, "product_status"), default=ProductStatus.DRAFT
    )
    featured: Mapped[bool] = mapped_column(Boolean, default=False)
    # Lugar entre los destacados de la home (0 = primero). Solo en los destacados: lo
    # mantiene ``catalog.service.set_featured``. Aparte de ``sort_order``, que es el orden
    # manual del catálogo.
    featured_position: Mapped[int | None] = mapped_column(Integer)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    model_group: Mapped[str | None] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    category: Mapped[Category] = relationship()
    collection: Mapped[Collection] = relationship()
    version: Mapped[Version | None] = relationship()
    sizes: Mapped[list["ProductSize"]] = relationship(
        back_populates="product", cascade="all, delete-orphan"
    )
    tags: Mapped[list["Tag"]] = relationship(secondary="product_tags")
    # En orden: la primera es la portada.
    images: Mapped[list["ProductImage"]] = relationship(
        back_populates="product",
        cascade="all, delete-orphan",
        order_by="ProductImage.sort_order",
    )
    # En el orden de carga; el service los agrupa por tipo.
    story_items: Mapped[list["ProductStoryItem"]] = relationship(
        cascade="all, delete-orphan",
        order_by="[ProductStoryItem.sort_order, ProductStoryItem.id]",
    )


class ProductSize(Base):
    __tablename__ = "product_sizes"

    product_id: Mapped[int] = mapped_column(
        ForeignKey("products.id", ondelete="CASCADE"), primary_key=True
    )
    size_id: Mapped[int] = mapped_column(ForeignKey("sizes.id"), primary_key=True)
    # Solo productos de stock: un encargue se pide en cualquier talle del grupo de
    # su categoría y no tiene filas acá.
    in_stock: Mapped[bool] = mapped_column(Boolean, default=True)

    product: Mapped[Product] = relationship(back_populates="sizes")
    size: Mapped[Size] = relationship()


class Tag(Base):
    """Etiqueta libre, varias por producto: filtros secundarios y colecciones de la home."""

    __tablename__ = "tags"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    slug: Mapped[str] = mapped_column(String(100), unique=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)


class ProductTag(Base):
    __tablename__ = "product_tags"

    product_id: Mapped[int] = mapped_column(
        ForeignKey("products.id", ondelete="CASCADE"), primary_key=True
    )
    tag_id: Mapped[int] = mapped_column(ForeignKey("tags.id", ondelete="CASCADE"), primary_key=True)


class StoryItemKind(StrEnum):
    """Tipo de ítem de la historia del producto."""

    MILESTONE = "milestone"  # hito: año, título y anécdota
    STAT = "stat"  # cifra
    FUN_FACT = "fun_fact"  # ¿Sabías que…?


class ProductStoryItem(Base):
    """Ítem de la historia del producto. Sin ítems, la sección no se muestra."""

    __tablename__ = "product_story_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(
        ForeignKey("products.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[StoryItemKind] = mapped_column(text_enum(StoryItemKind, "story_item_kind"))
    year: Mapped[int | None] = mapped_column(Integer)
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str | None] = mapped_column(Text)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)


class ProductImage(Base):
    __tablename__ = "product_images"

    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(
        ForeignKey("products.id", ondelete="CASCADE"), index=True
    )
    # Claves dentro del bucket, nunca URLs: el dominio de las fotos puede cambiar.
    path_full: Mapped[str] = mapped_column(String(300))
    path_thumb: Mapped[str] = mapped_column(String(300))
    alt: Mapped[str] = mapped_column(String(300))
    width: Mapped[int] = mapped_column(Integer)
    height: Mapped[int] = mapped_column(Integer)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)

    product: Mapped[Product] = relationship(back_populates="images")

    @classmethod
    def from_stored(cls, product_id: int, stored: StoredImage, alt: str) -> "ProductImage":
        """La fila para una imagen ya subida: rutas, medidas y posición salen de ``stored``."""
        return cls(
            product_id=product_id,
            path_full=stored.path_full,
            path_thumb=stored.path_thumb,
            alt=alt,
            width=stored.width,
            height=stored.height,
            sort_order=stored.position,
        )


# Secuencia de códigos: nunca reutiliza números aunque se borren productos.
PRODUCT_CODE_SEQUENCE = "product_code_seq"

# Vista de solo lectura para el catálogo público: calcula «agotado» (producto
# de stock sin ningún talle disponible). La crea la migración; no la toca
# autogenerate (ver alembic/env.py).
catalog_products = Table(
    "catalog_products",
    Base.metadata,
    Column("id", Integer, primary_key=True),
    Column("sold_out", Boolean),
    info={"is_view": True},
)
