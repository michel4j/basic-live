import unittest

from django.test import SimpleTestCase, override_settings

from basiclive.auth.cas.conf import settings as cas_settings


class CasConfTests(SimpleTestCase):
    def test_default_settings(self):
        self.assertEqual(cas_settings.SERVER_URL, "https://cas-test.clsi.ca/")
        self.assertEqual(cas_settings.VERSION, 3)
        self.assertEqual(cas_settings.SERVICE_DESCRIPTION, "LIVE")
        self.assertIs(cas_settings.LOGOUT_COMPLETELY, True)
        self.assertIs(cas_settings.VERIFY_SSL_CERTIFICATE, True)
        self.assertIs(cas_settings.CREATE_USER, True)
        self.assertEqual(cas_settings.REDIRECT_URL, "/")
        self.assertEqual(cas_settings.ADMIN_PREFIX, "/admin/")
        self.assertIs(cas_settings.ADMIN_REDIRECT, True)
        self.assertIs(cas_settings.CHECK_NEXT, True)
        self.assertIs(cas_settings.STORE_NEXT, True)
        self.assertIs(cas_settings.FORCE_SSL_SERVICE, False)
        self.assertEqual(cas_settings.LOGIN_URL_NAME, "login")
        self.assertEqual(cas_settings.LOGOUT_URL_NAME, "logout")
        self.assertEqual(
            cas_settings.RENAME_ATTRIBUTES,
            {"cn": "first_name", "sn": "last_name", "mail": "email"},
        )

    def test_prefixed_and_unprefixed_attribute_access(self):
        self.assertEqual(cas_settings.SERVER_URL, "https://cas-test.clsi.ca/")
        self.assertEqual(cas_settings.CAS_SERVER_URL, "https://cas-test.clsi.ca/")
        self.assertIs(cas_settings.CREATE_USER, True)
        self.assertIs(cas_settings.CAS_CREATE_USER, True)

    def test_override_via_basiclive_cas(self):
        with override_settings(
            BASICLIVE_CAS={
                "SERVER_URL": "https://cas.facility.ca/",
                "CREATE_USER": False,
                "SERVICE_DESCRIPTION": "MySynchrotron",
            }
        ):
            self.assertEqual(cas_settings.SERVER_URL, "https://cas.facility.ca/")
            self.assertEqual(cas_settings.CAS_SERVER_URL, "https://cas.facility.ca/")
            self.assertIs(cas_settings.CREATE_USER, False)
            self.assertIs(cas_settings.CAS_CREATE_USER, False)
            self.assertEqual(cas_settings.SERVICE_DESCRIPTION, "MySynchrotron")

        # Restored
        self.assertEqual(cas_settings.SERVER_URL, "https://cas-test.clsi.ca/")
        self.assertIs(cas_settings.CREATE_USER, True)

    def test_override_via_fallback_namespace(self):
        with override_settings(BASICLIVE_AUTH_CAS={"SERVER_URL": "https://auth-cas.org/"}):
            self.assertEqual(cas_settings.SERVER_URL, "https://auth-cas.org/")

        self.assertEqual(cas_settings.SERVER_URL, "https://cas-test.clsi.ca/")


