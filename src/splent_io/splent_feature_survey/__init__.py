from splent_framework.blueprints.base_blueprint import create_blueprint
from splent_framework.services.service_locator import register_service

from splent_io.splent_feature_survey.services import SurveyService

survey_bp = create_blueprint(__name__)


def init_feature(app):
    from splent_framework.assets.asset_registry import register_asset

    register_service(app, "SurveyService", SurveyService)
    register_asset(
        "css", "survey.assets", order=100, subfolder="css", filename="survey.css"
    )


def inject_context_vars(app):
    return {}
