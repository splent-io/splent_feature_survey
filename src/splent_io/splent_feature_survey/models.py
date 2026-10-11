from datetime import datetime

from splent_framework.db import db

# Question types the builder offers. "scale" is a Likert-style rating between
# two bounds (default 0-5, the InnoSoft questionnaire's); the choice types read
# their options from the JSON `options` column.
QUESTION_TYPES = ("scale", "text", "textarea", "single", "multiple", "yesno", "email")


class Survey(db.Model):
    """A questionnaire: an ordered set of questions with stored responses.

    The analogue of a WordPress form (Forminator/Contact Form 7) but native:
    editors build it in the admin, visitors fill it at /survey/<slug>, and the
    answers are read back in the admin with a simple aggregation.
    """

    __tablename__ = "survey"

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(255), nullable=False)
    slug = db.Column(db.String(255), nullable=False, unique=True, index=True)
    intro = db.Column(db.Text, default="")  # shown above the questions
    thank_you = db.Column(db.Text, default="")  # shown after submitting
    published = db.Column(db.Boolean, default=True)
    # After this moment the form is read-only ("closed"). Empty = always open
    # while published.
    closes_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    questions = db.relationship(
        "SurveyQuestion",
        backref="survey",
        cascade="all, delete-orphan",
        order_by="SurveyQuestion.order",
        lazy="selectin",
    )

    def __repr__(self):
        return f"Survey<{self.slug}>"


class SurveyQuestion(db.Model):
    __tablename__ = "survey_question"

    id = db.Column(db.Integer, primary_key=True)
    survey_id = db.Column(
        db.Integer,
        db.ForeignKey("survey.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    section = db.Column(db.String(255), default="")  # optional group heading
    prompt = db.Column(db.Text, nullable=False)
    help = db.Column(db.String(512), default="")
    type = db.Column(db.String(32), default="scale")
    required = db.Column(db.Boolean, default=True)
    # For scale: {"min": 0, "max": 5, "min_label": "", "max_label": ""}.
    # For single/multiple: {"choices": ["A", "B", ...]}.
    options = db.Column(db.JSON, default=dict)
    order = db.Column(db.Integer, default=0, index=True)

    def __repr__(self):
        return f"SurveyQuestion<{self.id}:{self.type}>"


class SurveyResponse(db.Model):
    __tablename__ = "survey_response"

    id = db.Column(db.Integer, primary_key=True)
    survey_id = db.Column(
        db.Integer,
        db.ForeignKey("survey.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    submitted_at = db.Column(db.DateTime, default=datetime.utcnow, index=True)

    answers = db.relationship(
        "SurveyAnswer",
        backref="response",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    def __repr__(self):
        return f"SurveyResponse<{self.id}>"


class SurveyAnswer(db.Model):
    __tablename__ = "survey_answer"

    id = db.Column(db.Integer, primary_key=True)
    response_id = db.Column(
        db.Integer,
        db.ForeignKey("survey_response.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    question_id = db.Column(
        db.Integer,
        db.ForeignKey("survey_question.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    # Text for single-value answers; a JSON-encoded list for "multiple".
    value = db.Column(db.Text, default="")

    def __repr__(self):
        return f"SurveyAnswer<r{self.response_id} q{self.question_id}>"
