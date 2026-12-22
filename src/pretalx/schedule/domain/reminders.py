# SPDX-FileCopyrightText: 2026-present Tobias Kunze
# SPDX-License-Identifier: AGPL-3.0-only WITH LicenseRef-Pretalx-AGPL-3.0-Terms

import datetime as dt

from django.utils.formats import date_format, time_format
from django.utils.timezone import now, override
from django.utils.translation import gettext as _

from pretalx.common.language import language
from pretalx.mail.domain.render import build_trusted_mail
from pretalx.mail.domain.send import send_transient


def _tomorrow(event):
    with override(event.tz):
        return (now().astimezone(event.tz) + dt.timedelta(days=1)).date()


def send_speaker_reminders(event):
    """Email each speaker with a talk scheduled tomorrow (in the event's
    timezone) their room and start time. Sent at most once per event and day,
    guarded by the ``speaker_reminder_last_date`` setting. The caller is
    responsible for entering the event scope. Returns the number of mails sent.
    """
    schedule = event.current_schedule
    if not schedule:
        return 0
    tomorrow = _tomorrow(event)
    if event.settings.speaker_reminder_last_date == tomorrow.isoformat():
        return 0

    tz = event.tz
    day_start = dt.datetime.combine(tomorrow, dt.time.min, tzinfo=tz)
    day_end = day_start + dt.timedelta(days=1)
    slots = schedule.scheduled_talks.filter(start__gte=day_start, start__lt=day_end)

    per_speaker = {}
    for slot in slots.order_by("start"):
        for speaker in slot.submission.sorted_speakers:
            per_speaker.setdefault(speaker, []).append(slot)

    sent = 0
    for speaker, speaker_slots in per_speaker.items():
        email = speaker.effective_email
        if not email:
            continue
        locale = speaker.effective_locale
        with language(locale), override(event.tz):
            lines = [
                _("{title}: {room}, {time}").format(
                    title=slot.submission.title,
                    room=slot.room.name,
                    time=time_format(slot.local_start, "TIME_FORMAT"),
                )
                for slot in speaker_slots
            ]
            subject = _("Reminder: your talk tomorrow at {event}").format(
                event=event.name
            )
            text = (
                _("Hello {name},").format(name=speaker.get_display_name())
                + "\n\n"
                + _("This is a reminder about your session(s) on {date}:").format(
                    date=date_format(tomorrow, "DATE_FORMAT")
                )
                + "\n\n"
                + "\n".join(f"- {line}" for line in lines)
            )
        mail = build_trusted_mail(
            event=event, to=email, subject=subject, text=text, locale=locale
        )
        send_transient(mail)
        sent += 1

    event.settings.speaker_reminder_last_date = tomorrow.isoformat()
    return sent
