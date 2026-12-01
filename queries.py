"""Queue SQL queries using text() and named bound parameters."""

from sqlalchemy import text

from models import db


WAITING_LIST = text("""
    SELECT t.id,
           u.name AS person,
           u.mobile_number,
           s.name AS service,
           t.status,
           t.created_at
    FROM tickets t
    JOIN users u ON u.id = t.user_id
    JOIN services s ON s.id = t.service_id
    WHERE t.status IN ('waiting', 'called')
      AND (CAST(:service_id AS integer) IS NULL OR t.service_id = :service_id)
    ORDER BY t.created_at, t.id
""")


def waiting_list(service_id=None):
    """Return active tickets and resident/service details in one query."""
    return db.session.execute(
        WAITING_LIST, {"service_id": service_id}
    ).mappings().all()
