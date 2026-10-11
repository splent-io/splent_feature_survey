"""Unit tests for survey grouping and aggregation helpers (no DB)."""

from types import SimpleNamespace

from splent_io.splent_feature_survey.services import SurveyService, _isnum, _loads


def _q(qid, type="scale", section="", **o):
    return SimpleNamespace(id=qid, type=type, section=section, options=o, required=True)


def test_sections_preserve_order_and_group():
    svc = SurveyService.__new__(SurveyService)
    survey = SimpleNamespace(
        questions=[_q(1, section="A"), _q(2, section="A"), _q(3, section="B")]
    )
    secs = SurveyService.sections(survey)
    assert [s[0] for s in secs] == ["A", "B"]
    assert [q.id for q in secs[0][1]] == [1, 2]


def test_isnum_and_loads():
    assert _isnum("3") and _isnum("2.5") and not _isnum("x")
    assert _loads('["a", "b"]') == ["a", "b"]
    assert _loads("plain") == ["plain"]
    assert _loads("") == []
