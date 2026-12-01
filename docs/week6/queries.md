# LaundryQ Week 6 queries

## Part 2: dashboard join (FR-05)

[queries.py](../../queries.py) loads waiting/called tickets with resident and
service details in one query. The optional service filter uses a bound parameter.

```sql
SELECT t.id, u.name AS person, u.mobile_number,
       s.name AS service, t.status, t.created_at,
       t.status = 'waiting' AND t.created_at < now() - (
           SELECT AVG(called_at - created_at)
           FROM tickets WHERE called_at IS NOT NULL
       ) AS waiting_long
FROM tickets t
JOIN users u ON u.id = t.user_id
JOIN services s ON s.id = t.service_id
WHERE t.status IN ('waiting', 'called')
  AND (CAST(:service_id AS integer) IS NULL OR t.service_id = :service_id)
ORDER BY t.created_at, t.id;
```

SELECT counts cover a full dashboard render with four active tickets,
four residents, two services, and no resident session.

| SELECTs | Before | After |
| --- | --- | --- |
| Queue | 1 | 1 |
| Service filter | 1 | 1 |
| Resident lookups | 4 | 0 |
| **Total** | **6** | **2** |

An active resident session adds one navigation lookup; the queue still uses
one query.

Row counts were checked against:

```sql
SELECT count(*) FROM tickets WHERE status IN ('waiting', 'called');
```

| Check | Database | Joined rows | Displayed rows |
| --- | --- | --- | --- |
| All services | 4 | 4 | 4 |
| Wash and dry | 2 | 2 | 2 |
| Wash only | 2 | 2 | 2 |
| Dry only | 0 | 0 | 0 |
| Pagination fixture | 15 | 15 | 10 + 5 |

Filtering, empty states, and equal-arrival-time ordering passed. Served,
no-show, and left tickets are excluded. Temporary fixtures were rolled back.

## Part 4: reports (FR-05, FR-09)

Daily summary groups by join date; the departure report groups by `left_at`.
Both cover the last seven Philippine calendar days. SQL is implemented in
[queries.py](../../queries.py).

### Daily summary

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
FROM daily ORDER BY day DESC;
```

### Today by service

```sql
SELECT s.name, COUNT(t.id) AS tickets,
       AVG(t.called_at - t.created_at) AS avg_wait
FROM services s
LEFT JOIN tickets t ON t.service_id = s.id
    AND (t.created_at AT TIME ZONE 'Asia/Manila')::date
        = (now() AT TIME ZONE 'Asia/Manila')::date
GROUP BY s.id, s.name
ORDER BY tickets DESC, s.name, s.id;
```

### Mang Ernie's report: left before being served

```sql
SELECT (t.left_at AT TIME ZONE 'Asia/Manila')::date AS day,
       s.name AS service, COUNT(*) AS left_queue
FROM tickets t
JOIN services s ON s.id = t.service_id
WHERE t.status = 'left'
  AND (t.left_at AT TIME ZONE 'Asia/Manila')::date
      BETWEEN (now() AT TIME ZONE 'Asia/Manila')::date - 6
          AND (now() AT TIME ZONE 'Asia/Manila')::date
GROUP BY 1, s.id, s.name
ORDER BY day DESC, s.name, s.id;
```

### Correctness

Created five tickets through the app, called and served two, and let one leave.

| Query | Expected | Actual | Match? |
| --- | --- | --- | --- |
| Daily summary, today | Joined 5, served 2, no-show 0, left 1, served 40.0% | 5, 2, 0, 1, 40.0% | Yes |
| Today by service | Wash and dry 4, Wash only 1, Dry only 0 | 4, 1, 0 | Yes |
| Departures, today | Wash and dry 1 | Wash and dry 1 | Yes |
