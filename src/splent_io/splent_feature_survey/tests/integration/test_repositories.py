"""Integration test: question CRUD and response storage against the DB."""

from splent_framework.db import db
from splent_io.splent_feature_survey.models import Survey
from splent_io.splent_feature_survey.services import SurveyService


def test_question_builder_and_submit(test_client):
    with test_client.application.app_context():
        svc = SurveyService()
        s = Survey(title="Q", slug="q", published=True)
        db.session.add(s)
        db.session.commit()
        q = svc.add_question(
            s,
            prompt="Pick one",
            type="single",
            required=True,
            options={"choices": ["A", "B"]},
        )
        assert q.order == 1 and len(s.questions) == 1
        svc.update_question(q, prompt="Pick a letter")
        assert svc.get_by_slug("q").questions[0].prompt == "Pick a letter"

        class Form(dict):
            def get(self, k, d=None):
                return dict.get(self, k, d)

            def getlist(self, k):
                return [self[k]] if k in self else []

        resp, errors = svc.submit(s, Form({f"q{q.id}": "A"}))
        assert not errors and resp is not None
        assert svc.response_count(s) == 1
        svc.delete_question(q)
        assert len(svc.get_by_slug("q").questions) == 0
