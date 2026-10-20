"""Only the panel's accounts run the surveys and read their answers.

The admin screens only asked for a login, so any registered account could
build, change and delete the surveys and read every answer the respondents
sent, and the sidebar offered the link to everyone. The form a respondent
fills at /survey/<slug> stays open to everyone.
"""

import pytest

from splent_framework.db import db
from splent_io.splent_feature_auth.repositories import UserRepository
from splent_io.splent_feature_survey.models import (
    Survey,
    SurveyQuestion,
    SurveyResponse,
)

# Every admin view, as (method, path, form, what an allowed account gets).
# The paths take the ids of the survey and the question _content() creates.
ADMIN_ENDPOINTS = [
    ("GET", "/admin/surveys", None, 200),
    ("GET", "/admin/surveys/new", None, 200),
    ("POST", "/admin/surveys/new", {"title": "Another"}, 302),
    ("GET", "/admin/surveys/{survey_id}/edit", None, 200),
    ("POST", "/admin/surveys/{survey_id}/edit", {"title": "Renamed"}, 302),
    ("POST", "/admin/surveys/{survey_id}/delete", {}, 302),
    ("GET", "/admin/surveys/{survey_id}/questions", None, 200),
    (
        "POST",
        "/admin/surveys/{survey_id}/questions/add",
        {"prompt": "Anything else?", "type": "text"},
        302,
    ),
    (
        "POST",
        "/admin/questions/{question_id}/edit",
        {"prompt": "Reworded", "type": "text"},
        302,
    ),
    ("POST", "/admin/questions/{question_id}/delete", {}, 302),
    (
        "POST",
        "/admin/surveys/{survey_id}/questions/reorder",
        {"order": "{question_id}"},
        204,
    ),
    ("GET", "/admin/surveys/{survey_id}/responses", None, 200),
]

ALLOWED_ROLES = ("admin", "staff")


def _endpoint_id(endpoint):
    method, path, _form, _status = endpoint
    return f"{method} {path}"


def _account(test_client, email, role):
    with test_client.application.app_context():
        user = UserRepository().create(
            email=email, password="analytical", active=True, role=role
        )
        return user.id


def _sign_in(test_client, role):
    user_id = _account(test_client, f"{role}-survey@example.com", role)
    with test_client.session_transaction() as session:
        session["_user_id"] = str(user_id)
        session["_fresh"] = True


def _content(test_client):
    """A published survey with one question, and the ids the routes take."""
    with test_client.application.app_context():
        survey = Survey(title="Feedback", slug="feedback", published=True)
        db.session.add(survey)
        db.session.commit()
        question = SurveyQuestion(
            survey_id=survey.id,
            prompt="Comments",
            type="text",
            required=False,
            order=1,
        )
        db.session.add(question)
        db.session.commit()
        return {"survey_id": survey.id, "question_id": question.id}


def _state(test_client):
    """Everything the admin views can change, to compare before and after."""
    with test_client.application.app_context():
        db.session.expire_all()
        return sorted(
            (
                s.id,
                s.title,
                tuple((q.id, q.prompt, q.order) for q in s.questions),
            )
            for s in Survey.query.all()
        )


def _request(test_client, endpoint, ids):
    method, path, form, _status = endpoint
    url = path.format(**ids)
    if method == "GET":
        return test_client.get(url)
    data = {key: value.format(**ids) for key, value in (form or {}).items()}
    return test_client.post(url, data=data)


def test_every_admin_route_is_checked(test_client):
    """A new admin route has to join ADMIN_ENDPOINTS, so its gate is tested."""
    routes = set()
    for rule in test_client.application.url_map.iter_rules():
        if rule.endpoint.startswith("survey.") and rule.rule.startswith("/admin"):
            for method in rule.methods - {"HEAD", "OPTIONS"}:
                routes.add((method, rule.rule))
    checked = {
        (
            method,
            path.replace("{survey_id}", "<int:survey_id>").replace(
                "{question_id}", "<int:question_id>"
            ),
        )
        for method, path, _form, _status in ADMIN_ENDPOINTS
    }
    assert routes == checked


@pytest.mark.parametrize("endpoint", ADMIN_ENDPOINTS, ids=_endpoint_id)
def test_anonymous_is_sent_to_log_in(test_client, endpoint):
    ids = _content(test_client)
    before = _state(test_client)
    response = _request(test_client, endpoint, ids)
    assert response.status_code == 302
    assert "/login" in response.headers["Location"]
    assert _state(test_client) == before


@pytest.mark.parametrize("endpoint", ADMIN_ENDPOINTS, ids=_endpoint_id)
def test_a_plain_account_is_refused(test_client, endpoint):
    ids = _content(test_client)
    _sign_in(test_client, "user")
    before = _state(test_client)
    response = _request(test_client, endpoint, ids)
    assert response.status_code == 403
    assert _state(test_client) == before


@pytest.mark.parametrize("role", ALLOWED_ROLES)
@pytest.mark.parametrize("endpoint", ADMIN_ENDPOINTS, ids=_endpoint_id)
def test_the_panel_roles_get_in(test_client, endpoint, role):
    ids = _content(test_client)
    _sign_in(test_client, role)
    before = _state(test_client)
    response = _request(test_client, endpoint, ids)
    assert response.status_code == endpoint[3]
    if endpoint[0] == "POST":
        assert "/login" not in response.headers.get("Location", "")
        assert _state(test_client) != before


def test_respondents_still_fill_the_form_without_an_account(test_client):
    ids = _content(test_client)
    assert test_client.get("/survey/feedback").status_code == 200
    response = test_client.post(
        "/survey/feedback", data={f"q{ids['question_id']}": "Great"}
    )
    assert response.status_code == 200
    with test_client.application.app_context():
        assert SurveyResponse.query.filter_by(survey_id=ids["survey_id"]).count() == 1


def test_a_plain_account_still_fills_the_form(test_client):
    _content(test_client)
    _sign_in(test_client, "user")
    assert test_client.get("/survey/feedback").status_code == 200


def _sidebar_link_for(test_client, role):
    from flask_login import login_user

    from splent_io.splent_feature_auth.models import User
    from splent_io.splent_feature_survey.hooks import surveys_admin_link

    user_id = _account(test_client, f"sidebar-{role}-survey@example.com", role)
    with test_client.application.test_request_context():
        login_user(db.session.get(User, user_id))
        return surveys_admin_link()


def test_the_sidebar_link_is_hidden_from_a_plain_account(test_client):
    assert _sidebar_link_for(test_client, "user") == ""


@pytest.mark.parametrize("role", ALLOWED_ROLES)
def test_the_sidebar_link_is_shown_to_the_panel_roles(test_client, role):
    assert "/admin/surveys" in _sidebar_link_for(test_client, role)
