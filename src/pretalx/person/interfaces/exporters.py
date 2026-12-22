# SPDX-FileCopyrightText: 2019-present Tobias Kunze
# SPDX-License-Identifier: AGPL-3.0-only WITH LicenseRef-Pretalx-AGPL-3.0-Terms

from django.db.models import Exists, OuterRef, Q
from django.utils.translation import gettext_lazy as _

from pretalx.common.exporter import BaseExporter, CSVExporterMixin
from pretalx.person.domain.queries.profile import submitters_for_event
from pretalx.schedule.models import TalkSlot
from pretalx.submission.models import Submission, SubmissionStates


class CSVSpeakerExporter(CSVExporterMixin, BaseExporter):
    public = False
    icon = "fa-users"
    identifier = "speakers.csv"
    cors = "*"
    group = "speaker"
    filename_identifier = "speakers"

    @property
    def verbose_name(self):
        return _("Speaker CSV")

    def get_csv_data(self, request, **kwargs):
        fieldnames = ["name", "email", "confirmed"]
        speaker_subs = Submission.objects.filter(speakers=OuterRef("pk"))
        speakers = (
            submitters_for_event(self.event, include_bare=True)
            .annotate(
                has_accepted=Exists(
                    speaker_subs.filter(state=SubmissionStates.ACCEPTED)
                ),
                has_confirmed=Exists(
                    speaker_subs.filter(state=SubmissionStates.CONFIRMED)
                ),
                has_submissions=Exists(speaker_subs),
            )
            .filter(
                Q(has_accepted=True) | Q(has_confirmed=True) | Q(has_submissions=False)
            )
        )
        data = [
            {
                "name": speaker.get_display_name(),
                "email": speaker.effective_email or "",
                "confirmed": str(speaker.has_confirmed),
            }
            for speaker in speakers
        ]
        return fieldnames, data


ACCEPTED_TALK_STATES = [SubmissionStates.ACCEPTED, SubmissionStates.CONFIRMED]


class CSVSpeakerTalkStatsExporter(CSVExporterMixin, BaseExporter):
    """Lists every speaker with at least one accepted or confirmed talk, together
    with how many such talks they have and the total minutes those talks are
    scheduled for in the work-in-progress schedule.

    A talk with several speakers counts fully towards each of them. Only slots
    with both a start and an end time count as scheduled.
    """

    public = False
    icon = "fa-clock"
    identifier = "speaker-talk-stats.csv"
    group = "speaker"
    filename_identifier = "speaker-talk-stats"

    @property
    def verbose_name(self):
        return _("Speaker talk statistics CSV")

    def get_csv_data(self, request, **kwargs):
        fieldnames = ["name", "email", "accepted_talks", "scheduled_minutes"]
        scheduled_minutes = {}
        slots = TalkSlot.objects.filter(
            schedule__event=self.event,
            schedule__version__isnull=True,
            submission__state__in=ACCEPTED_TALK_STATES,
            start__isnull=False,
            end__isnull=False,
        ).select_related("submission")
        for slot in slots:
            scheduled_minutes[slot.submission_id] = (
                scheduled_minutes.get(slot.submission_id, 0) + slot.duration
            )

        stats = {}
        submissions = Submission.objects.filter(
            event=self.event, state__in=ACCEPTED_TALK_STATES
        ).prefetch_related("speakers")
        for submission in submissions:
            minutes = scheduled_minutes.get(submission.pk, 0)
            for speaker in submission.speakers.all():
                entry = stats.setdefault(
                    speaker.pk,
                    {"speaker": speaker, "accepted_talks": 0, "scheduled_minutes": 0},
                )
                entry["accepted_talks"] += 1
                entry["scheduled_minutes"] += minutes

        ordered = sorted(
            stats.values(), key=lambda entry: entry["speaker"].get_display_name()
        )
        data = [
            {
                "name": entry["speaker"].get_display_name(),
                "email": entry["speaker"].effective_email or "",
                "accepted_talks": entry["accepted_talks"],
                "scheduled_minutes": entry["scheduled_minutes"],
            }
            for entry in ordered
        ]
        return fieldnames, data
