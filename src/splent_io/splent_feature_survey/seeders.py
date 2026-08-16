"""Seeder for splent_feature_survey.

Ships no survey: which questionnaires a site runs is the product's decision,
declared in its own seeders.py. See innosoft_app for the InnoSoft Days
feedback questionnaire.
"""

from splent_framework.seeders.BaseSeeder import BaseSeeder


class SurveySeeder(BaseSeeder):
    def run(self):
        return None
