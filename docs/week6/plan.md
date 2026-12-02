# LaundryQ Week 6 query and API plan

Requirement IDs refer to [LaundryQ requirements](../requirements.md).

## 1a. Questions the app asks

| Question | Who asks | Requirement | Kind of query |
| --- | --- | --- | --- |
| Who is waiting or called, with their name and laundry service? | Mang Ernie | FR-05 | JOIN of tickets, users, and services |
| What number am I, out of how many waiting for my service? | Mika | FR-02 | ROW_NUMBER and COUNT window functions per service |
| How many joined, were served, were no-shows, or left each day? | Mang Ernie | FR-09 | Aggregate with FILTER in a CTE |
| How many tickets did each service receive today, including services with none, and what was the average wait? | Mang Ernie | FR-08, FR-09 | LEFT JOIN, GROUP BY, and AVG |
| Who has waited longer than the average time until called? | Mang Ernie | FR-05 | Scalar subquery |
| How many residents left before being served, per service and per day? | Mang Ernie; report requested in Week 4 | FR-09 | GROUP BY service and departure date |
| Who is next for the selected service when two staff call at once? | Mang Ernie | FR-06 | Transaction with FOR UPDATE SKIP LOCKED |
| Which resident records need a name or mobile-number correction? | Mang Ernie | FR-13 | Filtered SELECT from users |

## 1b. API endpoints

| Method and path | Purpose | Success | Errors | Requirement |
| --- | --- | --- | --- | --- |
| `GET /api/v1/services` | List active laundry services | 200 | 400 | FR-01, FR-08 |
| `POST /api/v1/services` | Add a laundry service | 201 | 400, 409, 422 | FR-08 |
| `GET /api/v1/services/{id}` | Read one laundry service | 200 | 404 | FR-08 |
| `PATCH /api/v1/services/{id}` | Rename, deactivate, or reactivate a service | 200 | 400, 404, 409, 422 | FR-08 |
| `GET /api/v1/tickets?status=waiting` | List tickets, filtered and paged | 200 | 400 | FR-05 |
| `POST /api/v1/tickets` | Join the queue and receive a ticket number | 201 | 400, 409, 422 | FR-01, FR-12, NFR-02 |
| `GET /api/v1/tickets/{id}` | Read a ticket with its queue position | 200 | 404 | FR-02 |
| `PATCH /api/v1/tickets/{id}` | Change ticket status | 200 | 400, 404, 409, 422 | FR-04, FR-06, FR-07 |
| `DELETE /api/v1/tickets/{id}` | Remove a mistaken ticket | 204 | 404 | FR-14 |
| `POST /api/v1/services/{id}/call-next` | Call the oldest waiting ticket for a service | 200 | 404, 409 | FR-06 |
| `GET /api/v1/residents` | List resident records from users, filtered and paged | 200 | 400 | FR-13 |
| `PATCH /api/v1/residents/{id}` | Correct a resident's name or mobile number | 200 | 400, 404, 409, 422 | FR-13 |
