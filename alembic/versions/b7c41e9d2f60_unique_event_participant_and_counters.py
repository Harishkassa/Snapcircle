"""unique (user_id, event_id) on event_participants + backfill event counters

Revision ID: b7c41e9d2f60
Revises: a043d36fa09f
Create Date: 2026-12-17 20:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b7c41e9d2f60'
down_revision: Union[str, None] = 'a043d36fa09f'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    conn = op.get_bind()

    # Refuse (instead of silently deleting rows) if duplicate joins already exist.
    duplicates = conn.execute(sa.text(
        "SELECT user_id, event_id, COUNT(*) FROM event_participants "
        "GROUP BY user_id, event_id HAVING COUNT(*) > 1"
    )).fetchall()
    if duplicates:
        raise RuntimeError(
            f"{len(duplicates)} duplicate (user_id, event_id) rows in event_participants. "
            "Remove the extra rows by hand, then run this migration again."
        )

    op.create_unique_constraint(
        "uq_event_participant_user_event", "event_participants", ["user_id", "event_id"]
    )

    # The counters were never updated before; set them once from the real rows.
    op.execute(
        "UPDATE events e SET "
        "total_members = GREATEST((SELECT COUNT(*) FROM event_participants p WHERE p.event_id = e.event_id), 1), "
        "total_media = (SELECT COUNT(*) FROM event_photos ph WHERE ph.event_id = e.event_id)"
    )


def downgrade() -> None:
    op.drop_constraint("uq_event_participant_user_event", "event_participants", type_="unique")
