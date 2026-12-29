from __future__ import annotations

import json
import re

from flask_babel import gettext as _

from splent_framework.dates import utcnow
from splent_framework.content import unique_slug
from splent_framework.db import db
from splent_framework.services.BaseService import BaseService

from splent_io.splent_feature_survey.models import (
    Survey,
    SurveyAnswer,
    SurveyQuestion,
    SurveyResponse,
)
from splent_io.splent_feature_survey.repositories import SurveyRepository


class SurveyService(BaseService):
    def __init__(self):
        super().__init__(SurveyRepository())

    # ── Queries ─────────────────────────────────────────────────────────
    def all_ordered(self):
        return self.repository.all_ordered()

    def get_by_slug(self, slug: str):
        return self.repository.get_by_slug(slug)

    def is_open(self, survey) -> bool:
        if survey is None or not survey.published:
            return False
        return not (survey.closes_at and survey.closes_at < utcnow())

    def unique_slug(self, title: str, exclude_id=None) -> str:
        return unique_slug(Survey, title, exclude_id, fallback="survey")

    # ── Grouping for rendering ──────────────────────────────────────────
    @staticmethod
    def sections(survey):
        """Questions grouped by their section heading, in order. Returns a
        list of ``(section_or_None, [questions])`` preserving first-seen
        order."""
        out = []
        index = {}
        for q in survey.questions:
            key = q.section or ""
            if key not in index:
                index[key] = []
                out.append((key or None, index[key]))
            index[key].append(q)
        return out

    # ── Responses ───────────────────────────────────────────────────────
    def submit(self, survey, form) -> tuple[SurveyResponse | None, list[str]]:
        """Validate a submitted form and store a response. Returns
        (response, errors); on any error nothing is written."""
        errors = []
        collected = {}
        for q in survey.questions:
            field = f"q{q.id}"
            if q.type == "multiple":
                vals = [v for v in form.getlist(field) if v]
                if (q.required and not vals) or not set(vals) <= set(_offered(q)):
                    errors.append(str(q.id))
                collected[q.id] = json.dumps(vals, ensure_ascii=False)
            else:
                val = (form.get(field) or "").strip()
                if q.required and not val:
                    errors.append(str(q.id))
                if (
                    val
                    and q.type == "email"
                    and not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", val)
                ):
                    errors.append(str(q.id))
                offered = _offered(q)
                if val and offered is not None and val not in offered:
                    errors.append(str(q.id))
                collected[q.id] = val
        if errors:
            return None, errors
        response = SurveyResponse(survey_id=survey.id)
        db.session.add(response)
        db.session.flush()
        for qid, value in collected.items():
            db.session.add(
                SurveyAnswer(response_id=response.id, question_id=qid, value=value)
            )
        db.session.commit()
        return response, []

    def response_count(self, survey) -> int:
        return SurveyResponse.query.filter_by(survey_id=survey.id).count()

    def results(self, survey):
        """Aggregate answers for the admin: per question, either the option
        counts (+ average for a scale) or the list of text answers."""
        answers = (
            SurveyAnswer.query.join(
                SurveyResponse, SurveyAnswer.response_id == SurveyResponse.id
            )
            .filter(SurveyResponse.survey_id == survey.id)
            .all()
        )
        by_q = {}
        for a in answers:
            by_q.setdefault(a.question_id, []).append(a.value)
        out = []
        for q in survey.questions:
            vals = by_q.get(q.id, [])
            entry = {"question": q, "n": len(vals)}
            if q.type in ("single", "yesno"):
                counts = {}
                for v in vals:
                    counts[v] = counts.get(v, 0) + 1
                entry["counts"] = counts
            elif q.type == "multiple":
                counts = {}
                for v in vals:
                    for item in _loads(v):
                        counts[item] = counts.get(item, 0) + 1
                entry["counts"] = counts
            elif q.type == "scale":
                nums = [float(v) for v in vals if _isnum(v)]
                entry["average"] = round(sum(nums) / len(nums), 2) if nums else None
                counts = {}
                for v in vals:
                    counts[v] = counts.get(v, 0) + 1
                entry["counts"] = counts
            else:  # text / textarea / email
                entry["texts"] = [v for v in vals if v]
            out.append(entry)
        return out

    # ── Question CRUD ───────────────────────────────────────────────────
    def add_question(self, survey, **data) -> SurveyQuestion:
        order = (
            db.session.query(db.func.coalesce(db.func.max(SurveyQuestion.order), 0))
            .filter(SurveyQuestion.survey_id == survey.id)
            .scalar()
            or 0
        )
        q = SurveyQuestion(survey_id=survey.id, order=order + 1, **data)
        db.session.add(q)
        db.session.commit()
        return q

    def update_question(self, question, **data) -> SurveyQuestion:
        for k, v in data.items():
            setattr(question, k, v)
        db.session.commit()
        return question

    def delete_question(self, question) -> None:
        db.session.delete(question)
        db.session.commit()

    def reorder_questions(self, survey, ids_in_order) -> None:
        by_id = {q.id: q for q in survey.questions}
        for i, qid in enumerate(ids_in_order):
            q = by_id.get(int(qid))
            if q is not None:
                q.order = i
        db.session.commit()


def _offered(question) -> list[str] | None:
    """The answers the form offers for ``question``, None when it is free
    text. Anything else did not come from the form."""
    options = question.options or {}
    if question.type == "scale":
        low, high = options.get("min", 0), options.get("max", 5)
        return [str(n) for n in range(int(low), int(high) + 1)]
    if question.type in ("single", "multiple"):
        return list(options.get("choices") or [])
    if question.type == "yesno":
        return [_("Yes"), _("No")]
    return None


def _loads(v):
    try:
        out = json.loads(v)
        return out if isinstance(out, list) else [v]
    except Exception:
        return [v] if v else []


def _isnum(v):
    try:
        float(v)
        return True
    except (TypeError, ValueError):
        return False
