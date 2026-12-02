# LaundryQ API

Base URL: `http://127.0.0.1:5000`. Send JSON for POST/PATCH requests.

Lists return `{items, total, limit, offset}`. Default limit: 20; maximum: 100.
Offset defaults to 0. Invalid paging returns 400. Dates are ISO 8601 with a
time zone. Ticket responses omit mobile numbers.

Errors use `{title, status}` plus field-level `errors` for invalid values:
400 for an unreadable/non-object body or invalid query; 422 for invalid
fields; 404 for missing resources; 409 for conflicts; 405 for wrong methods;
500 for unexpected failures. Unknown fields and empty patches return 422.

| Method and path | Purpose | Success | Errors | Requirement |
| --- | --- | --- | --- | --- |
| `GET /api/v1/services` | List active laundry services by default; `active=all` includes inactive services for staff | 200 | 400 for invalid filters or paging | FR-01, FR-08 |
| `POST /api/v1/services` | Add a laundry service with `name` and optional `active` | 201 + Location | 400, 409 for a duplicate name, 422 | FR-08 |
| `GET /api/v1/services/{id}` | Read one laundry service, including its active state | 200 | 404 | FR-08 |
| `PATCH /api/v1/services/{id}` | Rename a service, switch it off, or reactivate it using `name` and/or `active` | 200 | 400, 404, 409 for a duplicate name, 422 | FR-08 |
| `GET /api/v1/tickets?status=waiting` | List tickets filtered by status and optional `service_id`, with paging | 200 | 400 for invalid filters or paging | FR-05 |
| `POST /api/v1/tickets` | Join a service queue using `name`, `mobile_number`, and `service_id`; return the ticket number | 201 + Location | 400, 409 for a concurrent data conflict, 422 | FR-01, FR-12, NFR-02 |
| `GET /api/v1/tickets/{id}` | Read one ticket, including its current position and total waiting | 200 | 404 | FR-02 |
| `PATCH /api/v1/tickets/{id}` | Change `status` to call, serve, mark no-show, leave, or return a called ticket to waiting | 200 | 400, 404, 409 for a disallowed transition, 422 | FR-04, FR-06, FR-07 |
| `DELETE /api/v1/tickets/{id}` | Permanently remove a mistaken ticket; leaving normally changes status instead | 204, empty body | 404 | FR-14 |
| `POST /api/v1/services/{id}/call-next` | Call the oldest waiting resident for one service using the shared locking query | 200 | 404 for a missing service, 409 when nobody is waiting | FR-06 |
| `GET /api/v1/residents` | List resident records, optionally searched with `q`, with paging | 200 | 400 for invalid search or paging | FR-13 |
| `PATCH /api/v1/residents/{id}` | Correct `name` and/or `mobile_number` on an existing resident record | 200 | 400, 404, 409 for a duplicate mobile number, 422 | FR-13 |

## GET /api/v1/services

List active services by default. Query: `active=true|false|all`, `limit`, `offset`.

```http
GET /api/v1/services
```

**200**

```json
{
  "items": [
    {"active":true,"id":3,"name":"Dry only"},
    {"active":true,"id":8,"name":"Postman LaundryQ 1796179302685-868057"},
    {"active":true,"id":1,"name":"Wash and dry"},
    {"active":true,"id":2,"name":"Wash only"}
  ],
  "limit": 20,
  "offset": 0,
  "total": 4
}
```

Error example:

```http
GET /api/v1/services?active=invalid
```

**400**

```json
{"status":400,"title":"'active' must be true, false, or all."}
```

## POST /api/v1/services

Add a service. Body: required nonblank `name` (max 80 characters), optional boolean `active` (default true). Duplicate names return 409.

```http
POST /api/v1/services
Content-Type: application/json

{
  "name": "Postman LaundryQ 1796179302685-868057"
}
```

**201** - `Location: /api/v1/services/8`

```json
{"active":true,"id":8,"name":"Postman LaundryQ 1796179302685-868057"}
```

Error example:

```http
POST /api/v1/services
Content-Type: application/json

{
  "name": "",
  "active": "yes"
}
```

**422**

```json
{
  "errors": {"active":"Must be a boolean.","name":"Required, up to 80 characters, without null characters."},
  "status": 422,
  "title": "Invalid service."
}
```

