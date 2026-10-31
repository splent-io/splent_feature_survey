from flask import abort, flash, redirect, render_template, request, url_for
from flask_babel import gettext as _

from splent_io.splent_feature_survey import survey_bp
from splent_io.splent_feature_survey.models import (
    QUESTION_TYPES,
    Survey,
    SurveyQuestion,
)
from splent_framework.decorators.decorators import has_role, role_required
from splent_framework.roles import PANEL_ROLES
from splent_framework.services.service_locator import service_proxy
from splent_framework.utils.form_helpers import form_int


survey_service = service_proxy("SurveyService")


# =====================================================================
# PUBLIC
# =====================================================================
@survey_bp.route("/survey/<slug>", methods=["GET", "POST"])
def fill(slug):
    survey = survey_service.get_by_slug(slug)
    if survey is None:
        abort(404)
    if not survey.published:
        return _preview(survey)
    open_ = survey_service.is_open(survey)

    if request.method == "POST":
        if not open_:
            abort(404)
        response, errors = survey_service.submit(survey, request.form)
        if errors:
            flash(_("Please answer every required question."), "danger")
            return render_template(
                "survey/fill.html",
                survey=survey,
                sections=survey_service.sections(survey),
                errors=set(errors),
                values=request.form,
            )
        return render_template("survey/done.html", survey=survey)

    return render_template(
        "survey/fill.html",
        survey=survey,
        sections=survey_service.sections(survey),
        errors=set(),
        values={},
        closed=not open_,
    )


def _preview(survey):
    """An unpublished survey, for the accounts that run the surveys to check it.

    They are the accounts the admin screens let in, and asking with the admin
    endpoint makes the preview follow an access policy another feature
    registers for those screens. The survey's slug goes in view_args, so that
    policy can decide for each survey. Everyone else gets 404, as for a
    survey that does not exist, and nobody answers it before it is
    published. A POST gets 404 too, and the form is drawn with its submit
    button disabled. The notice is flashed for the shell to show, so it
    stays when a refinement overrides the template.
    """
    if request.method == "POST" or not has_role(
        *PANEL_ROLES, endpoint="survey.admin_index", view_args={"slug": survey.slug}
    ):
        abort(404)
    flash(
        _(
            "This questionnaire is a draft and is not visible to the public. "
            "It takes no answers until it is published."
        ),
        "warning",
    )
    return render_template(
        "survey/fill.html",
        survey=survey,
        sections=survey_service.sections(survey),
        errors=set(),
        values={},
        preview=True,
    )


# =====================================================================
# ADMIN
# =====================================================================
def _survey_or_404(survey_id):
    survey = Survey.query.get(survey_id)
    if survey is None:
        abort(404)
    return survey


