"""LaundryQ REST API read endpoints and shared JSON errors."""

from flask import Blueprint, current_app, request
from sqlalchemy import func
from werkzeug.exceptions import BadRequest, HTTPException, NotFound

from models import Service, Ticket, db
from queries import queue_position

api = Blueprint("api", __name__, url_prefix="/api/v1")
STATUSES = {"waiting", "called", "served", "no-show", "left"}


def problem(status, title, errors=None):
    """Return the shared API error shape."""
    body = {"title": title, "status": status}
    if errors:
        body["errors"] = errors
    return body, status


@api.errorhandler(HTTPException)
def http_error(error):
    title = error.description if error.code == 400 else error.name
    body, _ = problem(error.code, title)
    response = error.get_response()
    response.set_data(current_app.json.dumps(body))
    response.mimetype = "application/json"
    return response


@api.app_errorhandler(404)
@api.app_errorhandler(405)
def routing_error(error):
    if request.path == api.url_prefix or request.path.startswith(api.url_prefix + "/"):
        return http_error(error)
    return error


@api.errorhandler(Exception)
def server_error(error):
    db.session.rollback()
    current_app.logger.exception("Unhandled API error")
    return problem(500, "Something went wrong.")


def service_json(service):
    return {"id": service.id, "name": service.name, "active": service.active}


def ticket_json(ticket):
    position, in_line = queue_position(ticket.id)
    return {
        "id": ticket.id,
        "person": ticket.user.name,
        "status": ticket.status,
        "service_id": ticket.service_id,
        "service": ticket.service.name,
        "position": position,
        "in_line": in_line,
        "created_at": ticket.created_at.isoformat(),
        "called_at": ticket.called_at.isoformat() if ticket.called_at else None,
        "served_at": ticket.served_at.isoformat() if ticket.served_at else None,
        "no_show_at": ticket.no_show_at.isoformat() if ticket.no_show_at else None,
        "left_at": ticket.left_at.isoformat() if ticket.left_at else None,
    }


def integer_arg(name, default=None, minimum=0, maximum=9223372036854775807):
    value = request.args.get(name, default)
    if value is None:
        return None
    try:
        value = int(value)
    except ValueError:
        raise BadRequest(f"'{name}' must be an integer.") from None
    if not minimum <= value <= maximum:
        raise BadRequest(f"'{name}' must be between {minimum} and {maximum}.")
    return value


def paged(statement, serializer):
    limit = integer_arg("limit", default=20, minimum=1, maximum=100)
    offset = integer_arg("offset", default=0)
    total = db.session.scalar(
        db.select(func.count()).select_from(statement.order_by(None).subquery())
    )
    items = db.session.scalars(statement.limit(limit).offset(offset)).all()
    return {
        "items": [serializer(item) for item in items],
        "total": total,
        "limit": limit,
        "offset": offset,
    }


@api.get("/services")
def list_services():
    active = request.args.get("active", "true")
    if active not in {"true", "false", "all"}:
        raise BadRequest("'active' must be true, false, or all.")
    statement = db.select(Service)
    if active != "all":
        statement = statement.filter_by(active=active == "true")
    return paged(statement.order_by(Service.name, Service.id), service_json)


@api.get("/tickets")
def list_tickets():
    status = request.args.get("status", "waiting")
    if status not in STATUSES:
        raise BadRequest(f"Unknown status '{status}'.")
    statement = db.select(Ticket).filter_by(status=status)
    service_id = integer_arg("service_id", minimum=1, maximum=2147483647)
    if service_id is not None:
        statement = statement.filter_by(service_id=service_id)
    return paged(statement.order_by(Ticket.created_at, Ticket.id), ticket_json)


@api.get("/tickets/<int:ticket_id>")
def get_ticket(ticket_id):
    if ticket_id > 9223372036854775807:
        raise NotFound()
    return ticket_json(db.get_or_404(Ticket, ticket_id))
