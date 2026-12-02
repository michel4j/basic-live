import unittest
from django.conf import settings as django_settings
from django.template import Context, Template
from django.test import SimpleTestCase, override_settings

from basiclive.core.lims.conf import OPTIONAL_APPS, settings as lims_settings




class LimsConfTests(SimpleTestCase):
    def test_default_settings(self):
        self.assertIs(lims_settings.USE_SCHEDULE, True)
        self.assertIs(lims_settings.USE_ACL, True)
        self.assertIs(lims_settings.USE_CRM, True)
        self.assertIs(lims_settings.USE_PUBLICATIONS, True)
        self.assertEqual(lims_settings.MAX_CONTAINER_DEPTH, 2)
        self.assertIs(lims_settings.RESTRICT_DOWNLOADS, False)
        self.assertEqual(lims_settings.LOADER_SELECT_DURATION, 300)
        self.assertEqual(lims_settings.SIMULATED_SESSION_LIFETIME_DAYS, 30)
        self.assertIsNone(lims_settings.PROJECT_PROVIDER)

    def test_override_via_basiclive_lims(self):
        with override_settings(
            BASICLIVE_LIMS={
                "MAX_CONTAINER_DEPTH": 4,
                "DOWNLOAD_PROXY_URL": "https://custom-proxy.example.com",
                "USE_SCHEDULE": False,
                "SIMULATED_SESSION_LIFETIME_DAYS": 14,
            }
        ):
            self.assertEqual(lims_settings.MAX_CONTAINER_DEPTH, 4)
            self.assertEqual(lims_settings.DOWNLOAD_PROXY_URL, "https://custom-proxy.example.com")
            self.assertIs(lims_settings.USE_SCHEDULE, False)
            self.assertEqual(lims_settings.SIMULATED_SESSION_LIFETIME_DAYS, 14)
            # Non-overridden setting keeps default
            self.assertIs(lims_settings.USE_ACL, True)

        # Restores after context exit
        self.assertEqual(lims_settings.MAX_CONTAINER_DEPTH, 2)
        self.assertIs(lims_settings.USE_SCHEDULE, True)
        self.assertEqual(lims_settings.SIMULATED_SESSION_LIFETIME_DAYS, 30)

    def test_configure_injects_defaults(self):
        raw = {
            "INSTALLED_APPS": ["django.contrib.auth"],
            "MIDDLEWARE": ["django.middleware.security.SecurityMiddleware"],
        }
        lims_settings.configure(raw)

        self.assertEqual(raw["AUTH_USER_MODEL"], "lims.User")
        self.assertEqual(
            raw["BASICLIVE_ICON_BACKEND"],
            "basiclive.core.lims.icons.ThemifyBackend",
        )
        for app_name in OPTIONAL_APPS.values():
            self.assertIn(app_name, raw["INSTALLED_APPS"])
        self.assertEqual(
            raw["MIDDLEWARE"][-1],
            "basiclive.core.lims.middleware.ProjectContextMiddleware",
        )
        self.assertEqual(raw["REPORTCRAFT_APPS"], ["lims"])

    def test_configure_respects_user_overrides_and_optional_toggles(self):
        raw = {
            "AUTH_USER_MODEL": "custom.User",
            "BASICLIVE_ICON_BACKEND": "custom.IconBackend",
            "BASICLIVE_LIMS": {
                "USE_ACL": False,
                "USE_CRM": False,
                "USE_PUBLICATIONS": False,
            },
            "INSTALLED_APPS": ["django.contrib.auth"],
            "MIDDLEWARE": [
                "basiclive.core.lims.middleware.ProjectContextMiddleware",
                "django.middleware.security.SecurityMiddleware",
            ],
            "REPORTCRAFT_APPS": ["custom_app", "lims"],
        }
        lims_settings.configure(raw)

        self.assertEqual(raw["AUTH_USER_MODEL"], "custom.User")
        self.assertEqual(raw["BASICLIVE_ICON_BACKEND"], "custom.IconBackend")
        self.assertNotIn("basiclive.core.acl", raw["INSTALLED_APPS"])
        self.assertNotIn("basiclive.core.crm", raw["INSTALLED_APPS"])
        self.assertNotIn("basiclive.core.publications", raw["INSTALLED_APPS"])
        self.assertIn("basiclive.core.schedule", raw["INSTALLED_APPS"])
        self.assertIn("basiclive.core.notebooks", raw["INSTALLED_APPS"])
        # Existing middleware position and REPORTCRAFT_APPS preserved without duplicates
        self.assertEqual(
            raw["MIDDLEWARE"],
            [
                "basiclive.core.lims.middleware.ProjectContextMiddleware",
                "django.middleware.security.SecurityMiddleware",
            ],
        )
        self.assertEqual(raw["REPORTCRAFT_APPS"], ["custom_app", "lims"])

if __name__ == "__main__":
    unittest.main()
