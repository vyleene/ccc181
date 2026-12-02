# LaundryQ demo plan

## Monday, December 7: web app and API (7 minutes)

| Time | Part | What I will show |
| --- | --- | --- |
| 1 min | Problem | Dormitory laundry queues, Mika and Mang Ernie, and the MVP: join, track, leave, call, serve/no-show, and manage services. |
| 2 min | User flow | Join at phone width, show My place, then call and serve the resident as staff. |
| 1 min | Data | Show the [ERD](../week4/erd.png), a ticket row in psql, and the Reports page. |
| 2 min | API | Run the [Postman collection](laundryq.postman_collection.json), then send an invalid ticket request to show a 422 error. |
| 1 min | Code | Explain [call_next](../../queries.py): select the oldest waiting ticket for a service, lock it, update it, and commit. |

## Failure plan

Start Docker and seed demo data before my turn. Keep screenshots ready in
case the network or live demo fails.

## Practice answers

- **Data:** Users and services store shared details; tickets link them through
  foreign keys. Identity keys give unique IDs. Restricted parent deletes
  preserve history; services can be disabled instead.
- **Queries:** The join connects tickets to users and services through their
  IDs. The partial `ix_tickets_waiting` index filters waiting tickets by service.
- **Concurrency:** Call next uses `FOR UPDATE SKIP LOCKED`, so simultaneous
  staff requests select different tickets.
- **API design:** 201 means created, 422 means invalid fields, and 409 means
  a state conflict. PATCH changes selected fields; PUT replaces a resource.
- **Validation:** Server validation checks inputs and status transitions;
  database constraints also reject invalid data when the form is bypassed.
- **Process:** Show [issue #5](https://github.com/vyleene/ccc181/issues/5),
  `feature/week6-api`, and the Week 6 pull request.

Rehearse aloud at least once with a seven-minute timer. For December 16,
add 2-3 minutes for Flutter and address the initial presentation feedback.
