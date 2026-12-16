"""Track the active WebSocket delivery attempt for safe ACKs."""
from alembic import op
import sqlalchemy as sa

revision = "0003_delivery_attempt_id"
down_revision = "0002_transactional_outbox"
branch_labels = None
depends_on = None


def upgrade():
    columns = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("events")}
    if "delivery_attempt_id" not in columns:
        op.add_column("events", sa.Column("delivery_attempt_id", sa.String(64), nullable=True))


def downgrade():
    columns = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("events")}
    if "delivery_attempt_id" in columns:
        op.drop_column("events", "delivery_attempt_id")
