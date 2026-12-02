"""LaundryQ REST API endpoints and shared JSON errors."""

import re

from flask import Blueprint, current_app, request, url_for
from sqlalchemy import func, or_
from sqlalchemy.exc import IntegrityError
from werkzeug.exceptions import BadRequest, HTTPException, NotFound

from models import Service, Ticket, User, db
from queries import call_next, change_ticket_status, queue_position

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


def resident_json(resident):
    return {"id": resident.id, "name": resident.name,
            "mobile_number": resident.mobile_number}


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
    return ticket_json(resource(Ticket, ticket_id))


def resource(model, resource_id):
    maximum = 9223372036854775807 if model is Ticket else 2147483647
    if resource_id > maximum:
        raise NotFound()
    return db.get_or_404(model, resource_id)


def json_object():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise BadRequest("Body must be a JSON object.")
    return data


def field_errors(data, allowed, partial=False):
    errors = {key: "Unknown field." for key in data.keys() - allowed}
    if partial and not data.keys() & allowed:
        errors["body"] = "Provide at least one supported field."
    return errors


def validate_resident(data, partial=False):
    errors = field_errors(data, {"name", "mobile_number"}, partial)
    if not partial or "name" in data:
        name = data.get("name")
        if (not isinstance(name, str) or not name.strip()
                or len(name.strip()) > 120 or "\x00" in name):
            errors["name"] = "Required, up to 120 characters, without null characters."
    if not partial or "mobile_number" in data:
        mobile = data.get("mobile_number")
        if not isinstance(mobile, str) or not re.fullmatch(r"09[0-9]{9}", mobile.strip()):
            errors["mobile_number"] = "Enter 11 digits starting with 09."
    return errors


def validate_ticket(data):
    errors = validate_resident({key: data[key] for key in ("name", "mobile_number") if key in data})
    errors.update(field_errors(data, {"name", "mobile_number", "service_id"}))
    service_id = data.get("service_id")
    if type(service_id) is not int or not 1 <= service_id <= 2147483647:
        errors["service_id"] = "Required positive integer."
    else:
        service = db.session.get(Service, service_id)
        if service is None or not service.active:
            errors["service_id"] = "No such active service."
    return errors


def validate_service(data, partial=False):
    errors = field_errors(data, {"name", "active"}, partial)
    if not partial or "name" in data:
        name = data.get("name")
        if (not isinstance(name, str) or not name.strip()
                or len(name.strip()) > 80 or "\x00" in name):
            errors["name"] = "Required, up to 80 characters, without null characters."
    if "active" in data and not isinstance(data["active"], bool):
        errors["active"] = "Must be a boolean."
    return errors


def commit_or_conflict(title):
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return problem(409, title)
    return None


@api.post("/tickets")
def create_ticket():
    data = json_object()
    errors = validate_ticket(data)
    if errors:
        return problem(422, "Invalid ticket.", errors)
    mobile = data["mobile_number"].strip()
    resident = db.session.scalar(db.select(User).filter_by(mobile_number=mobile))
    if resident is not None and resident.role != "resident":
        return problem(422, "Invalid ticket.", {"mobile_number": "Use a resident's mobile number."})
    if resident is None:
        resident = User(name=data["name"].strip(), mobile_number=mobile)
    ticket = Ticket(user=resident, service_id=data["service_id"])
    db.session.add(ticket)
    conflict = commit_or_conflict("Queue data changed. Please try again.")
    if conflict:
        return conflict
    return ticket_json(ticket), 201, {"Location": url_for("api.get_ticket", ticket_id=ticket.id)}


@api.patch("/tickets/<int:ticket_id>")
def update_ticket(ticket_id):
    resource(Ticket, ticket_id)
    data = json_object()
    errors = field_errors(data, {"status"})
    new_status = data.get("status")
    if not isinstance(new_status, str) or new_status not in STATUSES:
        errors["status"] = f"Required, one of {sorted(STATUSES)}."
    if errors:
        return problem(422, "Invalid change.", errors)
    try:
        ticket = change_ticket_status(ticket_id, new_status)
    except ValueError as error:
        db.session.rollback()
        return problem(409, str(error))
    if ticket is None:
        raise NotFound()
    return ticket_json(ticket)


@api.delete("/tickets/<int:ticket_id>")
def delete_ticket(ticket_id):
    db.session.delete(resource(Ticket, ticket_id))
    db.session.commit()
    return "", 204


@api.post("/services/<int:service_id>/call-next")
def api_call_next(service_id):
    resource(Service, service_id)
    ticket = call_next(service_id)
    if ticket is None:
        return problem(409, "No one is waiting for this service.")
    return ticket_json(ticket)


@api.get("/services/<int:service_id>")
def get_service(service_id):
    return service_json(resource(Service, service_id))


@api.post("/services")
def create_service():
    data = json_object()
    errors = validate_service(data)
    if errors:
        return problem(422, "Invalid service.", errors)
    service = Service(name=data["name"].strip(), active=data.get("active", True))
    db.session.add(service)
    conflict = commit_or_conflict("A service with that name already exists.")
    if conflict:
        return conflict
    return service_json(service), 201, {"Location": url_for("api.get_service", service_id=service.id)}


@api.patch("/services/<int:service_id>")
def update_service(service_id):
    service = resource(Service, service_id)
    data = json_object()
    errors = validate_service(data, partial=True)
    if errors:
        return problem(422, "Invalid service.", errors)
    if "name" in data:
        service.name = data["name"].strip()
    if "active" in data:
        service.active = data["active"]
    conflict = commit_or_conflict("A service with that name already exists.")
    if conflict:
        return conflict
    return service_json(service)


@api.get("/residents")
def list_residents():
    statement = db.select(User).filter_by(role="resident")
    query = request.args.get("q")
    if query is not None:
        query = query.strip()
        if not query or len(query) > 120 or "\x00" in query:
            raise BadRequest("'q' must contain 1 to 120 characters, without null characters.")
        statement = statement.where(or_(
            User.name.icontains(query, autoescape=True),
            User.mobile_number.contains(query, autoescape=True),
        ))
    return paged(statement.order_by(User.name, User.id), resident_json)


@api.patch("/residents/<int:resident_id>")
def update_resident(resident_id):
    resident = resource(User, resident_id)
    if resident.role != "resident":
        raise NotFound()
    data = json_object()
    errors = validate_resident(data, partial=True)
    if errors:
        return problem(422, "Invalid resident.", errors)
    if "name" in data:
        resident.name = data["name"].strip()
    if "mobile_number" in data:
        resident.mobile_number = data["mobile_number"].strip()
    conflict = commit_or_conflict("That mobile number is already in use.")
    if conflict:
        return conflict
    return resident_json(resident)
