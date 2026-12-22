# SPDX-FileCopyrightText: 2026-present Tobias Kunze
# SPDX-License-Identifier: AGPL-3.0-only WITH LicenseRef-Pretalx-AGPL-3.0-Terms
import datetime as dt

import pytest
from django.core import mail as djmail
from django.utils.timezone import now
from django_scopes import scope

from pretalx.schedule.domain.reminders import get_reminder_day, send_talk_reminders
from pretalx.schedule.models import Schedule
from pretalx.submission.models import SubmissionStates
from tests.factories import (
    RoomFactory,
    SpeakerFactory,
    SubmissionFactory,
    TalkSlotFactory,
)

pytestmark = [pytest.mark.unit, pytest.mark.django_db]


def _release(event):
    Schedule.objects.filter(pk=event.wip_schedule.pk).update(published=now())
    event.__dict__.pop("current_schedule", None)


def _slot_on(event, day, submission, room):
    start = dt.datetime.combine(day, dt.time(hour=10), tzinfo=event.tz)
    return TalkSlotFactory(
        submission=submission,
        is_visible=True,
        room=room,
        start=start,
        end=start + dt.timedelta(hours=1),
    )


def test_send_talk_reminders_mails_speaker_for_tomorrows_talk_once(event):
    djmail.outbox = []
    speaker = SpeakerFactory(event=event)
    submission = SubmissionFactory(event=event, state=SubmissionStates.CONFIRMED)
    submission.speakers.add(speaker)
    room = RoomFactory(event=event, name="Main Hall")
    with scope(event=event):
        _slot_on(event, get_reminder_day(event), submission, room)
        _release(event)

        send_talk_reminders(event)
        send_talk_reminders(event)

    assert len(djmail.outbox) == 1
    mail = djmail.outbox[0]
    assert mail.to == [speaker.effective_email]
    assert submission.title in mail.subject
    assert "Main Hall" in mail.body


def test_send_talk_reminders_skips_talks_not_scheduled_tomorrow(event):
    djmail.outbox = []
    speaker = SpeakerFactory(event=event)
    submission = SubmissionFactory(event=event, state=SubmissionStates.CONFIRMED)
    submission.speakers.add(speaker)
    room = RoomFactory(event=event)
    with scope(event=event):
        day_after = get_reminder_day(event) + dt.timedelta(days=1)
        _slot_on(event, day_after, submission, room)
        _release(event)

        send_talk_reminders(event)

    assert djmail.outbox == []
