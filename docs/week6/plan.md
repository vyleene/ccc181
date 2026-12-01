# LaundryQ Week 6 query and API plan

This plan extends the dormitory laundry queue for Mika Santos (resident) and
Mang Ernie Dela Cruz (staff). It covers [issue #5](https://github.com/vyleene/ccc181/issues/5).
Requirement IDs below refer to [LaundryQ requirements](../requirements.md).
The existing [personas](../week3/personas.md), [schema](../week4/schema.md), and
[Week 4 reflection](../week4/report.md#reflection) guide the scope.

## 1a. Questions the app asks

| Question | Who asks | Requirement | Kind of query |
| --- | --- | --- | --- |
| Who is waiting or called, with each resident's name, laundry service, status, and arrival time? | Mang Ernie | FR-05 | JOIN of `tickets`, `users`, and `services`; optional service filter; order by `created_at, id` |
| What number am I, out of how many waiting for my laundry service? | Mika | FR-02 | CTE with `ROW_NUMBER()` and `COUNT(*) OVER`, partitioned by `service_id`, ordered by `created_at, id`; select the requested ticket after numbering |
| How many tickets joined, were served, were no-shows, or left on each recent day, and what percentage were served? | Mang Ernie | FR-09 (reporting context) | Aggregate with `GROUP BY` and `COUNT(*) FILTER` in a CTE; percentage in the outer query |
| How many tickets did each laundry service receive today, including services with none, and what was the average time until called? | Mang Ernie | FR-08, FR-09 (reporting context) | LEFT JOIN from `services` to `tickets`, with the date restriction in `ON`, `COUNT(t.id)`, `GROUP BY`, and `AVG(called_at - created_at)` |
| Which active tickets have waited longer than the historical average time until called? | Mang Ernie | FR-05 | Scalar subquery for the average wait, compared with each waiting ticket's age; show a Waiting long badge |
| How many residents left before being served, per laundry service and per day? | Mang Ernie; report requested in the Week 4 reflection | FR-09 | JOIN `tickets` to `services`; filter `status = 'left'` and non-null `left_at`; GROUP BY service ID, service name, and local date of `left_at` |
| Who is the next waiting resident for the selected laundry service, even when two staff call at once? | Mang Ernie | FR-06 | Transaction selecting the oldest waiting ticket by `created_at, id` with `FOR UPDATE SKIP LOCKED`, then updating status and `called_at` |
| Which resident records match a name or mobile number so a staff member can correct a queue-entry mistake? | Mang Ernie | FR-13 | Limited SELECT from `users` with `role = 'resident'`, optional bound search parameter, and stable ordering by `name, id` |

### Query decisions and checks

- Use named bound parameters for all SQL inputs. Count dashboard SELECTs
  before and after the join and check its row count against waiting/called
  tickets in the database.
- Queue positions include only `waiting` tickets in the same service.
  Called, served, no-show, and left tickets have null position and total.
  Test equal arrival times to confirm that the ticket ID breaks ties.
- Store timestamps with time zones and group reports using `Asia/Manila` dates.
  The daily summary groups by the date the ticket **joined**, so its outcome
  counts describe tickets created that day. The persona's abandonment report
  groups by the date the resident **left**, using `left_at`. A ticket created
  yesterday and left today belongs to different days in these two reports.
- Show the seven most recent calendar days in the daily summary, with friendly
  empty states. Include inactive services in historical reports. A service with
  no tickets today must still appear in the service report with count zero and
  no average wait. Until there are called tickets, no row gets a Waiting long
  badge. Only waiting rows receive that badge.
- Verify reports using five tickets created today: two served, one left, and
  two waiting. Expected summary: joined 5, served 2, left 1, served 40.0%.
  Distribute four tickets to Wash and dry and one to Wash only; Dry only must
  show zero. Also check a ticket created on a previous day and left today.
- Keep status and event timestamps consistent in both web and API mutations:
  set `called_at`, `served_at`, `no_show_at`, or `left_at` as appropriate.
- Document locking behavior with two database sessions. Measure realistic
  queue queries before and after migration-managed indexes with
  `EXPLAIN ANALYZE`; record actual results in later parts.

## 1b. API endpoints

All paths start with `/api/v1`. The additional resource is **residents**, a
resident-only view of the existing `users` table, rather than a new table or
account system. It gives staff a way to find and correct the name or mobile
number entered for a resident. FR-13 makes that scope explicit. FR-14 records
the existing mistaken-ticket deletion workflow required by the assignment.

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

### API contract decisions

- Lists return `{items, total, limit, offset}`. Default `limit` is 20, maximum
  100; `offset` starts at zero. Invalid integers, limits outside 1–100, and
  negative offsets return 400. Tickets sort by `created_at, id`; services and
  residents sort by `name, id`.
- Ticket status defaults to `waiting`; accept `waiting`, `called`, `served`,
  `no-show`, or `left`. An optional `service_id` must be a positive integer;
  a valid ID with no matches returns an empty list. The services `active`
  filter accepts `true` (default), `false`, or `all`. Resident search `q`, if
  supplied, must be a nonblank string of at most 120 characters.
- Create tickets with a trimmed nonblank name up to 120 characters, an
  11-digit ASCII mobile number matching `09[0-9]{9}`, and a positive integer
  service ID for an active service. Reject booleans as integer IDs. Reuse an
  existing resident by mobile number; correct their stored details through
  the resident endpoint. Handle simultaneous attempts to create the same
  mobile number without returning a database error to the client.
- Service names must be trimmed, nonblank, and at most 80 characters; `active`
  must be a JSON boolean. Reject a duplicate service name with 409. Switching
  a service off prevents new joins but preserves tickets and reports; staff
  can finish the existing queue, including calling the next waiting ticket.
- Resident endpoints only operate on `role = 'resident'`; a staff user ID
  returns 404. A patch needs at least one supported field and cannot change
  `id` or `role`. Correcting a resident affects the shared resident record
  referenced by their tickets. Reject duplicate mobile numbers with 409.
- Require JSON objects for create/patch requests: unreadable JSON or a
  non-object body returns 400. Invalid field values, unknown fields, and an
  empty patch return 422 with messages keyed by field name.
- Allowed ticket transitions: `waiting -> called/left` and
  `called -> served/no-show/waiting`. Terminal tickets cannot transition.
  Valid but disallowed changes return 409. Returning to waiting clears
  `called_at`; the original arrival time remains the ordering key.
- Use one serializer per resource. Tickets expose the ticket ID, resident
  display name, service ID/name, status, position, total waiting, and event
  timestamps. Services expose `id`, `name`, and `active`; they have no
  `avg_minutes` column. Resident records expose `id`, `name`, and
  `mobile_number` for staff correction. Do not include mobile numbers in
  general ticket or queue responses. Serialize dates as ISO 8601 with a zone.
- Errors use `{title, status}` and optional field-level `errors`, including
  routing errors 404/405 and unexpected server errors 500. The table lists
  endpoint-specific failures; all API routes share this error handling.
  Keep the web pages' HTML error behavior.
- Both web and API flows must reuse the queue order, transition rules, and
  call-next transaction. Ticket creation returns a Location pointing to its
  read endpoint; service creation points to its service read endpoint.
- Document and test every endpoint with success and failure cases in Part 9.
  Use invalid query parameters to test failure paths on list endpoints.

## Requirements and workflow

Functional requirements selected for Week 6: **FR-01, FR-02, FR-04, FR-05,
FR-06, FR-07, FR-08, FR-09, FR-12, FR-13, and FR-14**. NFR-01 through NFR-05
remain constraints on the changes: persistence and unique IDs, measured
performance, accessible new screens, and keeping secrets out of the repository.

FR-03's existing notification behavior must continue to work when My place
switches from `ahead` to `position` and `in_line`; notification work is not a
new feature in this plan. Priority lanes, larger-text switching, payments,
machine monitoring, and account registration remain outside this scope.

This document is a plan, not implementation or test evidence. Work is on
`feature/week6-api`. Per the user's instruction, **do not create commits in
this or any later part**; leave changes available for review.
