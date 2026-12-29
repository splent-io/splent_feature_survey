"""Each question names its controls, and keeps the answer after an error."""

from splent_framework.db import db
from splent_io.splent_feature_survey.models import Survey, SurveyQuestion


def _survey(app, *questions):
    with app.app_context():
        survey = Survey(title="S", slug="s", published=True)
        db.session.add(survey)
        db.session.flush()
        rows = [
            SurveyQuestion(survey_id=survey.id, order=order, **question)
            for order, question in enumerate(questions)
        ]
        db.session.add_all(rows)
        db.session.commit()
        return [row.id for row in rows]


def test_a_choice_is_a_group_named_by_its_question(test_client):
    (one, many, text) = _survey(
        test_client.application,
        dict(prompt="One", type="single", options={"choices": ["a", "b"]}),
        dict(prompt="Many", type="multiple", options={"choices": ["c", "d"]}),
        dict(prompt="Text", type="textarea", required=False, help="Be brief"),
    )

    html = test_client.get("/survey/s").get_data(as_text=True)

    assert f'role="radiogroup" aria-labelledby="q{one}-label"' in html
    assert f'role="group" aria-labelledby="q{many}-label"' in html
    assert f'for="q{one}"' not in html
    assert f'<label class="survey-q__label" for="q{text}">Text</label>' in html
    assert f'aria-describedby="q{text}-help"' in html


def test_an_error_is_tied_to_its_question_and_the_answers_stay(test_client):
    (needed, one, many) = _survey(
        test_client.application,
        dict(prompt="Needed", type="textarea", required=True),
        dict(
            prompt="One", type="single", required=False, options={"choices": ["a", "b"]}
        ),
        dict(
            prompt="Many",
            type="multiple",
            required=False,
            options={"choices": ["c", "d", "e"]},
        ),
    )

    html = test_client.post(
        "/survey/s", data={f"q{one}": "b", f"q{many}": ["c", "e"]}
    ).get_data(as_text=True)

    assert f'aria-describedby="q{needed}-error"' in html
    assert f'id="q{needed}-error"' in html
    assert 'aria-invalid="true"' in html
    checked = [
        value
        for value in "abcde"
        if "checked" in html.split(f'value="{value}"')[1].split(">")[0]
    ]
    assert checked == ["b", "c", "e"]
