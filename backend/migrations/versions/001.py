from alembic import op

revision = "001"
down_revision = None


def upgrade():
    op.execute("""
    CREATE TABLE imports (
      id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
      date timestamptz NOT NULL DEFAULT now(),
      lignes int NOT NULL, transactions int NOT NULL, alertes int NOT NULL,
      seuil_ae double precision NOT NULL, seuil_lstm double precision NOT NULL,
      version text NOT NULL
    );
    CREATE TABLE achats (
      id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
      cle text UNIQUE NOT NULL, carte text NOT NULL,
      import_id bigint NOT NULL REFERENCES imports,
      date timestamp NOT NULL, montant double precision NOT NULL CHECK(montant>=0),
      categorie text NOT NULL, ae double precision NOT NULL, lstm double precision NOT NULL
    );
    CREATE INDEX historique ON achats(carte,date,id);
    CREATE INDEX lot ON achats(import_id);
    CREATE INDEX periode ON achats(date);
    CREATE TABLE alertes (
      id bigint PRIMARY KEY REFERENCES achats,
      modele text NOT NULL CHECK(modele IN ('AE','LSTM','Duo')),
      sequence bigint[] NOT NULL CHECK(cardinality(sequence) BETWEEN 1 AND 10)
    );
    CREATE INDEX declencheur ON alertes(modele);
    """)


def downgrade():
    op.execute("DROP TABLE alertes, achats, imports")
