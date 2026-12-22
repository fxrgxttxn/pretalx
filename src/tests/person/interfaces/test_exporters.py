# SPDX-FileCopyrightText: 2026-present Tobias Kunze
# SPDX-License-Identifier: AGPL-3.0-only WITH LicenseRef-Pretalx-AGPL-3.0-Terms
import csv
import datetime as dt
from io import StringIO

import pytest
from django_scopes import scope

from pretalx.person.interfaces.exporters import (
    CSVSpeakerExporter,
    CSVSpeakerTalkStatsExporter,
)
from pretalx.submission.models import SubmissionStates
from tests.factories import (
    EventFactory,
    ScheduleFactory,
    SpeakerFactory,
    SubmissionFactory,
    TalkSlotFactory,
)

pytestmark = [pytest.mark.unit, pytest.mark.django_db]


@pytest.fixture
def exporter(event):
    return CSVSpeakerExporter(ScheduleFactory.build(event=event))


@pytest.fixture
def talk_stats_exporter(event):
    return CSVSpeakerTalkStatsExporter(ScheduleFactory.build(event=event))


def _parse_csv(csv_text):
    # CSV exports are prefixed with a UTF-8 BOM so Excel detects the
    # encoding; strip it before parsing so the first column name stays clean.
    csv_text = csv_text.removeprefix("﻿")
    reader = csv.DictReader(StringIO(csv_text))
    return list(reader)


def test_csv_speaker_exporter_empty_event(event, exporter):
    with scope(event=event):
        fieldnames, data = exporter.get_csv_data(request=None)
        csv_output = exporter.get_data(request=None)
        filename, content_type, rendered = exporter.render(request=None)

    assert fieldnames == ["name", "email", "confirmed"]
    assert data == []
    assert _parse_csv(csv_output) == []
    assert "name,email,confirmed" in csv_output
    assert filename.startswith(f"{event.slug}-speakers-")
    assert filename.endswith(".csv")
    assert content_type == "text/plain"
    assert "name,email,confirmed" in rendered


def test_csv_speaker_exporter_lists_accepted_and_standalone_speakers(event, exporter):
    accepted = SpeakerFactory(event=event, user__email="accepted@example.com")
    SubmissionFactory(event=event, state=SubmissionStates.ACCEPTED).speakers.add(
        accepted
    )
    confirmed = SpeakerFactory(event=event, user__email="confirmed@example.com")
    SubmissionFactory(event=event, state=SubmissionStates.CONFIRMED).speakers.add(
        confirmed
    )
    mixed = SpeakerFactory(event=event, user__email="mixed@example.com")
    SubmissionFactory(event=event, state=SubmissionStates.ACCEPTED).speakers.add(mixed)
    SubmissionFactory(event=event, state=SubmissionStates.CONFIRMED).speakers.add(mixed)
    SpeakerFactory(
        event=event,
        user=None,
        origin="orga",
        name="Standalone",
        email="standalone@example.com",
    )
    SpeakerFactory(event=event, origin="cfp")
    for state in (
        SubmissionStates.SUBMITTED,
        SubmissionStates.REJECTED,
        SubmissionStates.CANCELED,
        SubmissionStates.WITHDRAWN,
        SubmissionStates.DRAFT,
    ):
        SubmissionFactory(event=event, state=state).speakers.add(
            SpeakerFactory(event=event)
        )
    other_event = EventFactory()
    SubmissionFactory(event=other_event, state=SubmissionStates.ACCEPTED).speakers.add(
        SpeakerFactory(event=other_event)
    )

    with scope(event=event):
        _, data = exporter.get_csv_data(request=None)
        rows = _parse_csv(exporter.get_data(request=None))

    expected = [
        {
            "name": accepted.get_display_name(),
            "email": "accepted@example.com",
            "confirmed": "False",
        },
        {
            "name": confirmed.get_display_name(),
            "email": "confirmed@example.com",
            "confirmed": "True",
        },
        {
            "name": mixed.get_display_name(),
            "email": "mixed@example.com",
            "confirmed": "True",
        },
        {"name": "Standalone", "email": "standalone@example.com", "confirmed": "False"},
    ]
    assert sorted(data, key=lambda row: row["email"]) == expected
    assert sorted(rows, key=lambda row: row["email"]) == expected


