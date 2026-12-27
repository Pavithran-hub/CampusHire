# CampusHire Architecture Notes

Approved Phase 1 design decisions:
- **Architecture:** Modular monolith (FastAPI + SQLAlchemy 2.0 sync + Alembic + PostgreSQL) plus Celery worker/beat (Redis) and Mailpit.
- **Waitlist Offer Model:** A 30-minute waitlist offer creates a `bookings` row with `status = 'held'` linked to `waitlist_entries`, reusing `POST /bookings/{id}/confirm`.
- **Drive Publishing & Slot Creation:** Recruiters manage draft drives, rounds, and slots; only Admin publishes drives. Creating or publishing a slot locks the `placement_drives` row (`FOR NO KEY UPDATE`) and rejects if the drive is `cancelled` or `closed`. Booking requires both drive and slot to be `published`.
- **Concurrency:** Lock `users` row (`student_id`) then `slots` rows in ascending `id` order (`FOR NO KEY UPDATE` / `with_for_update(key_share=True)`), re-read booking/waitlist rows fresh after locking, read `clock_timestamp()`, lazily expire stale holds, re-check all rules, then write and commit.
- **Result Override & Eligibility:** Booking Round `N` requires **all** earlier rounds (`sequence < N`) to be `selected`. Changing `selected` → `rejected` when later rounds are processed requires an explicit admin override with a written reason, locks student then affected slots ascending, keeps attended records, audits everything, and blocks further rounds.
- **Notifications (Transactional Outbox):** Save `notifications` (`status = 'pending'`) in the same transaction as booking/waitlist/cancel writes so Release 1 works without Celery and Release 2 Celery beat cannot lose events.
- **Integrity:** Composite FK `(slot_id, round_id) REFERENCES slots(id, round_id)` and partial unique index on `(student_id, round_id) WHERE status IN ('held','confirmed','attended','no_show')`.
- **Timestamps:** Store `TIMESTAMPTZ` in UTC; display in `Asia/Kolkata` (IST).
