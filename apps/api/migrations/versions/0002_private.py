from alembic import op
from db import Credential, Usage, Breakdown, Source

revision = "0002"
down_revision = "0001"
tables = [Credential, Usage, Breakdown, Source]


def upgrade():
    for model in tables:
        model.__table__.create(op.get_bind(), checkfirst=True)


def downgrade():
    for model in reversed(tables):
        model.__table__.drop(op.get_bind(), checkfirst=True)
