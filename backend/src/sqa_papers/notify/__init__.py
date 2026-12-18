"""Notifications (ADR 6, docs/develop/notifications.md).

- ``record``: every review write records one event in its own transaction and fans it out to the
  project members whose watch level wants it (``record.record``); mentions (``mentions``).
- ``inbox``: the in-app inbox below ``/api/me/notifications`` and its retention.
- ``archive_notice``: the owner hears 7 days before a project archives itself.
"""
