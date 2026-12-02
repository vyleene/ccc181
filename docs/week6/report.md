# LaundryQ Week 6 report

## Title details

- **App and setting:** LaundryQ, university dormitory laundry room.
- **Full name:** Luke Ryan C. Ruaya
- **Student ID / section:** 2024-1557 / CS3A
- **Date:** 2 December 2026
- **Pull request:** [#6](https://github.com/vyleene/ccc181/pull/6)

## Plan

The [plan](plan.md) adds efficient queue queries, staff reports, safe call-next,
indexes, and a JSON API for the future Flutter client. It supports joining and
checking the queue, staff actions, service management, resident corrections,
and departures reporting (FR-01, FR-02, FR-04 through FR-09, FR-12 through FR-14).
See the [API reference](../api.md) and [seven-minute demo plan](demo-plan.md).

## Queries

All SQL below is implemented in [queries.py](../../queries.py). Screenshots
use synthetic demo records, rolled back after capture.

### Dashboard join and long-wait subquery (FR-05)

The join gets resident and service details in one queue SELECT. The scalar
subquery flags waiting tickets older than the historical average time until
called. A full dashboard render fell from six SELECTs to two, including the
service filter query; the four-ticket row counts matched.

```sql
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
ORDER BY t.created_at, t.id;
```


![Dashboard: joined details and Waiting long badge](screenshots/dashboard.png)

### Position in line (FR-02)

The CTE numbers all waiting tickets within each service before selecting one.
Arrival time and ID break ties; nonwaiting tickets have null positions.

```sql
WITH line AS (
    SELECT id,
           ROW_NUMBER() OVER (
               PARTITION BY service_id ORDER BY created_at, id
           ) AS position,
           COUNT(*) OVER (PARTITION BY service_id) AS in_line
    FROM tickets
    WHERE status = 'waiting'
)
SELECT position, in_line FROM line WHERE id = :ticket_id;
```


![My place: second of two waiting residents](screenshots/position.png)

### Reports (FR-09; service context for FR-08)

**Daily summary:** counts outcomes by the Philippine date a ticket joined,
using FILTER and a CTE. The outer query computes the served percentage.

```sql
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
ORDER BY day DESC;
```


**Today by service:** the LEFT JOIN keeps zero-ticket services. The date
condition stays in ON; COUNT(t.id) excludes unmatched rows.

```sql
SELECT s.name,
       COUNT(t.id) AS tickets,
       AVG(t.called_at - t.created_at) AS avg_wait
FROM services s
LEFT JOIN tickets t
       ON t.service_id = s.id
      AND (t.created_at AT TIME ZONE 'Asia/Manila')::date
          = (now() AT TIME ZONE 'Asia/Manila')::date
GROUP BY s.id, s.name
ORDER BY tickets DESC, s.name, s.id;
```


**Mang Ernie's report:** residents who left before being served, grouped by
service and the Philippine date of departure. A ticket joined yesterday and
left today belongs to today's departures.

```sql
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
ORDER BY day DESC, s.name, s.id;
```


![Reports: daily summary, all services, and departures](screenshots/reports.png)

## Correctness

The [Part 4 checks](queries.md#correctness) created five tickets through the
app, called and served two, and let one leave:

| Query | Expected | Actual | Match? |
| --- | --- | --- | --- |
| Daily summary, today | Joined 5, served 2, no-show 0, left 1, served 40.0% | 5, 2, 0, 1, 40.0% | Yes |
| Today by service | Wash and dry 4, Wash only 1, Dry only 0 | 4, 1, 0 | Yes |
| Departures, today | Wash and dry 1 | Wash and dry 1 | Yes |

## Concurrency

Two independent psql sessions selected the oldest waiting ticket. Plain
FOR UPDATE blocked the second session; SKIP LOCKED selected a different one:

```text
FOR UPDATE: session A -> 73; session B waits (pg_stat_activity: Lock).
After A COMMIT: session B -> 73.
SKIP LOCKED: session A -> 73; session B -> 74, without waiting.
Concurrent call_next helpers -> [73, 74]; both called with timestamps; other service unchanged.
```

The shared call-next helper commits the status and called time while holding
a row lock. Another LaundryQ race is simultaneous resident creation with the
same mobile number: the UNIQUE constraint prevents duplicates and the losing
request returns 409. See the [test procedure](concurrency.md).

## Performance

Tested 200,000 tickets across 50 residents, three services, and 90 days.
The [index migration](../../migrations/versions/2ddf7963ad07_add_ticket_indexes.py)
adds user, creation-time, and partial waiting indexes. The measured query was:

```sql
EXPLAIN ANALYZE
SELECT id FROM tickets
WHERE service_id = 2 AND status = 'waiting'
ORDER BY created_at, id;
```

**Before:**

```text
QUERY PLAN
------------------------------------------------------------------------------------------------------------------
 Sort  (cost=5079.78..5096.07 rows=6516 width=16) (actual time=21.510..21.801 rows=6663 loops=1)
   Sort Key: created_at, id
   Sort Method: quicksort  Memory: 401kB
   ->  Seq Scan on tickets  (cost=0.00..4667.00 rows=6516 width=16) (actual time=0.021..19.702 rows=6663 loops=1)
         Filter: ((service_id = 2) AND ((status)::text = 'waiting'::text))
         Rows Removed by Filter: 193337
 Planning Time: 0.234 ms
 Execution Time: 22.117 ms
(8 rows)
```

**After:**

```text
QUERY PLAN
-----------------------------------------------------------------------------------------------------------------------------------------
 Sort  (cost=2332.31..2348.60 rows=6516 width=16) (actual time=3.684..3.929 rows=6663 loops=1)
   Sort Key: created_at, id
   Sort Method: quicksort  Memory: 401kB
   ->  Bitmap Heap Scan on tickets  (cost=154.79..1919.53 rows=6516 width=16) (actual time=0.623..2.630 rows=6663 loops=1)
         Recheck Cond: ((service_id = 2) AND ((status)::text = 'waiting'::text))
         Heap Blocks: exact=1643
         ->  Bitmap Index Scan on ix_tickets_waiting  (cost=0.00..153.16 rows=6516 width=0) (actual time=0.476..0.477 rows=6663 loops=1)
               Index Cond: (service_id = 2)
 Planning Time: 0.371 ms
 Execution Time: 4.248 ms
(10 rows)
```

Execution fell from **22.117 ms to 4.248 ms** in this run. The plan uses
`ix_tickets_waiting` instead of scanning all tickets; both plans return 6,663
rows. The database was rebuilt and seeded successfully from the migrations.
See [performance evidence](performance.md).

## API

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

Serializers select explicit fields and format zoned timestamps. Validation
uses one JSON error shape; web and API mutations share status-transition
rules and the call-next lock. Full examples are in [the API reference](../api.md).

**Success:** `GET /api/v1/tickets/125` returned 200 with the waiting position.

![API success response, formatted for readability](screenshots/api-success.png)

**Error:** `GET /api/v1/tickets?status=nope` returned 400.

![API error response, formatted for readability](screenshots/api-error.png)

## Tests

The [Postman collection](laundryq.postman_collection.json) tests a success and failure for all 12 endpoints, with additional malformed-body and routing
checks. Postman CLI recorded **28 requests, 58 assertions, zero failures**.
See the [actual console output](test-output.txt).

![Postman CLI collection results](screenshots/postman.png)

## Reflection

The hardest part this week was making Call next safe when two staff members use it at the same time. Reading the oldest ticket and then updating it can
let both requests select the same resident. I used `FOR UPDATE SKIP LOCKED` to lock the selected ticket until the transaction commits, and checked the
behavior with two psql sessions.

One thing I would change in the API before the Flutter app starts using it
in the next activity is to calculate all ticket-list positions in one query
instead of running a separate position query for each ticket. This would
reduce database round trips as the queue grows and the app refreshes its data.

## Declaration

- [ ] No generative AI tools were used in preparing this submission.
- [x] Generative AI tools were used. Details are provided below.

**Tool used**: GPT 6.1 Sol

**Purpose**: Help with planning and implementing SQL queries and API endpoints, debugging, structuring Markdown.

**How output was checked or revised**: Compared query results with a small dataset counted by hand, tested locking with two psql sessions, checked the
web and API behavior. The examples were adapted to LaundryQ's schema, mobile numbers, and requirements.
