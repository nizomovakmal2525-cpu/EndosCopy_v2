# User Acceptance Test

Use non-real or properly consented test data.

- 1 CEO
- 1 clinic
- 1 clinic admin
- 2 doctors
- 5-10 patients
- 7-day pilot

Acceptance scenarios:

- CEO creates clinic/admin and sees audit/AI quality
- Admin creates and resets doctor accounts
- Doctor creates patient, chats, schedules care and queues analysis
- Doctor records blind final diagnosis, pathology and AI evaluation
- Patient sees only assigned doctor, safe AI advice, timeline and support
- Emergency text notifies doctor
- Cross-clinic/object access returns 403/404
- Backup restore and incident contacts are verified

Production acceptance requires no critical security, privacy or data-loss defects.
