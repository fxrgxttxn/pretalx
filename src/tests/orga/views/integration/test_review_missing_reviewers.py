# SPDX-FileCopyrightText: 2026-present Tobias Kunze
# SPDX-License-Identifier: AGPL-3.0-only WITH LicenseRef-Pretalx-AGPL-3.0-Terms

from datetime import timedelta

import pytest
from django_scopes import scopes_disabled

from pretalx.submission.domain.queries.review import reviewers_without_reviews_in_phase
from pretalx.submission.models import SubmissionStates
from tests.factories import ReviewFactory, SubmissionFactory
from tests.utils import make_orga_user

pytestmark = [pytest.mark.integration, pytest.mark.django_db]


def _make_reviewer(event):
    return make_orga_user(
        event,
        is_reviewer=True,
        can_change_submissions=False,
        can_change_organiser_settings=False,
    )


def test_missing_reviewers_page_lists_only_reviewers_without_reviews(client, event):
    with scopes_disabled():
        orga = make_orga_user(
            event,
            can_change_event_settings=True,
            can_change_submissions=False,
        )
        reviewed = _make_reviewer(event)
        missing = _make_reviewer(event)
        submission = SubmissionFactory(event=event, state=SubmissionStates.SUBMITTED)
        ReviewFactory(submission=submission, user=reviewed)
        reviewed_email = reviewed.email
        missing_email = missing.email
    client.force_login(orga)

    response = client.get(event.orga_urls.reviews + "missing-reviewers/")

    assert response.status_code == 200
    content = response.content.decode()
    assert missing_email in content
    assert reviewed_email not in content


def test_missing_reviewers_page_denied_for_reviewer(client, event):
    with scopes_disabled():
        reviewer = _make_reviewer(event)
    client.force_login(reviewer)

    response = client.get(event.orga_urls.reviews + "missing-reviewers/")

    assert response.status_code == 404


def test_reviewers_without_reviews_in_phase_respects_phase_window(event):
    with scopes_disabled():
        early_reviewer = _make_reviewer(event)
        late_reviewer = _make_reviewer(event)
        submission = SubmissionFactory(event=event, state=SubmissionStates.SUBMITTED)
        review = ReviewFactory(submission=submission, user=early_reviewer)
        phase = event.active_review_phase
        # The review was created just now, so a phase that ended before it
        # does not count it, while a phase that is still open does.
        phase.start = None
        phase.end = review.created - timedelta(days=1)
        phase.save()
        assert set(reviewers_without_reviews_in_phase(event, phase)) == {
            early_reviewer,
            late_reviewer,
        }

        phase.end = None
        phase.save()
        assert set(reviewers_without_reviews_in_phase(event, phase)) == {
            late_reviewer
        }
