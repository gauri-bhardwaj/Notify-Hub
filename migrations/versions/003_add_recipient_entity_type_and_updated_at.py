from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "003_add_recipient_entity_type_and_updated_at"
down_revision: Union[str, None] = "002_create_recipients"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "recipients",
        sa.Column("entity_type", sa.String(length=20), nullable=False, server_default="agent"),
    )
    op.add_column(
        "recipients",
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
    )


def downgrade() -> None:
    op.drop_column("recipients", "updated_at")
    op.drop_column("recipients", "entity_type")
