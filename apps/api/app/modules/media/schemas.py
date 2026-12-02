"""Contrato HTTP de las fotos del admin."""

from pydantic import BaseModel, Field


class AdminImage(BaseModel):
    """Una foto de un producto como la ve el editor."""

    id: int = Field(description="Identificador de la foto, para borrarla u ordenarla.")
    full: str = Field(description="Ruta de la imagen completa (lado mayor 1600 px), bajo /media.")
    thumb: str = Field(description="Ruta de la miniatura (400 px), bajo /media.")
    alt: str = Field(description="Texto alternativo: el nombre del producto.")
    width: int
    height: int


class ImageOrder(BaseModel):
    """El orden nuevo de las fotos: todos sus ids, sin repetir. La primera es la portada."""

    ids: list[int]
