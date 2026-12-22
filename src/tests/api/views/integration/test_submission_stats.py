# SPDX-FileCopyrightText: 2017-present Tobias Kunze
# SPDX-License-Identifier: AGPL-3.0-only WITH LicenseRef-Pretalx-AGPL-3.0-Terms

import pytest
from django_scopes import scopes_disabled

from pretalx.person.models.auth_token import ENDPOINTS
from pretalx.submission.enums import SubmissionStates
from tests.factories import SubmissionFactory, TrackFactory, UserApiTokenFactory

pytestmark = [pytest.mark.integration, pytest.mark.django_db]


@pytest.fixture
def orga_user_write_token(organiser_user):
    return UserApiTokenFactory(
        user=organiser_user,
        limit_events=list(organiser_user.get_events_with_any_permission()),
        endpoints=dict.fromkeys(
            ENDPOINTS, ["list", "retrieve", "create", "update", "destroy", "actions"]
        ),
    )


def test_submission_stats_anonymous_returns_401(client, event):
    response = client.get(f"{event.api_urls.submissions}stats/", follow=True)
    assert response.status_code == 401


def test_submission_stats_counts_per_state_and_track(
    client, event, orga_user_write_token, track
):
    with scopes_disabled():
        empty_track = TrackFactory(event=event)
        SubmissionFactory(event=event, state=SubmissionStates.SUBMITTED, track=track)
        SubmissionFactory(event=event, state=SubmissionStates.SUBMITTED, track=None)
        SubmissionFactory(event=event, state=SubmissionStates.ACCEPTED, track=track)

    response = client.get(
        f"{event.api_urls.submissions}stats/",
        follow=True,
        headers={"Authorization": f"Token {orga_user_write_token.token}"},
    )

    assert response.status_code == 200
    content = response.json()
    assert set(content["states"]) == set(SubmissionStates.values)
    assert content["states"][SubmissionStates.SUBMITTED] == 2
    assert content["states"][SubmissionStates.ACCEPTED] == 1
    assert content["states"][SubmissionStates.REJECTED] == 0

    tracks = {t["id"]: t for t in content["tracks"]}
    assert tracks[track.pk]["count"] == 2
    assert tracks[empty_track.pk]["count"] == 0
    assert tracks[None] == {"id": None, "name": None, "count": 1}