def test_talk_stats_exporter_empty_event(event, talk_stats_exporter):
    with scope(event=event):
        fieldnames, data = talk_stats_exporter.get_csv_data(request=None)
        rows = _parse_csv(talk_stats_exporter.get_data(request=None))
        filename, content_type, _content = talk_stats_exporter.render(request=None)

    assert fieldnames == ["name", "email", "accepted_talks", "scheduled_minutes"]
    assert data == []
    assert rows == []
    assert filename.startswith(f"{event.slug}-speaker-talk-stats-")
    assert filename.endswith(".csv")
    assert content_type == "text/plain"


def test_talk_stats_exporter_counts_accepted_talks_and_scheduled_minutes(
    event, talk_stats_exporter
):
    start = event.datetime_from
    busy = SpeakerFactory(event=event, user__email="busy@example.com")
    shared = SpeakerFactory(event=event, user__email="shared@example.com")
    long_talk = SubmissionFactory(event=event, state=SubmissionStates.ACCEPTED)
    long_talk.speakers.add(busy, shared)
    TalkSlotFactory(
        submission=long_talk, start=start, end=start + dt.timedelta(minutes=90)
    )
    confirmed_talk = SubmissionFactory(event=event, state=SubmissionStates.CONFIRMED)
    confirmed_talk.speakers.add(busy)
    TalkSlotFactory(
        submission=confirmed_talk, start=start, end=start + dt.timedelta(minutes=30)
    )

    # Accepted but not scheduled: counts as a talk, contributes no minutes.
    unscheduled = SpeakerFactory(event=event, user__email="unscheduled@example.com")
    SubmissionFactory(event=event, state=SubmissionStates.ACCEPTED).speakers.add(
        unscheduled
    )
    # A slot without an end time is not a scheduled duration.
    partial = SpeakerFactory(event=event, user__email="partial@example.com")
    partial_talk = SubmissionFactory(event=event, state=SubmissionStates.ACCEPTED)
    partial_talk.speakers.add(partial)
    TalkSlotFactory(submission=partial_talk, start=start, end=None)

    # Not accepted, so not listed at all.
    pending = SpeakerFactory(event=event, user__email="pending@example.com")
    SubmissionFactory(event=event, state=SubmissionStates.SUBMITTED).speakers.add(
        pending
    )

    with scope(event=event):
        _, data = talk_stats_exporter.get_csv_data(request=None)
        rows = _parse_csv(talk_stats_exporter.get_data(request=None))

    expected = [
        {
            "name": busy.get_display_name(),
            "email": "busy@example.com",
            "accepted_talks": "2",
            "scheduled_minutes": "120",
        },
        {
            "name": shared.get_display_name(),
            "email": "shared@example.com",
            "accepted_talks": "1",
            "scheduled_minutes": "90",
        },
        {
            "name": unscheduled.get_display_name(),
            "email": "unscheduled@example.com",
            "accepted_talks": "1",
            "scheduled_minutes": "0",
        },
        {
            "name": partial.get_display_name(),
            "email": "partial@example.com",
            "accepted_talks": "1",
            "scheduled_minutes": "0",
        },
    ]
    # Raw rows keep integers; the CSV serialises them as strings.
    assert sorted(data, key=lambda row: row["email"]) == [
        {
            "name": row["name"],
            "email": row["email"],
            "accepted_talks": int(row["accepted_talks"]),
            "scheduled_minutes": int(row["scheduled_minutes"]),
        }
        for row in expected
    ]
    assert sorted(rows, key=lambda row: row["email"]) == expected
