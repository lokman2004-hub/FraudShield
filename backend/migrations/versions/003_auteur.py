"""Associer les nouveaux imports à un analyste sans attribuer les anciens."""

import sqlalchemy as sa
from alembic import op

revision = "003"
down_revision = "002"


def upgrade():
    op.add_column(
        "imports",
        sa.Column("analyste_id", sa.BigInteger(), sa.ForeignKey("analystes.id")),
    )
    op.create_check_constraint(
        "compteurs_valides",
        "imports",
        "lignes >= transactions AND transactions >= alertes AND alertes >= 0",
    )


def downgrade():
    op.drop_constraint("compteurs_valides", "imports", type_="check")
    op.drop_column("imports", "analyste_id")
