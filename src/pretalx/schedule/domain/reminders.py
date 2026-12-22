# SPDX-FileCopyrightText: 2026-present Tobias Kunze
# SPDX-License-Identifier: AGPL-3.0-only WITH LicenseRef-Pretalx-AGPL-3.0-Terms

import datetime as dt
import logging

from django.contrib.contenttypes.models import ContentType
from django.utils.timezone import now
from django.utils.translation import gettext_noop as _
from i18nfield.strings import LazyI18nString

from pretalx.common.exceptions import SendMailException
from pretalx.common.language import language

logger = logging.getLogger(__name__)

TALK_REMINDER_ACTION = "pretalx.submission.talk_reminder"

TALK_REMINDER_SUBJECT = LazyI18nString.from_gettext(
    _("Your session {submission_title} is tomorrow")
)
TALK_REMINDER_TEXT = LazyI18nString.from_gettext(
    _("""Hi {name}!

Just a reminder that your session “{submission_title}” at {event_name} is
scheduled for tomorrow:

Date: {session_start_date}
Start time: {session_start_time}
Room: {session_room}

We look forward to seeing you! Please contact us if there is any problem with
your session.

The {event_name} organisers""")
)


def get_reminder_day(event):
    """The local date (in the event's timezone) that talks must fall on to
    trigger a reminder: tomorrow."""
    return now().astimezone(event.tz).date() + dt.timedelta(days=1)


def get_already_reminded(event, day):
    """Return the set of ``(submission_pk, speaker_code)`` pairs that already
    received a talk reminder for ``day``, so that repeated periodic runs do not
    email the same speaker twice."""
    from pretalx.common.models import ActivityLog  # noqa: PLC0415 -- circular import
    from pretalx.submission.models import Submission  # noqa: PLC0415 -- circular import

    logs = ActivityLog.objects.filter(
        event=event,
        action_type=TALK_REMINDER_ACTION,
        content_type=ContentType.objects.get_for_model(Submission),
        data__date=day.isoformat(),
    )
    return {(log.object_id, log.json_data.get("speaker")) for log in logs}


def send_talk_reminders(event):
    """Email every speaker whose talk is scheduled for tomorrow (in the event's
    timezone) in the current released schedule, telling them the room and start
    time. Each speaker receives at most one reminder per talk and day.

    Returns the list of mails that were sent or queued."""
    from pretalx.mail.domain.queue import save_draft  # noqa: PLC0415 -- circular import
    from pretalx.mail.domain.recipient import Recipient  # noqa: PLC0415 -- circular import
    from pretalx.mail.domain.render import render_to_mail  # noqa: PLC0415 -- circular import
    from pretalx.mail.domain.send import send_draft  # noqa: PLC0415 -- circular import

    schedule = event.current_schedule
    if not schedule:
        return []

    day = get_reminder_day(event)
    start = dt.datetime.combine(day, dt.time.min, tzinfo=event.tz)
    end = start + dt.timedelta(days=1)
    slots = schedule.scheduled_talks.filter(start__gte=start, start__lt=end)
    if not slots:
        return []

    already_reminded = get_already_reminded(event, day)
    mails = []
    for slot in slots:
        submission = slot.submission
        for speaker in submission.sorted_speakers:
            if (submission.pk, speaker.code) in already_reminded:
                continue
            locale = submission.get_email_locale(speaker.effective_locale)
            with language(locale):
                subject = str(TALK_REMINDER_SUBJECT)
                text = str(TALK_REMINDER_TEXT)
            try:
                mail = render_to_mail(
                    subject_template=subject,
                    text_template=text,
                    event=event,
                    locale=locale,
                    context_kwargs={
                        "user": Recipient(speaker),
                        "submission": submission,
                        "slot": slot,
                    },
                )
            except SendMailException:
                logger.exception(
                    "Could not render talk reminder for submission %s", submission.code
                )
                continue

            if save_draft(mail, to_speakers=[speaker], submissions=[submission]):
                send_draft(mail)
                mails.append(mail)
            # Recorded even if the speaker has no email address, so that the
            # skipped notice is not repeated on every periodic run.
            submission.log_action(
                TALK_REMINDER_ACTION,
                data={"speaker": speaker.code, "date": day.isoformat()},
            )
            already_reminded.add((submission.pk, speaker.code))
    return mails
