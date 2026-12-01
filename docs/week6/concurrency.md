# LaundryQ concurrency (FR-06)

## Two-session test

Two independent psql sessions used a temporary service with three waiting
tickets sharing the same arrival time. Each ran:

```sql
BEGIN;
SELECT id FROM tickets
WHERE service_id = :service_id AND status = 'waiting'
ORDER BY created_at, id LIMIT 1 FOR UPDATE;
```

Here `service_id` is the test service ID. After committing both sessions,
the test was repeated with `FOR UPDATE SKIP LOCKED`. Copied output:

```text
FOR UPDATE: session A -> 73; session B waits (pg_stat_activity: Lock).
After A COMMIT: session B -> 73.
SKIP LOCKED: session A -> 73; session B -> 74, without waiting.
Concurrent call_next helpers -> [73, 74]; both called with timestamps; other service unchanged.
```

[call_next](../../queries.py) locks the oldest waiting ticket for one service,
updates its status and called time, then commits. Two staff therefore cannot
call the same waiting resident. The forms submit the service ID, so the server
selects the next ticket when clicked. Temporary test records were removed.

## LaundryQ race

Two join requests using the same mobile number can both try to create a
resident. The existing UNIQUE constraint on `users.mobile_number` prevents
duplicate residents; the losing transaction rolls back and returns 409.
