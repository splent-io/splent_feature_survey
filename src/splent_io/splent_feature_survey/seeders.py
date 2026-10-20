"""Seeder for splent_feature_survey.

Ships no survey. Which questionnaires a site runs is the product's decision,
and a product that wants one seeds it from its own seeders.py.
"""

from splent_framework.seeders.BaseSeeder import BaseSeeder


class SurveySeeder(BaseSeeder):
    def run(self):
        return None
