"""Only the panel's accounts run the surveys and read their answers.

The admin screens only asked for a login, so any registered account could
build, change and delete the surveys and read every answer the respondents
sent, and the sidebar offered the link to everyone. The form a respondent
fills at /survey/<slug> stays open to everyone. An unpublished survey
answers 404 to the public, the panel's accounts still preview it there, told
that it is a draft, and nobody can answer it. Another feature can decide for
these screens with an access policy, and the sidebar link and the preview of
a draft follow it. The preview hands the policy the survey's slug, so it
can decide for each survey.
"""

import re

import pytest
from flask import Flask
from flask_login import login_user

from splent_framework.db import db
from splent_framework.decorators.decorators import register_access_policy
from splent_io.splent_feature_auth.models import User
from splent_io.splent_feature_auth.repositories import UserRepository
from splent_io.splent_feature_survey import survey_bp
from splent_io.splent_feature_survey.models import (
    Survey,
    SurveyQuestion,
    SurveyResponse,
)

PACKAGE = "splent_io.splent_feature_survey"

# What every feature's package name starts with. A view from such a package
# other than this one belongs to another feature, such as a refinement.
FEATURES = "splent_io.splent_feature_"


# What each admin POST leaves in the database, given the state before and
# after it (see _state) and the ids _content() created.
def _added(before, after, ids):
    added = [after[i] for i in set(after) - set(before)]
    return len(added) == 1 and added[0]["title"] == "Another"


def _renamed(before, after, ids):
    return after[ids["survey_id"]]["title"] == "Renamed"


def _deleted(before, after, ids):
    return set(before) - set(after) == {ids["survey_id"]}


def _questions(state, ids):
    return state[ids["survey_id"]]["questions"]


def _question_added(before, after, ids):
    old, new = _questions(before, ids), _questions(after, ids)
    added = [new[i] for i in set(new) - set(old)]
    return len(added) == 1 and added[0]["prompt"] == "Anything else?"


def _question_reworded(before, after, ids):
    return _questions(after, ids)[ids["question_id"]]["prompt"] == "Reworded"


def _question_deleted(before, after, ids):
    old, new = _questions(before, ids), _questions(after, ids)
    return set(old) - set(new) == {ids["question_id"]}


def _reordered(before, after, ids):
    questions = _questions(after, ids)
    first, second = questions[ids["question_id"]], questions[ids["other_id"]]
    return first["order"] > second["order"]


# Every admin view, as (method, path, form, what an allowed account gets,
# what it changes). The paths and forms take the ids of the survey and the
# questions _content() creates.
ADMIN_ENDPOINTS = [
    ("GET", "/admin/surveys", None, 200, None),
    ("GET", "/admin/surveys/new", None, 200, None),
    ("POST", "/admin/surveys/new", {"title": "Another"}, 302, _added),
    ("GET", "/admin/surveys/{survey_id}/edit", None, 200, None),
    ("POST", "/admin/surveys/{survey_id}/edit", {"title": "Renamed"}, 302, _renamed),
    ("POST", "/admin/surveys/{survey_id}/delete", {}, 302, _deleted),
    ("GET", "/admin/surveys/{survey_id}/questions", None, 200, None),
    (
        "POST",
        "/admin/surveys/{survey_id}/questions/add",
        {"prompt": "Anything else?", "type": "text"},
        302,
        _question_added,
    ),
    (
        "POST",
        "/admin/questions/{question_id}/edit",
        {"prompt": "Reworded", "type": "text"},
        302,
        _question_reworded,
    ),
    ("POST", "/admin/questions/{question_id}/delete", {}, 302, _question_deleted),
    (
        "POST",
        "/admin/surveys/{survey_id}/questions/reorder",
        {"order": "{other_id},{question_id}"},
        204,
        _reordered,
    ),
    ("GET", "/admin/surveys/{survey_id}/responses", None, 200, None),
]

