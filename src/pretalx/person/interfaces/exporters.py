# SPDX-FileCopyrightText: 2019-present Tobias Kunze
# SPDX-License-Identifier: AGPL-3.0-only WITH LicenseRef-Pretalx-AGPL-3.0-Terms

from django.db.models import Exists, OuterRef, Q
from django.utils.translation import gettext_lazy as _

from pretalx.common.exporter import BaseExporter, CSVExporterMixin
from pretalx.person.domain.queries.profile import submitters_for_event
from pretalx.submission.models import Submission, SubmissionStates
from pretalx.submission.models.submission import SpeakerRole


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


class CSVSpeakerStatsExporter(CSVExporterMixin, BaseExporter):
    """Speakers with their number of accepted talks and scheduled minutes."""

    public = False
    icon = "fa-clock-o"
    identifier = "speaker-stats.csv"
    group = "speaker"
    filename_identifier = "speaker-stats"

    @property
    def verbose_name(self):
        return _("Speaker talk statistics CSV")

    def get_csv_data(self, request, **kwargs):
        fieldnames = ["name", "email", "accepted_talks", "scheduled_minutes"]
        states = (SubmissionStates.ACCEPTED, SubmissionStates.CONFIRMED)

        # Scheduled minutes per submission, taken from the schedule this
        # exporter was invoked for.
        minutes = {}
        slots = self.schedule.talks.filter(
            submission__state__in=states,
            submission__isnull=False,
            start__isnull=False,
            end__isnull=False,
        ).values_list("submission_id", "start", "end")
        for submission_id, start, end in slots:
            minutes[submission_id] = minutes.get(submission_id, 0) + int(
                (end - start).total_seconds() / 60
            )

        stats = {}
        roles = SpeakerRole.objects.filter(
            submission__event=self.event, submission__state__in=states
        ).values_list("speaker_id", "submission_id")
        for speaker_id, submission_id in roles:
            entry = stats.setdefault(speaker_id, [set(), 0])
            if submission_id not in entry[0]:
                entry[0].add(submission_id)
                entry[1] += minutes.get(submission_id, 0)

        data = []
        for speaker in submitters_for_event(self.event, include_bare=True):
            submission_ids, total = stats.get(speaker.pk, (set(), 0))
            data.append(
                {
                    "name": speaker.get_display_name(),
                    "email": speaker.effective_email or "",
                    "accepted_talks": len(submission_ids),
                    "scheduled_minutes": total,
                }
            )
        return fieldnames, data