## GET /api/v1/services/{id}

Read a service, including inactive services. Path: integer service `id`.

```http
GET /api/v1/services/8
```

**200**

```json
{"active":true,"id":8,"name":"Postman LaundryQ 1796179302685-868057"}
```

Error example:

```http
GET /api/v1/services/0
```

**404**

```json
{"status":404,"title":"Not Found"}
```

## PATCH /api/v1/services/{id}

Change a service. Path: service `id`. Body: `name` and/or boolean `active`; at least one is required. Deactivation blocks new joins and preserves existing tickets.

```http
PATCH /api/v1/services/8
Content-Type: application/json

{
  "name": "Postman LaundryQ 1796179302685-868057 updated"
}
```

**200**

```json
{"active":true,"id":8,"name":"Postman LaundryQ 1796179302685-868057 updated"}
```

Error example:

```http
PATCH /api/v1/services/8
Content-Type: application/json

{
  "active": "yes"
}
```

**422**

```json
{"errors":{"active":"Must be a boolean."},"status":422,"title":"Invalid service."}
```

## GET /api/v1/tickets

List tickets. Query: `status` (default waiting), optional positive integer `service_id`, `limit`, `offset`. Statuses: waiting, called, served, no-show, left. Order: `created_at, id`.

```http
GET /api/v1/tickets?status=waiting&service_id=8&limit=2&offset=0
```

**200**

```json
{
  "items": [
    {
      "called_at": null,
      "created_at": "2026-12-02T02:41:42.758053+00:00",
      "id": 120,
      "in_line": 1,
      "left_at": null,
      "no_show_at": null,
      "person": "Postman Resident 1796179302685-868057",
      "position": 1,
      "served_at": null,
      "service": "Postman LaundryQ 1796179302685-868057 updated",
      "service_id": 8,
      "status": "waiting"
    }
  ],
  "limit": 2,
  "offset": 0,
  "total": 1
}
```

Error example:

```http
GET /api/v1/tickets?status=nope
```

**400**

```json
{"status":400,"title":"Unknown status 'nope'."}
```

## POST /api/v1/tickets

Join a queue. Body: nonblank `name` (max 120 characters), `mobile_number` (11 ASCII digits starting with 09), integer `service_id` for an active service. Existing residents are reused by mobile number.

```http
POST /api/v1/tickets
Content-Type: application/json

{
  "name": "Postman Resident 1796179302685-868057",
  "mobile_number": "09464718433",
  "service_id": 8
}
```

**201** - `Location: /api/v1/tickets/120`

```json
{
  "called_at": null,
  "created_at": "2026-12-02T02:41:42.758053+00:00",
  "id": 120,
  "in_line": 1,
  "left_at": null,
  "no_show_at": null,
  "person": "Postman Resident 1796179302685-868057",
  "position": 1,
  "served_at": null,
  "service": "Postman LaundryQ 1796179302685-868057 updated",
  "service_id": 8,
  "status": "waiting"
}
```

Error example:

```http
POST /api/v1/tickets
Content-Type: application/json

{
  "name": "",
  "mobile_number": "bad",
  "service_id": true
}
```

**422**

```json
{
  "errors": {
    "mobile_number": "Enter 11 digits starting with 09.",
    "name": "Required, up to 120 characters, without null characters.",
    "service_id": "Required positive integer."
  },
  "status": 422,
  "title": "Invalid ticket."
}
```

## GET /api/v1/tickets/{id}

Read a ticket. Path: integer ticket `id`. Position and total count only waiting tickets in the same service; both are null for other statuses.

```http
GET /api/v1/tickets/120
```

**200**

```json
{
  "called_at": null,
  "created_at": "2026-12-02T02:41:42.758053+00:00",
  "id": 120,
  "in_line": 1,
  "left_at": null,
  "no_show_at": null,
  "person": "Postman Resident 1796179302685-868057",
  "position": 1,
  "served_at": null,
  "service": "Postman LaundryQ 1796179302685-868057 updated",
  "service_id": 8,
  "status": "waiting"
}
```

Error example:

```http
GET /api/v1/tickets/0
```

**404**

```json
{"status":404,"title":"Not Found"}
```

## PATCH /api/v1/tickets/{id}

