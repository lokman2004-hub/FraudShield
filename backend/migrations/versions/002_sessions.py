"""Comptes analystes et sessions révocables."""

from alembic import op

revision = "002"
down_revision = "001"


def upgrade():
    op.execute("""
    CREATE TABLE analystes (
        id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        email text NOT NULL UNIQUE CHECK (email = lower(trim(email))),
        mot_de_passe_hash text NOT NULL
    );
    CREATE TABLE sessions (
        empreinte bytea PRIMARY KEY,
        analyste_id bigint NOT NULL REFERENCES analystes(id) ON DELETE CASCADE,
        expiration timestamptz NOT NULL
    );
    CREATE INDEX sessions_expiration ON sessions(expiration);
    CREATE INDEX sessions_analyste ON sessions(analyste_id);
    """)


def downgrade():
    op.execute("DROP TABLE sessions, analystes")
