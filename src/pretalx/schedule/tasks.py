# SPDX-FileCopyrightText: 2025-present Tobias Kunze
# SPDX-License-Identifier: AGPL-3.0-only WITH LicenseRef-Pretalx-AGPL-3.0-Terms

from django_scopes import scope, scopes_disabled

from pretalx.celery_app import app


@app.task(name="pretalx.schedule.send_talk_reminders")
def task_send_talk_reminders(event_slug):
    from pretalx.event.models import Event  # noqa: PLC0415 -- leaf
    from pretalx.schedule.domain.reminders import send_talk_reminders  # noqa: PLC0415 -- leaf

    with scopes_disabled():
        event = Event.objects.filter(slug=event_slug).first()
    if not event:
        return

    with scope(event=event):
        send_talk_reminders(event)


@app.task(name="pretalx.schedule.update_unreleased_schedule_changes")
def task_update_unreleased_schedule_changes(event=None, value=None):
    from pretalx.event.models import Event  # noqa: PLC0415 -- leaf
    from pretalx.schedule.domain.changes import update_unreleased_schedule_changes  # noqa: PLC0415 -- leaf

    event = Event.objects.get(slug=event)
    with scope(event=event):
        update_unreleased_schedule_changes(event=event, value=value)
