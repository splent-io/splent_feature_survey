from flask_wtf import FlaskForm
from wtforms import SubmitField


class SplentFeatureSurveyForm(FlaskForm):
    submit = SubmitField("Save splent_feature_survey")