# Every other rule the blueprint serves, open to everyone, with an address
# that reaches it once _content() has run.
PUBLIC_ROUTES = {
    ("GET", "/survey/<slug>"): "/survey/feedback",
    ("POST", "/survey/<slug>"): "/survey/feedback",
    ("GET", "/survey/<subfolder>/<path:filename>"): "/survey/css/survey.css",
}

ALLOWED_ROLES = ("admin", "staff")

# What the page of an unpublished survey tells the panel's accounts.
DRAFT_NOTICE = (
    "This questionnaire is a draft and is not visible to the public. "
    "It takes no answers until it is published."
)


def _endpoint_id(endpoint):
    method, path, *_rest = endpoint
    return f"{method} {path}"


def _account(test_client, email, role):
    with test_client.application.app_context():
        user = UserRepository().create(
            email=email, password="analytical", active=True, role=role
        )
        return user.id


def _sign_in_as(test_client, user_id):
    with test_client.session_transaction() as session:
        session["_user_id"] = str(user_id)
        session["_fresh"] = True


def _sign_in(test_client, role):
    _sign_in_as(test_client, _account(test_client, f"{role}-survey@example.com", role))


def _sidebar_link(test_client, user_id):
    from splent_io.splent_feature_survey.hooks import surveys_admin_link

    with test_client.application.test_request_context():
        login_user(db.session.get(User, user_id))
        return surveys_admin_link()


@pytest.fixture(autouse=True)
def _own_gate(no_access_policies):
    """Each test checks this feature's own gate, with no access policy.

    The policies other features registered at startup come back when the
    test ends, and a test that registers one does it inside this fixture.
    """


def _content(test_client):
    """A published survey with two questions and an unpublished one.

    Returns the ids the routes and checks take.
    """
    with test_client.application.app_context():
        survey = Survey(title="Feedback", slug="feedback", published=True)
        draft = Survey(title="Next edition", slug="next-edition", published=False)
        db.session.add_all([survey, draft])
        db.session.commit()
        question = SurveyQuestion(
            survey_id=survey.id,
            prompt="Comments",
            type="text",
            required=False,
            order=1,
        )
        other = SurveyQuestion(
            survey_id=survey.id,
            prompt="Suggestions",
            type="text",
            required=False,
            order=2,
        )
        draft_question = SurveyQuestion(
            survey_id=draft.id,
            prompt="Which day suits you?",
            type="text",
            required=False,
            order=1,
        )
        db.session.add_all([question, other, draft_question])
        db.session.commit()
        return {
            "survey_id": survey.id,
            "question_id": question.id,
            "other_id": other.id,
            "draft_id": draft.id,
            "draft_question_id": draft_question.id,
        }


def _state(test_client):
    """Everything the admin views can change, by survey and question id."""
    with test_client.application.app_context():
        db.session.expire_all()
        return {
            s.id: {
                "title": s.title,
                "questions": {
                    q.id: {"prompt": q.prompt, "order": q.order} for q in s.questions
                },
            }
            for s in Survey.query.all()
        }


def _request(test_client, endpoint, ids):
    method, path, form, *_rest = endpoint
    url = path.format(**ids)
    if method == "GET":
        return test_client.get(url)
    data = {key: value.format(**ids) for key, value in (form or {}).items()}
    return test_client.post(url, data=data)


def _served_routes(app):
    """(method, rule) for every rule this feature serves.

    A rule is the feature's when its endpoint is on the feature's blueprint
    or its view lives in the feature's package, so the blueprint's assets
    route, whose view is the framework's, is classified too. A view from
    another feature's package is left out even on this blueprint, because a
    refinement adds routes there through extends.routes and its own suite
    classifies them.
    """
    served = set()
    for rule in app.url_map.iter_rules():
        module = getattr(app.view_functions[rule.endpoint], "__module__", "") or ""
        own_module = module == PACKAGE or module.startswith(PACKAGE + ".")
        on_blueprint = rule.endpoint.startswith(f"{survey_bp.name}.")
        another_feature = module.startswith(FEATURES) and not own_module
        if (on_blueprint or own_module) and not another_feature:
            for method in rule.methods - {"HEAD", "OPTIONS"}:
                served.add((method, rule.rule))
    return served


