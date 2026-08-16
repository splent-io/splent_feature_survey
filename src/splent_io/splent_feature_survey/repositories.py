from __future__ import annotations

from splent_io.splent_feature_survey.models import Survey
from splent_framework.repositories.BaseRepository import BaseRepository


class SurveyRepository(BaseRepository):
    def __init__(self):
        super().__init__(Survey)

    def all_ordered(self) -> list[Survey]:
        return Survey.query.order_by(Survey.created_at.desc(), Survey.id.desc()).all()

    def get_by_slug(self, slug: str) -> Survey | None:
        return Survey.query.filter_by(slug=slug).first()