Change status. Path: ticket `id`. Body: `status`. Allowed: waiting -> called/left; called -> served/no-show/waiting. Terminal states cannot change. Returning to waiting clears `called_at` and retains arrival order.

```http
PATCH /api/v1/tickets/120
Content-Type: application/json

{
  "status": "served"
}
```

**200**

```json
{
  "called_at": "2026-12-02T02:41:42.758053+00:00",
  "created_at": "2026-12-02T02:41:42.758053+00:00",
  "id": 120,
  "in_line": null,
  "left_at": null,
  "no_show_at": null,
  "person": "Postman Resident 1796179302685-868057",
  "position": null,
  "served_at": "2026-12-02T02:41:42.758053+00:00",
  "service": "Postman LaundryQ 1796179302685-868057 updated",
  "service_id": 8,
  "status": "served"
}
```

Error example:

```http
PATCH /api/v1/tickets/120
Content-Type: application/json

{
  "status": "served"
}
```

**409**

```json
{"status":409,"title":"Cannot go from waiting to served."}
```

## DELETE /api/v1/tickets/{id}

Permanently delete a mistaken ticket. Path: ticket `id`. Ordinary departures use PATCH with status left so reports retain history.

```http
DELETE /api/v1/tickets/120
```

**204** (empty body).

Error example:

```http
DELETE /api/v1/tickets/120
```

**404**

```json
{"status":404,"title":"Not Found"}
```

## POST /api/v1/services/{id}/call-next

Call the oldest waiting ticket using the shared locking transaction. Path: service `id`. No body. An empty queue returns 409; inactive services can finish their existing queues.

```http
POST /api/v1/services/8/call-next
```

**200**

```json
{
  "called_at": "2026-12-02T02:41:42.758053+00:00",
  "created_at": "2026-12-02T02:41:42.758053+00:00",
  "id": 120,
  "in_line": null,
  "left_at": null,
  "no_show_at": null,
  "person": "Postman Resident 1796179302685-868057",
  "position": null,
  "served_at": null,
  "service": "Postman LaundryQ 1796179302685-868057 updated",
  "service_id": 8,
  "status": "called"
}
```

Error example:

```http
POST /api/v1/services/8/call-next
```

**409**

```json
{"status":409,"title":"No one is waiting for this service."}
```

## GET /api/v1/residents

List resident records. Query: optional nonblank `q` (max 120 characters) searches names or mobile numbers; `limit`, `offset`. Order: `name, id`. Staff records are excluded.

```http
GET /api/v1/residents?q=09464718433
```

**200**

```json
{
  "items": [{"id":9,"mobile_number":"09464718433","name":"Postman Resident 1796179302685-868057"}],
  "limit": 20,
  "offset": 0,
  "total": 1
}
```

Error example:

```http
GET /api/v1/residents?limit=0
```

**400**

```json
{"status":400,"title":"'limit' must be between 1 and 100."}
```

## PATCH /api/v1/residents/{id}

Correct a resident. Path: resident `id`. Body: `name` and/or `mobile_number`, using the ticket field rules; at least one is required. IDs and roles cannot change. Duplicate mobile numbers return 409; staff IDs return 404.

```http
PATCH /api/v1/residents/9
Content-Type: application/json

{
  "name": "Postman Resident 1796179302685-868057 corrected"
}
```

**200**

```json
{"id":9,"mobile_number":"09464718433","name":"Postman Resident 1796179302685-868057 corrected"}
```

Error example:

```http
PATCH /api/v1/residents/9
Content-Type: application/json

{
  "mobile_number": "bad"
}
```

**422**

```json
{"errors":{"mobile_number":"Enter 11 digits starting with 09."},"status":422,"title":"Invalid resident."}
```

## Run the tests

Start Flask, then run the [collection](week6/laundryq.postman_collection.json)
from top to bottom in Postman or use:

```text
postman collection run docs/week6/laundryq.postman_collection.json --no-report-events
```

The collection sets unique test names/mobile numbers, saves resource IDs,
deletes its ticket, and disables its test service. Normal runs retain that
resident and inactive service. This verification used a temporary database
transaction and rolled back all test records.

Recorded Postman CLI run: **28 requests, 58 assertions, 0 failures**. The
examples above are the actual responses from that run with synthetic data.
See the [console output](week6/test-output.txt).

![Postman test results](week6/screenshots/postman.png)