def test_every_route_is_classified(test_client):
    """A new route of any kind fails here until someone classifies it.

    An admin route joins ADMIN_ENDPOINTS, so its gate is tested. Any other
    route joins PUBLIC_ROUTES, so serving it to everyone is a decision.
    """
    gated = {
        (method, re.sub(r"\{(\w+)\}", r"<int:\1>", path))
        for method, path, *_rest in ADMIN_ENDPOINTS
    }
    assert all(rule.startswith("/admin") for _method, rule in gated)
    assert not any(rule.startswith("/admin") for _method, rule in PUBLIC_ROUTES)
    assert _served_routes(test_client.application) == gated | set(PUBLIC_ROUTES)


def _bare_app():
    """An app with nothing but this blueprint.

    The tests that build one ask for the product's test_app first, so the
    feature's routes are on the blueprint before a second app registers it.
    Registered first, the blueprint would refuse the routes the product
    adds when it starts.
    """
    app = Flask(__name__)
    app.register_blueprint(survey_bp)
    return app


def _add_view(app, rule, endpoint, module):
    """Serve ``rule`` under ``endpoint`` with a view that ``module`` defines."""

    def view():
        return ""

    view.__module__ = module
    app.add_url_rule(rule, endpoint, view)


@pytest.mark.usefixtures("test_app")
def test_a_route_a_refinement_adds_is_left_to_its_own_suite():
    """A view of another feature's package on this blueprint is left out.

    Its endpoint is the blueprint's, and its package name starts the same
    way as this one, as a refinement's often does, so neither makes it this
    feature's. The feature's own routes stay in.
    """
    app = _bare_app()
    _add_view(
        app, "/survey-refined", f"{survey_bp.name}.refined", PACKAGE + "_refined.routes"
    )
    served = _served_routes(app)
    assert ("GET", "/survey-refined") not in served
    assert ("GET", "/survey/<slug>") in served


@pytest.mark.usefixtures("test_app")
def test_a_rule_counts_for_its_blueprint_or_for_its_package():
    """The other views on this blueprint and this package's views count.

    The blueprint's assets route serves this feature's files although its
    view is the framework's, and so would any view on the blueprint that no
    other feature brings. A view of this package registered under another
    blueprint's endpoint is still this feature's.
    """
    app = _bare_app()
    _add_view(
        app, "/survey-shared", f"{survey_bp.name}.shared", "splent_framework.views"
    )
    _add_view(app, "/survey-elsewhere", "elsewhere.view", PACKAGE + ".routes")
    served = _served_routes(app)
    assert ("GET", f"/{survey_bp.name}/<subfolder>/<path:filename>") in served
    assert ("GET", "/survey-shared") in served
    assert ("GET", "/survey-elsewhere") in served


@pytest.mark.parametrize("route", sorted(PUBLIC_ROUTES), ids=" ".join)
def test_the_public_routes_open_without_an_account(test_client, route):
    _content(test_client)
    method, _rule = route
    response = test_client.open(PUBLIC_ROUTES[route], method=method)
    assert response.status_code == 200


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
    _method, _path, _form, status, change = endpoint
    ids = _content(test_client)
    _sign_in(test_client, role)
    before = _state(test_client)
    response = _request(test_client, endpoint, ids)
    assert response.status_code == status
    after = _state(test_client)
    if change is None:
        assert after == before
    else:
        assert "/login" not in response.headers.get("Location", "")
        assert change(before, after, ids)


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


def _draft_notice(test_client):
    """The draft notice in the language the product answers in."""
    from flask_babel import gettext

    with test_client.application.test_request_context():
        return gettext(DRAFT_NOTICE)


@pytest.mark.parametrize("role", [None, "user"])
def test_an_unpublished_survey_is_hidden_from_the_public(test_client, role):
    _content(test_client)
    if role:
        _sign_in(test_client, role)
    response = test_client.get("/survey/next-edition")
    assert response.status_code == 404
    assert b"Which day suits you?" not in response.data


