"""A survey's stored HTML reaches every page cleaned, and the confirms stay data.

The form, its preview and the thank you page printed the introduction and
the thank you text with | safe, so anyone who could edit a survey could put
a script in front of every respondent and in the panel's preview. They now
go through the framework's rich_text filter, which keeps the formatting an
editor writes and drops scripts, event handlers and javascript: links.

The delete buttons in the panel wrote their questions inside their inline
confirm(), so a translation with a quote ended the script's string. The
questions now travel in a data attribute the confirm reads. A translation
is markup to the template, which writes it as it is, so each question goes
through striptags, whose plain text the template then escapes, and a quote
in it no longer ends the attribute.
"""

from html.parser import HTMLParser

import pytest

from splent_framework.db import db
from splent_io.splent_feature_auth.repositories import UserRepository
from splent_io.splent_feature_survey.models import Survey, SurveyQuestion

# Ordinary formatting, then the three ways a stored body could run a script.
# Each hostile part carries a marker the page must not show.
BODY = (
    "<p>Plain <strong>bold</strong> and <em>italic</em> text with "
    '<a href="https://example.org/docs">a link</a>.</p>'
    "<ul><li>One item</li></ul>"
    '<script>document.title = "stored-script"</script>'
    '<img src="/static/photo.png" alt="A photo" '
    "onerror=\"alert('stored-onerror')\">"
    "<a href=\"javascript:alert('stored-js-link')\">A bad link</a>"
)

# What the cleaned body keeps, as the page writes it.
KEPT = (
    "<strong>bold</strong>",
    "<em>italic</em>",
    'href="https://example.org/docs"',
    "<li>One item</li>",
    'src="/static/photo.png"',
    "A bad link",
)

DROPPED = ("stored-script", "stored-onerror", "stored-js-link")

# The questions the delete buttons ask, before translation.
DELETE_SURVEY = "Delete this survey and all its responses?"
REMOVE_QUESTION = "Remove this question?"


class _Forms(HTMLParser):
    """The attributes of every form on a page, decoded as a browser does."""

    def __init__(self):
        super().__init__()
        self.forms = []

    def handle_starttag(self, tag, attrs):
        if tag == "form":
            self.forms.append(dict(attrs))


def _form(html, action):
    parser = _Forms()
    parser.feed(html)
    return next(form for form in parser.forms if form.get("action") == action)


def _assert_cleaned(html):
    for kept in KEPT:
        assert kept in html
    for marker in DROPPED:
        assert marker not in html


def _translated(test_client, text):
    from flask_babel import gettext

    with test_client.application.test_request_context():
        return gettext(text)


@pytest.fixture(autouse=True)
def _own_gate(no_access_policies):
    """The panel's own roles decide, with no access policy."""


def _survey(test_client, slug="feedback", published=True, **texts):
    """A survey with one optional question, and their ids."""
    with test_client.application.app_context():
        survey = Survey(title="Feedback", slug=slug, published=published, **texts)
        db.session.add(survey)
        db.session.commit()
        question = SurveyQuestion(
            survey_id=survey.id,
            prompt="Anything else?",
            type="textarea",
            required=False,
            order=1,
        )
        db.session.add(question)
        db.session.commit()
        return survey.id, question.id


def _sign_in_as_admin(test_client):
    with test_client.application.app_context():
        user = UserRepository().create(
            email="stored-html-survey@example.com",
            password="analytical",
            active=True,
            role="admin",
        )
        user_id = user.id
    with test_client.session_transaction() as session:
        session["_user_id"] = str(user_id)
        session["_fresh"] = True


def test_the_form_cleans_the_stored_introduction(test_client):
    _survey(test_client, intro=BODY)
    response = test_client.get("/survey/feedback")
    assert response.status_code == 200
    _assert_cleaned(response.get_data(as_text=True))


def test_the_preview_of_a_draft_cleans_the_stored_introduction(test_client):
    _survey(test_client, slug="next-edition", published=False, intro=BODY)
    _sign_in_as_admin(test_client)
    response = test_client.get("/survey/next-edition")
    assert response.status_code == 200
    _assert_cleaned(response.get_data(as_text=True))


def test_the_thank_you_page_cleans_the_stored_text(test_client):
    _survey_id, question_id = _survey(test_client, thank_you=BODY)
    response = test_client.post("/survey/feedback", data={f"q{question_id}": "Fine"})
    assert response.status_code == 200
    _assert_cleaned(response.get_data(as_text=True))


def test_the_survey_delete_confirm_reads_its_question_as_data(test_client):
    survey_id, _question_id = _survey(test_client)
    _sign_in_as_admin(test_client)
    response = test_client.get("/admin/surveys")
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    form = _form(html, f"/admin/surveys/{survey_id}/delete")
    # The script is the same in every language, and the question is its text.
    assert "onsubmit" not in form  # the framework's data-confirm asks
    assert form["data-confirm"] == _translated(test_client, DELETE_SURVEY)


def test_the_question_delete_confirm_reads_its_question_as_data(test_client):
    survey_id, question_id = _survey(test_client)
    _sign_in_as_admin(test_client)
    response = test_client.get(f"/admin/surveys/{survey_id}/questions")
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    form = _form(html, f"/admin/questions/{question_id}/delete")
    assert "onsubmit" not in form  # the framework's data-confirm asks
    assert form["data-confirm"] == _translated(test_client, REMOVE_QUESTION)


@pytest.fixture
def quoted_catalog(monkeypatch):
    """A catalog that words both questions with quotes."""
    import flask_babel

    quoted = {
        DELETE_SURVEY: 'Delete the "Feedback" survey? It can\'t be undone.',
        REMOVE_QUESTION: 'Remove the "Anything else?" question?',
    }
    real = flask_babel.get_translations

    class _Quoted:
        def __init__(self, translations):
            self._translations = translations

        def ugettext(self, message):
            return quoted.get(message) or self._translations.ugettext(message)

        def __getattr__(self, name):
            return getattr(self._translations, name)

    monkeypatch.setattr(flask_babel, "get_translations", lambda: _Quoted(real()))
    return quoted


def test_a_quoted_translation_stays_inside_the_survey_delete_confirm(
    test_client, quoted_catalog
):
    survey_id, _question_id = _survey(test_client)
    _sign_in_as_admin(test_client)
    html = test_client.get("/admin/surveys").get_data(as_text=True)
    form = _form(html, f"/admin/surveys/{survey_id}/delete")
    assert form["data-confirm"] == quoted_catalog[DELETE_SURVEY]


def test_a_quoted_translation_stays_inside_the_question_delete_confirm(
    test_client, quoted_catalog
):
    survey_id, question_id = _survey(test_client)
    _sign_in_as_admin(test_client)
    response = test_client.get(f"/admin/surveys/{survey_id}/questions")
    html = response.get_data(as_text=True)
    form = _form(html, f"/admin/questions/{question_id}/delete")
    assert form["data-confirm"] == quoted_catalog[REMOVE_QUESTION]