def _settings_from_form(form):
    from datetime import datetime

    closes = (form.get("closes_at") or "").strip()
    closes_at = None
    if closes:
        for fmt in ("%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
            try:
                closes_at = datetime.strptime(closes, fmt)
                break
            except ValueError:
                continue
    return {
        "title": (form.get("title") or "").strip(),
        "intro": (form.get("intro") or "").strip(),
        "thank_you": (form.get("thank_you") or "").strip(),
        "published": bool(form.get("published")),
        "closes_at": closes_at,
    }


@survey_bp.route("/admin/surveys", methods=["GET"])
@role_required(*PANEL_ROLES)
def admin_index():
    surveys = survey_service.all_ordered()
    counts = {s.id: survey_service.response_count(s) for s in surveys}
    return render_template("survey/admin/list.html", surveys=surveys, counts=counts)


@survey_bp.route("/admin/surveys/new", methods=["GET", "POST"])
@role_required(*PANEL_ROLES)
def admin_new():
    if request.method == "POST":
        data = _settings_from_form(request.form)
        if not data["title"]:
            flash(_("A title is required."), "danger")
            return redirect(url_for("survey.admin_new"))
        from splent_framework.db import db

        survey = Survey(slug=survey_service.unique_slug(data["title"]), **data)
        db.session.add(survey)
        db.session.commit()
        flash(_("Survey created. Now add its questions."), "success")
        return redirect(url_for("survey.admin_questions", survey_id=survey.id))
    return render_template("survey/admin/form.html", survey=None)


@survey_bp.route("/admin/surveys/<int:survey_id>/edit", methods=["GET", "POST"])
@role_required(*PANEL_ROLES)
def admin_edit(survey_id):
    survey = _survey_or_404(survey_id)
    if request.method == "POST":
        from splent_framework.db import db

        data = _settings_from_form(request.form)
        if not data["title"]:
            flash(_("A title is required."), "danger")
            return redirect(url_for("survey.admin_edit", survey_id=survey_id))
        for k, v in data.items():
            setattr(survey, k, v)
        db.session.commit()
        flash(_("Survey saved."), "success")
        return redirect(url_for("survey.admin_edit", survey_id=survey_id))
    return render_template("survey/admin/form.html", survey=survey)


@survey_bp.route("/admin/surveys/<int:survey_id>/delete", methods=["POST"])
@role_required(*PANEL_ROLES)
def admin_delete(survey_id):
    from splent_framework.db import db

    survey = _survey_or_404(survey_id)
    db.session.delete(survey)
    db.session.commit()
    flash(_("Survey removed."), "success")
    return redirect(url_for("survey.admin_index"))


# ── Question builder ─────────────────────────────────────────────────────
def _question_from_form(form):
    qtype = (form.get("type") or "scale").strip()
    if qtype not in QUESTION_TYPES:
        qtype = "scale"
    options = {}
    if qtype == "scale":
        options = {
            "min": form_int(form, "min", 0),
            "max": form_int(form, "max", 5),
            "min_label": (form.get("min_label") or "").strip(),
            "max_label": (form.get("max_label") or "").strip(),
        }
    elif qtype in ("single", "multiple"):
        choices = [
            c.strip() for c in (form.get("choices") or "").splitlines() if c.strip()
        ]
        options = {"choices": choices}
    return {
        "section": (form.get("section") or "").strip(),
        "prompt": (form.get("prompt") or "").strip(),
        "help": (form.get("help") or "").strip(),
        "type": qtype,
        "required": bool(form.get("required")),
        "options": options,
    }


@survey_bp.route("/admin/surveys/<int:survey_id>/questions", methods=["GET"])
@role_required(*PANEL_ROLES)
def admin_questions(survey_id):
    survey = _survey_or_404(survey_id)
    return render_template(
        "survey/admin/questions.html", survey=survey, types=QUESTION_TYPES
    )


@survey_bp.route("/admin/surveys/<int:survey_id>/questions/add", methods=["POST"])
@role_required(*PANEL_ROLES)
def admin_question_add(survey_id):
    survey = _survey_or_404(survey_id)
    data = _question_from_form(request.form)
    if not data["prompt"]:
        flash(_("The question text is required."), "danger")
    else:
        survey_service.add_question(survey, **data)
        flash(_("Question added."), "success")
    return redirect(url_for("survey.admin_questions", survey_id=survey_id))


@survey_bp.route("/admin/questions/<int:question_id>/edit", methods=["POST"])
@role_required(*PANEL_ROLES)
def admin_question_edit(question_id):
    q = SurveyQuestion.query.get_or_404(question_id)
    data = _question_from_form(request.form)
    if data["prompt"]:
        survey_service.update_question(q, **data)
        flash(_("Question saved."), "success")
    return redirect(url_for("survey.admin_questions", survey_id=q.survey_id))


@survey_bp.route("/admin/questions/<int:question_id>/delete", methods=["POST"])
@role_required(*PANEL_ROLES)
def admin_question_delete(question_id):
    q = SurveyQuestion.query.get_or_404(question_id)
    sid = q.survey_id
    survey_service.delete_question(q)
    flash(_("Question removed."), "success")
    return redirect(url_for("survey.admin_questions", survey_id=sid))


@survey_bp.route("/admin/surveys/<int:survey_id>/questions/reorder", methods=["POST"])
@role_required(*PANEL_ROLES)
def admin_questions_reorder(survey_id):
    survey = _survey_or_404(survey_id)
    order = request.form.get("order", "")
    ids = [x for x in order.split(",") if x.strip().isdigit()]
    if ids:
        survey_service.reorder_questions(survey, ids)
    return ("", 204)


@survey_bp.route("/admin/surveys/<int:survey_id>/responses", methods=["GET"])
@role_required(*PANEL_ROLES)
def admin_responses(survey_id):
    survey = _survey_or_404(survey_id)
    return render_template(
        "survey/admin/responses.html",
        survey=survey,
        results=survey_service.results(survey),
        total=survey_service.response_count(survey),
    )
