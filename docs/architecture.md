# CampusHire Architecture Notes

Approved Phase 1 design decisions:
- **Architecture:** Modular monolith (FastAPI + SQLAlchemy 2.0 sync + Alembic + PostgreSQL) plus Celery worker/beat (Redis) and Mailpit.
- **Waitlist Offer Model:** A 30-minute waitlist offer creates a `bookings` row with `status = 'held'` linked to `waitlist_entries`, reusing `POST /bookings/{id}/confirm`.
- **Drive Publishing:** Recruiters manage draft drives, rounds, and slots; only Admin publishes drives. Booking requires both drive and slot to be `published`.
- **Concurrency:** Lock `users` row (`student_id`) then `slots` rows in ascending `id` order (`FOR UPDATE`), read `clock_timestamp()` after locking, lazily expire stale holds, re-check all rules, then write and commit.
- **Integrity:** Composite FK `(slot_id, round_id) REFERENCES slots(id, round_id)` and partial unique index on `(student_id, round_id) WHERE status IN ('held','confirmed','attended','no_show')`.
- **Timestamps:** Store `TIMESTAMPTZ` in UTC; display in `Asia/Kolkata` (IST).