@pytest.mark.parametrize("role", ALLOWED_ROLES)
def test_the_panel_roles_preview_an_unpublished_survey(test_client, role):
    _content(test_client)
    _sign_in(test_client, role)
    notice = _draft_notice(test_client)
    response = test_client.get("/survey/next-edition")
    assert response.status_code == 200
    page = response.get_data(as_text=True)
    assert "Which day suits you?" in page
    assert notice in page
    # Drawn as it will be, but it cannot be sent.
    assert re.search(r'<button[^>]*type="submit"[^>]*\bdisabled\b', page)
    published = test_client.get("/survey/feedback").get_data(as_text=True)
    assert notice not in published
    assert not re.search(r'<button[^>]*type="submit"[^>]*\bdisabled\b', published)


@pytest.mark.parametrize("role", [None, "user", *ALLOWED_ROLES])
def test_nobody_answers_an_unpublished_survey(test_client, role):
    ids = _content(test_client)
    if role:
        _sign_in(test_client, role)
    response = test_client.post(
        "/survey/next-edition", data={f"q{ids['draft_question_id']}": "Friday"}
    )
    assert response.status_code == 404
    with test_client.application.app_context():
        assert SurveyResponse.query.filter_by(survey_id=ids["draft_id"]).count() == 0


def _sidebar_link_for(test_client, role):
    user_id = _account(test_client, f"sidebar-{role}-survey@example.com", role)
    return _sidebar_link(test_client, user_id)


def test_the_sidebar_link_is_hidden_from_a_plain_account(test_client):
    assert _sidebar_link_for(test_client, "user") == ""


@pytest.mark.parametrize("role", ALLOWED_ROLES)
def test_the_sidebar_link_is_shown_to_the_panel_roles(test_client, role):
    assert "/admin/surveys" in _sidebar_link_for(test_client, role)


def test_an_access_policy_decides_for_the_screens_the_link_and_the_preview(
    test_client, no_access_policies
):
    _content(test_client)
    notice = _draft_notice(test_client)
    editor_id = _account(test_client, "editor-survey@example.com", "user")
    staff_id = _account(test_client, "staff-kept-out-survey@example.com", "staff")

    def survey_runners(user, endpoint, view_args):
        if user.id == editor_id:
            return True
        if user.id == staff_id:
            return False
        return None

    register_access_policy("survey.admin", survey_runners)

    # A plain account the policy lets in opens the screen, sees the link and
    # previews a draft.
    assert "/admin/surveys" in _sidebar_link(test_client, editor_id)
    _sign_in_as(test_client, editor_id)
    assert test_client.get("/admin/surveys").status_code == 200
    preview = test_client.get("/survey/next-edition")
    assert preview.status_code == 200
    assert notice in preview.get_data(as_text=True)

    # A staff account the policy refuses gets 403, no link and no preview.
    assert _sidebar_link(test_client, staff_id) == ""
    _sign_in_as(test_client, staff_id)
    assert test_client.get("/admin/surveys").status_code == 403
    assert test_client.get("/survey/next-edition").status_code == 404


def test_an_access_policy_decides_the_preview_of_each_draft_by_its_slug(
    test_client, no_access_policies
):
    """The preview hands the policy the slug, so it can open one draft only."""
    _content(test_client)
    with test_client.application.app_context():
        db.session.add(Survey(title="Kept back", slug="kept-back", published=False))
        db.session.commit()
    editor_id = _account(test_client, "one-draft-survey@example.com", "user")
    slugs_asked = set()

    def one_draft(user, endpoint, view_args):
        if endpoint == "survey.admin_index" and "slug" in view_args:
            slugs_asked.add(view_args["slug"])
        return user.id == editor_id and view_args.get("slug") == "next-edition"

    register_access_policy("survey.admin", one_draft)
    _sign_in_as(test_client, editor_id)
    assert test_client.get("/survey/next-edition").status_code == 200
    assert test_client.get("/survey/kept-back").status_code == 404
    assert slugs_asked == {"next-edition", "kept-back"}