class CasConfigureTests(SimpleTestCase):
    def test_configure_defaults_and_model_backend_seeding(self):
        self.assertEqual(cas_settings.aliases, ("BASICLIVE_AUTH_CAS",))

        gs = {
            "MIDDLEWARE": [
                "django.middleware.security.SecurityMiddleware",
                "django.contrib.auth.middleware.AuthenticationMiddleware",
                "django.contrib.messages.middleware.MessageMiddleware",
            ],
        }
        cas_settings.configure(gs)

        self.assertEqual(gs["INSTALLED_APPS"], ["django_cas_ng"])
        self.assertEqual(
            gs["MIDDLEWARE"],
            [
                "django.middleware.security.SecurityMiddleware",
                "django.contrib.auth.middleware.AuthenticationMiddleware",
                "django_cas_ng.middleware.CASMiddleware",
                "django.contrib.messages.middleware.MessageMiddleware",
            ],
        )
        self.assertEqual(
            gs["AUTHENTICATION_BACKENDS"],
            [
                "django.contrib.auth.backends.ModelBackend",
                "django_cas_ng.backends.CASBackend",
            ],
        )
        self.assertEqual(gs["CAS_SERVER_URL"], "https://cas-test.clsi.ca/")
        self.assertEqual(gs["CAS_VERSION"], 3)
        self.assertEqual(gs["CAS_SERVICE_DESCRIPTION"], "LIVE")
        self.assertIs(gs["CAS_LOGOUT_COMPLETELY"], True)
        self.assertIs(gs["CAS_VERIFY_SSL_CERTIFICATE"], True)
        self.assertIs(gs["CAS_CREATE_USER"], True)
        self.assertEqual(gs["CAS_ADMIN_PREFIX"], "/admin/")
        self.assertIs(gs["CAS_CHECK_NEXT"], True)
        self.assertIs(gs["CAS_FORCE_SSL_SERVICE_URL"], False)
        self.assertIs(gs["CAS_STORE_NEXT"], True)
        self.assertEqual(gs["CAS_REDIRECT_URL"], "/")
        self.assertIs(gs["CAS_ADMIN_REDIRECT"], True)
        self.assertEqual(gs["CAS_LOGIN_URL_NAME"], "login")
        self.assertEqual(gs["CAS_LOGOUT_URL_NAME"], "logout")
        self.assertEqual(gs["CAS_EXTRA_LOGIN_PARAMS"], {"renew": True})
        self.assertEqual(gs["CAS_USERNAME_ATTRIBUTE"], "cas:user")
        self.assertIs(gs["CAS_RENEW"], True)
        self.assertIsNone(gs["CAS_PROXY_CALLBACK"])
        self.assertIsNone(gs["CAS_SESSION_FACTORY"])

    def test_configure_middleware_fallback_when_auth_middleware_absent(self):
        gs = {
            "MIDDLEWARE": ["django.middleware.security.SecurityMiddleware"],
        }
        cas_settings.configure(gs)

        self.assertEqual(
            gs["MIDDLEWARE"],
            [
                "django.middleware.security.SecurityMiddleware",
                "django_cas_ng.middleware.CASMiddleware",
            ],
        )

    def test_configure_via_basiclive_cas_and_alias(self):
        gs_primary = {
            "BASICLIVE_CAS": {
                "SERVER_URL": "https://cas.facility.ca/",
                "CREATE_USER": False,
                "SERVICE_DESCRIPTION": "FacilityLIVE",
            }
        }
        cas_settings.configure(gs_primary)
        self.assertEqual(gs_primary["CAS_SERVER_URL"], "https://cas.facility.ca/")
        self.assertIs(gs_primary["CAS_CREATE_USER"], False)
        self.assertEqual(gs_primary["CAS_SERVICE_DESCRIPTION"], "FacilityLIVE")

        gs_alias = {
            "BASICLIVE_AUTH_CAS": {
                "SERVER_URL": "https://alias-cas.facility.ca/",
                "REDIRECT_URL": "dashboard",
            }
        }
        cas_settings.configure(gs_alias)
        self.assertEqual(gs_alias["CAS_SERVER_URL"], "https://alias-cas.facility.ca/")
        self.assertEqual(gs_alias["CAS_REDIRECT_URL"], "dashboard")

    def test_configure_explicit_top_level_overrides_win(self):
        gs = {
            "INSTALLED_APPS": ["django.contrib.auth"],
            "AUTHENTICATION_BACKENDS": ["custom.Backend"],
            "MIDDLEWARE": [
                "django_cas_ng.middleware.CASMiddleware",
                "django.contrib.auth.middleware.AuthenticationMiddleware",
            ],
            "CAS_SERVER_URL": "https://direct.cas.org/",
            "CAS_CREATE_USER": False,
            "CAS_LOGOUT_COMPLETELY": False,
        }
        cas_settings.configure(gs)

        self.assertEqual(gs["INSTALLED_APPS"], ["django.contrib.auth", "django_cas_ng"])
        self.assertEqual(
            gs["AUTHENTICATION_BACKENDS"],
            ["custom.Backend", "django_cas_ng.backends.CASBackend"],
        )
        # Existing middleware position preserved
        self.assertEqual(
            gs["MIDDLEWARE"],
            [
                "django_cas_ng.middleware.CASMiddleware",
                "django.contrib.auth.middleware.AuthenticationMiddleware",
            ],
        )
        self.assertEqual(gs["CAS_SERVER_URL"], "https://direct.cas.org/")
        self.assertIs(gs["CAS_CREATE_USER"], False)
        self.assertIs(gs["CAS_LOGOUT_COMPLETELY"], False)


if __name__ == "__main__":
    unittest.main()
