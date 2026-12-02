"""Queue SQL queries using text() and named bound parameters."""

from sqlalchemy import text

from models import Ticket, db


NEXT = {
    "waiting": {"called", "left"},
    "called": {"served", "no-show", "waiting"},
}


def change_ticket_status(ticket_id, new_status):
    """Apply the same locked status transition for web and API requests."""
    ticket = db.session.scalar(
        db.select(Ticket)
        .where(Ticket.id == ticket_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if ticket is None:
        return None
    if new_status not in NEXT.get(ticket.status, set()):
        raise ValueError(f"Cannot go from {ticket.status} to {new_status}.")
    ticket.status = new_status
    if new_status == "waiting":
        ticket.called_at = None
    else:
        timestamp = {
            "called": "called_at", "served": "served_at",
            "no-show": "no_show_at", "left": "left_at",
        }[new_status]
        setattr(ticket, timestamp, db.func.now())
    db.session.commit()
    return ticket


WAITING_LIST = text("""
    SELECT t.id,
           u.name AS person,
           u.mobile_number,
           s.name AS service,
           t.status,
           t.created_at,
           t.status = 'waiting' AND t.created_at < now() - (
               SELECT AVG(called_at - created_at)
               FROM tickets
               WHERE called_at IS NOT NULL
           ) AS waiting_long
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


POSITION = text("""
    WITH line AS (
        SELECT id,
               ROW_NUMBER() OVER (
                   PARTITION BY service_id ORDER BY created_at, id
               ) AS position,
               COUNT(*) OVER (PARTITION BY service_id) AS in_line
        FROM tickets
        WHERE status = 'waiting'
    )
    SELECT position, in_line FROM line WHERE id = :ticket_id
""")


def queue_position(ticket_id):
    """Return position and total waiting, or (None, None) outside the line."""
    row = db.session.execute(POSITION, {"ticket_id": ticket_id}).first()
    return (row.position, row.in_line) if row else (None, None)


def call_next(service_id):
    """Lock and call the oldest waiting ticket for one laundry service."""
    statement = (
        db.select(Ticket)
        .filter_by(service_id=service_id, status="waiting")
        .order_by(Ticket.created_at, Ticket.id)
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    ticket = db.session.scalars(statement).first()
    if ticket is None:
        return None
    ticket.status = "called"
    ticket.called_at = db.func.now()
    db.session.commit()
    return ticket


DAILY_SUMMARY = text("""
    WITH daily AS (
        SELECT (created_at AT TIME ZONE 'Asia/Manila')::date AS day,
               COUNT(*) AS joined,
               COUNT(*) FILTER (WHERE status = 'served') AS served,
               COUNT(*) FILTER (WHERE status = 'no-show') AS no_show,
               COUNT(*) FILTER (WHERE status = 'left') AS left_queue
        FROM tickets
        WHERE (created_at AT TIME ZONE 'Asia/Manila')::date
              BETWEEN (now() AT TIME ZONE 'Asia/Manila')::date - 6
                  AND (now() AT TIME ZONE 'Asia/Manila')::date
        GROUP BY 1
    )
    SELECT day, joined, served, no_show, left_queue,
           ROUND(100.0 * served / joined, 1) AS served_pct
    FROM daily
    ORDER BY day DESC
""")


def daily_summary():
    """Summarize tickets by their local join date over the last seven days."""
    return db.session.execute(DAILY_SUMMARY).mappings().all()


SERVICES_TODAY = text("""
    SELECT s.name,
           COUNT(t.id) AS tickets,
           AVG(t.called_at - t.created_at) AS avg_wait
    FROM services s
    LEFT JOIN tickets t
           ON t.service_id = s.id
          AND (t.created_at AT TIME ZONE 'Asia/Manila')::date
              = (now() AT TIME ZONE 'Asia/Manila')::date
    GROUP BY s.id, s.name
    ORDER BY tickets DESC, s.name, s.id
""")


def services_today():
    """Include every laundry service, even those with no tickets today."""
    return db.session.execute(SERVICES_TODAY).mappings().all()


DEPARTURES_BY_SERVICE = text("""
    SELECT (t.left_at AT TIME ZONE 'Asia/Manila')::date AS day,
           s.name AS service,
           COUNT(*) AS left_queue
    FROM tickets t
    JOIN services s ON s.id = t.service_id
    WHERE t.status = 'left'
      AND (t.left_at AT TIME ZONE 'Asia/Manila')::date
          BETWEEN (now() AT TIME ZONE 'Asia/Manila')::date - 6
              AND (now() AT TIME ZONE 'Asia/Manila')::date
    GROUP BY 1, s.id, s.name
    ORDER BY day DESC, s.name, s.id
""")


def departures_by_service():
    """Count departures by local leave date and service for Mang Ernie."""
    return db.session.execute(DEPARTURES_BY_SERVICE).mappings().all()
