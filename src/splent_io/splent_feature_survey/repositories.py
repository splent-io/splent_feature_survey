from __future__ import annotations

from splent_io.splent_feature_survey.models import (
    Survey,
    SurveyAnswer,
    SurveyQuestion,
    SurveyResponse,
)
from splent_framework.db import db
from splent_framework.repositories.BaseRepository import BaseRepository


class SurveyRepository(BaseRepository):
    def __init__(self):
        super().__init__(Survey)

    def all_ordered(self) -> list[Survey]:
        return Survey.query.order_by(Survey.created_at.desc(), Survey.id.desc()).all()

    def get_by_slug(self, slug: str) -> Survey | None:
        return Survey.query.filter_by(slug=slug).first()

    def get_question(self, question_id: int) -> SurveyQuestion | None:
        return db.session.get(SurveyQuestion, question_id)

    def last_question_order(self, survey_id: int) -> int:
        """The highest position among its questions, 0 without any."""
        return (
            db.session.query(db.func.coalesce(db.func.max(SurveyQuestion.order), 0))
            .filter(SurveyQuestion.survey_id == survey_id)
            .scalar()
            or 0
        )

    def count_responses(self, survey_id: int) -> int:
        return SurveyResponse.query.filter_by(survey_id=survey_id).count()

    def answers_of(self, survey_id: int) -> list[SurveyAnswer]:
        return (
            SurveyAnswer.query.join(
                SurveyResponse, SurveyAnswer.response_id == SurveyResponse.id
            )
            .filter(SurveyResponse.survey_id == survey_id)
            .all()
        )
