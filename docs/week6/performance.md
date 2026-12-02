# LaundryQ index performance

Measured with 200,000 development tickets across 50 residents, three services,
and 90 days. Ran `ANALYZE tickets` before measuring. Test residents use mobile
numbers to match LaundryQ's schema.

## Query

```sql
EXPLAIN ANALYZE
SELECT id FROM tickets
WHERE service_id = 2 AND status = 'waiting'
ORDER BY created_at, id;
```

## Before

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

## After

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

The plan changed from a sequential scan to a bitmap scan using
`ix_tickets_waiting`; execution fell from **22.117 ms to 4.248 ms** (about
5.2 times faster in this run). Both plans return 6,663 rows and sort by
`created_at, id`.

[Migration](../../migrations/versions/2ddf7963ad07_add_ticket_indexes.py) adds
`ix_tickets_user_id`, `ix_tickets_created_at`, and the partial
`ix_tickets_waiting (service_id, created_at) WHERE status = 'waiting'`.
Reviewed and applied through Flask-Migrate.

Rebuilt with `docker compose down -v`, `docker compose up -d`, migration
upgrade, and seed. All three indexes were recreated; `flask db check` found
no schema differences. Final data: 0 residents, 0 tickets, 3 seeded services.
