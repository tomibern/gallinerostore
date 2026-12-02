"""featured position

El orden de los destacados de la home, aparte del orden manual del catálogo
(``sort_order``). Los destacados actuales quedan en el orden en que la home ya los
mostraba: por ``sort_order`` y, a igual orden, el más nuevo primero.

Revision ID: 9f1b3d5e7a20
Revises: 7d4a9c2e1f63
Create Date: 2026-12-02 12:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "9f1b3d5e7a20"
down_revision: str | Sequence[str] | None = "7d4a9c2e1f63"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("products", sa.Column("featured_position", sa.Integer(), nullable=True))
    op.execute(
        """
        UPDATE products
        SET featured_position = ranked.position
        FROM (
            SELECT id,
                   row_number() OVER (ORDER BY sort_order, created_at DESC, id DESC) - 1
                       AS position
            FROM products
            WHERE featured
        ) AS ranked
        WHERE products.id = ranked.id
        """
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("products", "featured_position")
