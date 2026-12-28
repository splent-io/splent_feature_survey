"""A survey closes at the time typed, and keeps only answers it offers."""

from datetime import datetime

import pytest

from splent_framework.db import db
from splent_io.splent_feature_auth.repositories import UserRepository
from splent_io.splent_feature_survey.models import (
    Survey,
    SurveyQuestion,
    SurveyResponse,
)


def _signed_in(test_client):
    with test_client.application.app_context():
        user_id = (
            UserRepository()
            .create(
                email="clock@example.com",
                password="analytical",
                active=True,
                role="admin",
            )
            .id
        )
    with test_client.session_transaction() as session:
        session["_user_id"] = str(user_id)
        session["_fresh"] = True


@pytest.fixture
def madrid(test_app, monkeypatch):
    monkeypatch.setitem(test_app.config, "TIMEZONE", "Europe/Madrid")


def test_a_survey_that_closes_at_ten_closes_at_ten(test_client, madrid):
    _signed_in(test_client)
    test_client.post(
        "/admin/surveys/new",
        data={"title": "Until ten", "closes_at": "2026-07-10T10:00"},
    )

    with test_client.application.app_context():
        survey = Survey.query.filter_by(title="Until ten").one()
        assert survey.closes_at == datetime(2026, 7, 10, 8)
        survey_id = survey.id
    form = test_client.get(f"/admin/surveys/{survey_id}/edit").text
    assert 'value="2026-07-10T10:00"' in form


@pytest.mark.parametrize(
    "type_, options, offered, made_up",
    [
        ("scale", {"min": 1, "max": 5}, "5", "900"),
        ("scale", {}, "0", "-1"),
        ("single", {"choices": ["Red", "Blue"]}, "Blue", "Green"),
        ("multiple", {"choices": ["Red", "Blue"]}, ["Red", "Blue"], ["Red", "Green"]),
        ("yesno", {}, "Yes", "Perhaps"),
        ("text", {}, "anything", None),
    ],
)
def test_only_an_answer_the_form_offers_is_kept(
    test_client, test_app, monkeypatch, type_, options, offered, made_up
):
    """A 900 on a scale of five was stored, and moved the average."""
    monkeypatch.setitem(test_app.config, "BABEL_DEFAULT_LOCALE", "en")
    with test_client.application.app_context():
        survey = Survey(title="Feedback", slug="feedback", published=True)
        survey.questions = [SurveyQuestion(prompt="?", type=type_, options=options)]
        db.session.add(survey)
        db.session.commit()
        field = f"q{survey.questions[0].id}"

    def stored():
        with test_client.application.app_context():
            return SurveyResponse.query.count()

    if made_up is not None:
        test_client.post("/survey/feedback", data={field: made_up})
        assert stored() == 0
    test_client.post("/survey/feedback", data={field: offered})
    assert stored() == 1
