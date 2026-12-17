from alembic import op
from db import Base

revision = "0001"
down_revision = None


def upgrade():
    c = op.get_bind()
    if c.dialect.name == "postgresql":
        op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    Base.metadata.create_all(c)
    if c.dialect.name == "postgresql":
        op.execute(
            "CREATE INDEX IF NOT EXISTS paper_search ON papers USING gin(to_tsvector('english',body))"
        )
        op.execute(
            "CREATE INDEX IF NOT EXISTS paper_vectors ON papers USING hnsw(vec vector_cosine_ops)"
        )


def downgrade():
    Base.metadata.drop_all(op.get_bind())
