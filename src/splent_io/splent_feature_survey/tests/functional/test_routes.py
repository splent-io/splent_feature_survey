"""Functional tests: rendering, required-field validation, storage, aggregation."""

from splent_framework.db import db
from splent_io.splent_feature_survey.models import (
    Survey,
    SurveyQuestion,
    SurveyResponse,
)
from splent_io.splent_feature_survey.services import SurveyService


def _survey(app):
    with app.app_context():
        s = Survey(title="Feedback", slug="feedback", published=True)
        db.session.add(s)
        db.session.commit()
        q1 = SurveyQuestion(
            survey_id=s.id,
            prompt="Rate it",
            type="scale",
            required=True,
            options={"min": 0, "max": 5},
            order=1,
        )
        q2 = SurveyQuestion(
            survey_id=s.id, prompt="Comments", type="textarea", required=False, order=2
        )
        db.session.add_all([q1, q2])
        db.session.commit()
        return s.id, q1.id, q2.id


def test_public_form_renders(test_client):
    _survey(test_client.application)
    r = test_client.get("/survey/feedback")
    assert r.status_code == 200 and "Rate it" in r.data.decode()


def test_required_validation_blocks_and_valid_submits(test_client):
    sid, q1, q2 = _survey(test_client.application)
    # missing required scale -> re-render, nothing stored
    r = test_client.post("/survey/feedback", data={f"q{q2}": "nice"})
    assert r.status_code == 200
    with test_client.application.app_context():
        assert SurveyResponse.query.count() == 0
    # valid -> stored, thank-you
    r = test_client.post("/survey/feedback", data={f"q{q1}": "5", f"q{q2}": "great"})
    assert r.status_code == 200
    with test_client.application.app_context():
        assert SurveyResponse.query.count() == 1
        svc = SurveyService()
        res = svc.results(Survey.query.get(sid))
        scale = [e for e in res if e["question"].id == q1][0]
        assert scale["average"] == 5.0 and scale["n"] == 1


def test_unpublished_is_404(test_client):
    with test_client.application.app_context():
        s = Survey(title="Hidden", slug="hidden", published=False)
        db.session.add(s)
        db.session.commit()
    assert test_client.get("/survey/hidden").status_code == 404


def test_admin_requires_login(test_client):
    assert test_client.get("/admin/surveys").status_code in (302, 401, 403)
