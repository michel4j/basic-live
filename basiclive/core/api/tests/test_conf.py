from datetime import timedelta
import unittest
from django.test import SimpleTestCase, override_settings

from basiclive.core.api.conf import settings as api_settings
from basiclive.core.api.views import get_hours_per_shift as api_get_hours_per_shift
from basiclive.core.lims.conf import settings as lims_settings


class ApiConfTests(SimpleTestCase):
    def test_default_settings(self):
        self.assertEqual(api_settings.AUTH_HEADER_NAME, "HTTP_X_ACCESS_TOKEN")
        self.assertEqual(api_settings.ACCESS_TOKEN_LIFETIME, timedelta(days=7))
        self.assertEqual(api_settings.REFRESH_TOKEN_LIFETIME, timedelta(days=365))

    def test_configure_injects_defaults_and_positions_middleware(self):
        raw = {
            "INSTALLED_APPS": ["basiclive.core.lims", "basiclive.core.api"],
            "MIDDLEWARE": [
                "django.middleware.security.SecurityMiddleware",
                "basiclive.core.lims.middleware.ProjectContextMiddleware",
            ],
        }
        api_settings.configure(raw)

        self.assertIn("rest_framework", raw["INSTALLED_APPS"])
        self.assertEqual(
            raw["MIDDLEWARE"],
            [
                "django.middleware.security.SecurityMiddleware",
                "basiclive.core.api.middleware.APIAuthenticationMiddleware",
                "basiclive.core.lims.middleware.ProjectContextMiddleware",
            ],
        )
        self.assertEqual(
            raw["REST_FRAMEWORK"],
            {
                "DEFAULT_AUTHENTICATION_CLASSES": (
                    "rest_framework_simplejwt.authentication.JWTAuthentication",
                ),
            },
        )
        self.assertEqual(
            raw["SIMPLE_JWT"],
            {
                "AUTH_HEADER_NAME": "HTTP_X_ACCESS_TOKEN",
                "ACCESS_TOKEN_LIFETIME": timedelta(days=7),
                "REFRESH_TOKEN_LIFETIME": timedelta(days=365),
            },
        )

    def test_configure_appends_middleware_when_anchor_absent(self):
        raw = {
            "MIDDLEWARE": ["django.middleware.security.SecurityMiddleware"],
        }
        api_settings.configure(raw)

        self.assertEqual(
            raw["MIDDLEWARE"],
            [
                "django.middleware.security.SecurityMiddleware",
                "basiclive.core.api.middleware.APIAuthenticationMiddleware",
            ],
        )

    def test_configure_basiclive_api_feeds_simple_jwt_and_raw_overrides_win(self):
        raw = {
            "BASICLIVE_API": {
                "AUTH_HEADER_NAME": "HTTP_AUTHORIZATION",
                "ACCESS_TOKEN_LIFETIME": timedelta(hours=1),
                "REFRESH_TOKEN_LIFETIME": timedelta(days=30),
            },
            "SIMPLE_JWT": {
                "ACCESS_TOKEN_LIFETIME": timedelta(minutes=15),
            },
            "REST_FRAMEWORK": {
                "DEFAULT_AUTHENTICATION_CLASSES": ("custom.Auth",),
                "DEFAULT_THROTTLE_RATES": {"user": "100/day"},
            },
        }
        api_settings.configure(raw)

        self.assertEqual(raw["SIMPLE_JWT"]["AUTH_HEADER_NAME"], "HTTP_AUTHORIZATION")
        # Explicit raw SIMPLE_JWT override wins over BASICLIVE_API
        self.assertEqual(raw["SIMPLE_JWT"]["ACCESS_TOKEN_LIFETIME"], timedelta(minutes=15))
        self.assertEqual(raw["SIMPLE_JWT"]["REFRESH_TOKEN_LIFETIME"], timedelta(days=30))
        self.assertEqual(
            raw["REST_FRAMEWORK"]["DEFAULT_AUTHENTICATION_CLASSES"],
            ("custom.Auth",),
        )
        self.assertEqual(raw["REST_FRAMEWORK"]["DEFAULT_THROTTLE_RATES"], {"user": "100/day"})

    def test_cross_app_resolution_in_api_views(self):
        self.assertEqual(api_get_hours_per_shift(), 8)
        with override_settings(BASICLIVE_SCHEDULE={"HOURS_PER_SHIFT": 6}):
            self.assertEqual(api_get_hours_per_shift(), 6)
        self.assertEqual(api_get_hours_per_shift(), 8)

        # Cross-app lims settings used in api views
        self.assertIs(lims_settings.USE_SCHEDULE, True)
        self.assertEqual(lims_settings.MAX_CONTAINER_DEPTH, 2)
        with override_settings(
            BASICLIVE_LIMS={
                "MAX_CONTAINER_DEPTH": 4,
                "DOWNLOAD_PROXY_URL": "http://proxy.example.com",
            }
        ):
            self.assertEqual(lims_settings.MAX_CONTAINER_DEPTH, 4)
            self.assertEqual(lims_settings.DOWNLOAD_PROXY_URL, "http://proxy.example.com")
