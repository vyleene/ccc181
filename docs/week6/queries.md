# LaundryQ Week 6 queries

## Part 2: dashboard join (FR-05)

[queries.py](../../queries.py) loads waiting/called tickets with resident and
service details in one query. The optional service filter uses a bound parameter.

```sql
SELECT t.id, u.name AS person, u.mobile_number,
       s.name AS service, t.status, t.created_at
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
