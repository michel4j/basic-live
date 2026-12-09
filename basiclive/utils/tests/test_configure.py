import copy
from datetime import timedelta
import importlib
from pathlib import Path
import sys
import tempfile
import types
from unittest.mock import patch

from django.test import SimpleTestCase
from django.utils.csp import CSP

from basiclive.utils import configure
from basiclive.utils.conf import (
    AppSettings,
    BASE_APPS,
    REPORTCRAFT_FUNCTIONS,
    REPORTCRAFT_MIXINS,
    SECURE_CSP,
    UtilsSettings,
)


def _make_package(name: str) -> types.ModuleType:
    mod = types.ModuleType(name)
    mod.__path__ = []
    return mod


def _make_module(name: str, **attrs) -> types.ModuleType:
    mod = types.ModuleType(name)
    for key, value in attrs.items():
        setattr(mod, key, value)
    return mod


class ConfigureTests(SimpleTestCase):
    def setUp(self):
        self.base_dir = Path("/mock/base")
        self.project_dir = self.base_dir / "vanilla"

    def _get_base_settings(self):
        return {
            "PROJECT_DIR": self.project_dir,
            "BASE_DIR": self.base_dir,
            "INSTALLED_APPS": [
                "django.contrib.admin",
                "django.contrib.auth",
            ],
            "MIDDLEWARE": [
                "django.middleware.security.SecurityMiddleware",
                "django.contrib.sessions.middleware.SessionMiddleware",
            ],
            "AUTHENTICATION_BACKENDS": [
                "django.contrib.auth.backends.ModelBackend",
            ],
            "BASICLIVE_LIMS": {
                "APP_NAME": "TestLIVE",
            },
        }

    def test_configure_injects_base_defaults_when_local_settings_absent(self):
        settings = self._get_base_settings()
        with patch.dict(sys.modules, {"local.settings": None}):
            configure(settings)

        for app in BASE_APPS:
            self.assertIn(app, settings["INSTALLED_APPS"])

        self.assertEqual(settings["CRISPY_ALLOWED_TEMPLATE_PACKS"], "bootstrap5")
        self.assertEqual(settings["CRISPY_TEMPLATE_PACK"], "bootstrap5")
        self.assertEqual(settings["STATIC_ROOT"], self.base_dir / "static")
        self.assertEqual(settings["MEDIA_ROOT"], self.base_dir / "local" / "media")
        self.assertEqual(
            settings["STATICFILES_DIRS"],
            [self.project_dir / "static", self.project_dir / "static" / "assets"],
        )
        self.assertEqual(settings["SECURE_CSP"], SECURE_CSP)
        self.assertEqual(settings["REPORTCRAFT_MIXINS"], REPORTCRAFT_MIXINS)
        self.assertEqual(settings["REPORTCRAFT_FUNCTIONS"], REPORTCRAFT_FUNCTIONS)

        # Core apps configured via Phase 3 discovery
        self.assertEqual(settings["AUTH_USER_MODEL"], "lims.User")
        self.assertEqual(
            settings["BASICLIVE_ICON_BACKEND"],
            "basiclive.core.lims.icons.ThemifyBackend",
        )
        self.assertIn("rest_framework", settings["INSTALLED_APPS"])
        self.assertEqual(
            settings["MIDDLEWARE"][0],
            "basiclive.core.acl.middleware.TrustedAccessMiddleware",
        )
        self.assertEqual(
            settings["MIDDLEWARE"][-2:],
            [
                "basiclive.core.api.middleware.APIAuthenticationMiddleware",
                "basiclive.core.lims.middleware.ProjectContextMiddleware",
            ],
        )
        self.assertEqual(
            settings["REPORTCRAFT_APPS"],
            ["lims", "acl", "crm", "schedule", "notebooks", "publications"],
        )

    def test_three_phase_lifecycle_local_settings_beats_settings_and_visible_to_app_hooks(self):
        observed = {}

        class DownstreamSettings(AppSettings):
            def update_settings(self, global_settings):
                observed["flag"] = self.FEATURE_FLAG
                observed["debug"] = global_settings.get("DEBUG")
                self.set_defaults(global_settings, {"DOWNSTREAM_APPLIED": self.FEATURE_FLAG})

        local_mod = _make_module(
            "local.settings",
            DEBUG=False,
            CRISPY_TEMPLATE_PACK="bootstrap4",
            BASICLIVE_DOWNSTREAM={"FEATURE_FLAG": "from-local"},
            _PRIVATE_VAL="ignored",
            helper_fn=lambda: "ignored",
        )
        fake_pkg = _make_package("fake_downstream")
        fake_conf = _make_module(
            "fake_downstream.conf",
            settings=DownstreamSettings("DOWNSTREAM", {"FEATURE_FLAG": "default"}),
        )

        settings = self._get_base_settings()
        settings["DEBUG"] = True
        settings["BASICLIVE_DOWNSTREAM"] = {"FEATURE_FLAG": "from-base"}
        settings["INSTALLED_APPS"].append("fake_downstream")

        with patch.dict(
            sys.modules,
            {
                "local.settings": local_mod,
                "fake_downstream": fake_pkg,
                "fake_downstream.conf": fake_conf,
            },
        ):
            configure(settings)

        self.assertFalse(settings["DEBUG"])
        self.assertEqual(settings["CRISPY_TEMPLATE_PACK"], "bootstrap4")
        self.assertNotIn("_PRIVATE_VAL", settings)
        self.assertNotIn("helper_fn", settings)
        self.assertEqual(observed, {"flag": "from-local", "debug": False})
        self.assertEqual(settings["DOWNSTREAM_APPLIED"], "from-local")

    def test_non_destructive_framework_defaults(self):
        custom_static = Path("/custom/static")
        custom_media = Path("/custom/media")
        custom_dir = Path("/custom/assets")
        settings = self._get_base_settings()
        settings.update(
            {
                "STATIC_ROOT": custom_static,
                "MEDIA_ROOT": custom_media,
                "STATICFILES_DIRS": (custom_dir,),
                "CRISPY_ALLOWED_TEMPLATE_PACKS": "uni_form",
                "CRISPY_TEMPLATE_PACK": "uni_form",
                "SECURE_CSP": {
                    "frame-src": [CSP.SELF],
                },
                "REPORTCRAFT_MIXINS": {
                    "VIEW": ["custom.ViewMixin"],
                },
                "REPORTCRAFT_FUNCTIONS": ["custom.Func"],
            }
        )

        with patch.dict(sys.modules, {"local.settings": None}):
            configure(settings)

        self.assertEqual(settings["STATIC_ROOT"], custom_static)
        self.assertEqual(settings["MEDIA_ROOT"], custom_media)
        self.assertEqual(
            settings["STATICFILES_DIRS"],
            [custom_dir, self.project_dir / "static", self.project_dir / "static" / "assets"],
        )
        self.assertEqual(settings["CRISPY_ALLOWED_TEMPLATE_PACKS"], "uni_form")
        self.assertEqual(settings["CRISPY_TEMPLATE_PACK"], "uni_form")
        self.assertEqual(settings["SECURE_CSP"]["frame-src"], [CSP.SELF])
        self.assertEqual(settings["SECURE_CSP"]["default-src"], SECURE_CSP["default-src"])
        self.assertEqual(settings["REPORTCRAFT_MIXINS"]["VIEW"], ["custom.ViewMixin"])
        self.assertEqual(settings["REPORTCRAFT_MIXINS"]["EDIT"], REPORTCRAFT_MIXINS["EDIT"])
        self.assertEqual(settings["REPORTCRAFT_FUNCTIONS"][0], "custom.Func")
        for fn in REPORTCRAFT_FUNCTIONS:
            self.assertIn(fn, settings["REPORTCRAFT_FUNCTIONS"])

    def test_missing_base_dir_and_project_dir_skipped_cleanly(self):
        settings = {"INSTALLED_APPS": []}
        with patch.dict(sys.modules, {"local.settings": None}):
            configure(settings)

        self.assertNotIn("STATIC_ROOT", settings)
        self.assertNotIn("MEDIA_ROOT", settings)
        self.assertNotIn("STATICFILES_DIRS", settings)

    def test_explicit_none_roots_preserved(self):
        settings = self._get_base_settings()
        settings["STATIC_ROOT"] = None
        settings["MEDIA_ROOT"] = None

        with patch.dict(sys.modules, {"local.settings": None}):
            configure(settings)

        self.assertIsNone(settings["STATIC_ROOT"])
        self.assertIsNone(settings["MEDIA_ROOT"])

    def test_auth_providers_shorthand_and_dotted_path_resolution(self):
        class OidcSettings(AppSettings):
            def update_settings(self, global_settings):
                self.set_defaults(global_settings, {"OIDC_CONFIGURED": True})

        oidc_pkg = _make_package("facility_auth")
        oidc_sub = _make_package("facility_auth.oidc")
        oidc_conf = _make_module(
            "facility_auth.oidc.conf",
            settings=OidcSettings("OIDC", {}),
        )

        settings = self._get_base_settings()
        settings["BASICLIVE_AUTH_PROVIDERS"] = ["ldap", "cas", "facility_auth.oidc"]

        with patch.dict(
            sys.modules,
            {
                "local.settings": None,
                "facility_auth": oidc_pkg,
                "facility_auth.oidc": oidc_sub,
                "facility_auth.oidc.conf": oidc_conf,
            },
        ):
            configure(settings)

        self.assertIn("basiclive.auth.ldap", settings["INSTALLED_APPS"])
        self.assertIn("basiclive.auth.cas", settings["INSTALLED_APPS"])
        self.assertIn("facility_auth.oidc", settings["INSTALLED_APPS"])
        self.assertTrue(settings["OIDC_CONFIGURED"])
        self.assertIn("django_python3_ldap", settings["INSTALLED_APPS"])
        self.assertIn("django_cas_ng", settings["INSTALLED_APPS"])
        self.assertIn("django_python3_ldap.auth.LDAPBackend", settings["AUTHENTICATION_BACKENDS"])
        self.assertIn("django_cas_ng.backends.CASBackend", settings["AUTHENTICATION_BACKENDS"])

    def test_auth_providers_ldap_and_cas_end_to_end(self):
        settings = self._get_base_settings()
        settings["MIDDLEWARE"] = [
            "django.middleware.security.SecurityMiddleware",
            "django.contrib.sessions.middleware.SessionMiddleware",
            "django.contrib.auth.middleware.AuthenticationMiddleware",
            "django.contrib.messages.middleware.MessageMiddleware",
        ]
        del settings["AUTHENTICATION_BACKENDS"]
        settings["BASICLIVE_AUTH_PROVIDERS"] = ["ldap", "cas"]
        settings["BASICLIVE_LDAP"] = {
            "SERVER_URI": "ldap://ldap.beamline.org:389",
            "BASE_DN": "dc=beamline,dc=org",
        }
        settings["BASICLIVE_CAS"] = {
            "SERVER_URL": "https://cas.beamline.org/",
        }

        with patch.dict(sys.modules, {"local.settings": None}):
            configure(settings)

        # Installed apps registered by Phase 2 + Phase 3
        self.assertIn("basiclive.auth.ldap", settings["INSTALLED_APPS"])
        self.assertIn("django_python3_ldap", settings["INSTALLED_APPS"])
        self.assertIn("basiclive.auth.cas", settings["INSTALLED_APPS"])
        self.assertIn("django_cas_ng", settings["INSTALLED_APPS"])

        # CASMiddleware placed immediately after AuthenticationMiddleware
        auth_idx = settings["MIDDLEWARE"].index(
            "django.contrib.auth.middleware.AuthenticationMiddleware"
        )
        self.assertEqual(
            settings["MIDDLEWARE"][auth_idx + 1],
            "django_cas_ng.middleware.CASMiddleware",
        )

        # ModelBackend seeded + both auth backends added
        self.assertEqual(
            settings["AUTHENTICATION_BACKENDS"],
            [
                "django.contrib.auth.backends.ModelBackend",
                "django_python3_ldap.auth.LDAPBackend",
                "django_cas_ng.backends.CASBackend",
            ],
        )

        # LDAP settings derived & defaulted
        self.assertEqual(settings["LDAP_AUTH_URL"], "ldap://ldap.beamline.org:389")
        self.assertEqual(
            settings["LDAP_AUTH_SEARCH_BASE"],
            "ou=People,dc=beamline,dc=org",
        )
        self.assertEqual(
            settings["LDAP_AUTH_CLEAN_USER_DATA"],
            "basiclive.auth.ldap.utils.clean_user_data",
        )
        self.assertEqual(settings["LDAP_AUTH_USER_FIELDS"]["username"], "uid")

        # CAS settings applied
        self.assertEqual(settings["CAS_SERVER_URL"], "https://cas.beamline.org/")
        self.assertEqual(settings["CAS_VERSION"], 3)
        self.assertEqual(settings["CAS_SERVICE_DESCRIPTION"], "LIVE")
        self.assertIs(settings["CAS_LOGOUT_COMPLETELY"], True)
        self.assertIs(settings["CAS_VERIFY_SSL_CERTIFICATE"], True)
        self.assertIs(settings["CAS_CREATE_USER"], True)
        self.assertEqual(settings["CAS_REDIRECT_URL"], "/")
        self.assertEqual(settings["CAS_LOGIN_URL_NAME"], "login")
        self.assertEqual(settings["CAS_LOGOUT_URL_NAME"], "logout")

    def test_discovery_of_appconfig_dotted_paths(self):
        class AlphaSettings(AppSettings):
            def update_settings(self, global_settings):
                self.set_defaults(global_settings, {"ALPHA_DISCOVERED": True})

        class BetaSettings(AppSettings):
            def update_settings(self, global_settings):
                self.set_defaults(global_settings, {"BETA_DISCOVERED": True})

        class AlphaConfig:
            name = "synth_alpha"

        class BetaConfig:
            # No explicit name attribute -> falls back to parent package
            pass

        modules = {
            "local.settings": None,
            "synth_alpha": _make_package("synth_alpha"),
            "synth_alpha.apps": _make_module("synth_alpha.apps", AlphaConfig=AlphaConfig),
            "synth_alpha.conf": _make_module(
                "synth_alpha.conf", settings=AlphaSettings("ALPHA", {})
            ),
            "synth_beta": _make_package("synth_beta"),
            "synth_beta.apps": _make_module("synth_beta.apps", BetaConfig=BetaConfig),
            "synth_beta.conf": _make_module(
                "synth_beta.conf", settings=BetaSettings("BETA", {})
            ),
        }

        settings = self._get_base_settings()
        settings["INSTALLED_APPS"].extend(
            [
                "synth_alpha.apps.AlphaConfig",
                "synth_beta.apps.BetaConfig",
                "nonexistent_pkg_xyz",
                "nonexistent_pkg_xyz.apps.MissingConfig",
            ]
        )

        with patch.dict(sys.modules, modules):
            configure(settings)

        self.assertTrue(settings["ALPHA_DISCOVERED"])
        self.assertTrue(settings["BETA_DISCOVERED"])

    def test_fixed_point_transitive_discovery_and_cycle_safety(self):
        call_counts = {"a": 0, "b": 0, "utils": 0}

        class AppASettings(AppSettings):
            def update_settings(self, global_settings):
                call_counts["a"] += 1
                self.update_list(
                    global_settings,
                    "INSTALLED_APPS",
                    ["synth_app_b", "basiclive.utils"],
                )
                self.set_defaults(global_settings, {"APP_A_RAN": True})

        class AppBSettings(AppSettings):
            def update_settings(self, global_settings):
                call_counts["b"] += 1
                self.update_list(global_settings, "INSTALLED_APPS", ["synth_app_a"])
                self.set_defaults(global_settings, {"APP_B_RAN": True})

        modules = {
            "local.settings": None,
            "synth_app_a": _make_package("synth_app_a"),
            "synth_app_a.conf": _make_module(
                "synth_app_a.conf", settings=AppASettings("APP_A", {})
            ),
            "synth_app_b": _make_package("synth_app_b"),
            "synth_app_b.conf": _make_module(
                "synth_app_b.conf", settings=AppBSettings("APP_B", {})
            ),
        }

        orig_update = UtilsSettings.update_settings

        def counting_update(self, global_settings):
            call_counts["utils"] += 1
            return orig_update(self, global_settings)

        settings = self._get_base_settings()
        settings["INSTALLED_APPS"].extend(["basiclive.utils", "synth_app_a"])

        with (
            patch.dict(sys.modules, modules),
            patch.object(UtilsSettings, "update_settings", counting_update),
        ):
            configure(settings)

        self.assertTrue(settings["APP_A_RAN"])
        self.assertTrue(settings["APP_B_RAN"])
        self.assertEqual(call_counts, {"a": 1, "b": 1, "utils": 1})

    def test_missing_conf_and_non_appsettings_conf_skipped_silently(self):
        modules = {
            "local.settings": None,
            "synth_no_conf": _make_package("synth_no_conf"),
            "synth_plain_conf": _make_package("synth_plain_conf"),
            "synth_plain_conf.conf": _make_module(
                "synth_plain_conf.conf", settings={"not": "AppSettings"}
            ),
        }

        settings = self._get_base_settings()
        settings["INSTALLED_APPS"].extend(["synth_no_conf", "synth_plain_conf"])

        with patch.dict(sys.modules, modules):
            configure(settings)

        self.assertIn("synth_no_conf", settings["INSTALLED_APPS"])
        self.assertIn("synth_plain_conf", settings["INSTALLED_APPS"])

    def test_broken_conf_module_propagates_loudly(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            pkg_dir = Path(tmpdir) / "broken_conf_app"
            pkg_dir.mkdir()
            (pkg_dir / "__init__.py").write_text("")
            (pkg_dir / "conf.py").write_text("import nonexistent_dep_for_test_191\n")

            settings = self._get_base_settings()
            settings["INSTALLED_APPS"].append("broken_conf_app")

            sys.path.insert(0, tmpdir)
            importlib.invalidate_caches()
            try:
                with patch.dict(sys.modules, {"local.settings": None}):
                    with self.assertRaises(ModuleNotFoundError) as ctx:
                        configure(settings)
                self.assertEqual(ctx.exception.name, "nonexistent_dep_for_test_191")
            finally:
                sys.path.remove(tmpdir)
                sys.modules.pop("broken_conf_app", None)
                sys.modules.pop("broken_conf_app.conf", None)
                importlib.invalidate_caches()

    def test_broken_conf_syntax_error_propagates_loudly(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            pkg_dir = Path(tmpdir) / "syntax_broken_app"
            pkg_dir.mkdir()
            (pkg_dir / "__init__.py").write_text("")
            (pkg_dir / "conf.py").write_text("def broken(:\n")

            settings = self._get_base_settings()
            settings["INSTALLED_APPS"].append("syntax_broken_app")

            sys.path.insert(0, tmpdir)
            importlib.invalidate_caches()
            try:
                with patch.dict(sys.modules, {"local.settings": None}):
                    with self.assertRaises(SyntaxError):
                        configure(settings)
            finally:
                sys.path.remove(tmpdir)
                sys.modules.pop("syntax_broken_app", None)
                sys.modules.pop("syntax_broken_app.conf", None)
                importlib.invalidate_caches()

    def test_configure_is_idempotent(self):
        settings = self._get_base_settings()
        settings["BASICLIVE_AUTH_PROVIDERS"] = ["ldap", "cas"]

        with patch.dict(sys.modules, {"local.settings": None}):
            configure(settings)
            after_first = copy.deepcopy(settings)
            configure(settings)

        self.assertEqual(settings, after_first)

    def test_configure_optional_apps_toggle(self):
        settings = self._get_base_settings()
        settings["BASICLIVE_LIMS"]["USE_CRM"] = False
        settings["BASICLIVE_LIMS"]["USE_SCHEDULE"] = False
        with patch.dict(sys.modules, {"local.settings": None}):
            configure(settings)

        self.assertNotIn("basiclive.core.crm", settings["INSTALLED_APPS"])
        self.assertNotIn("basiclive.core.schedule", settings["INSTALLED_APPS"])
        self.assertIn("basiclive.core.notebooks", settings["INSTALLED_APPS"])
        self.assertIn("basiclive.core.publications", settings["INSTALLED_APPS"])
        self.assertNotIn("crm", settings["REPORTCRAFT_APPS"])
        self.assertNotIn("schedule", settings["REPORTCRAFT_APPS"])
        self.assertIn("notebooks", settings["REPORTCRAFT_APPS"])
        self.assertIn("publications", settings["REPORTCRAFT_APPS"])

    def test_configure_disabling_use_acl_omits_app_middleware_and_reportcraft(self):
        settings = self._get_base_settings()
        settings["BASICLIVE_LIMS"]["USE_ACL"] = False
        with patch.dict(sys.modules, {"local.settings": None}):
            configure(settings)

        self.assertNotIn("basiclive.core.acl", settings["INSTALLED_APPS"])
        self.assertNotIn(
            "basiclive.core.acl.middleware.TrustedAccessMiddleware",
            settings["MIDDLEWARE"],
        )
        self.assertNotIn("acl", settings["REPORTCRAFT_APPS"])
        self.assertIn("lims", settings["REPORTCRAFT_APPS"])

    def test_configure_disabling_each_optional_app_omits_app_and_reportcraft(self):
        cases = [
            ("USE_CRM", "basiclive.core.crm", "crm"),
            ("USE_SCHEDULE", "basiclive.core.schedule", "schedule"),
            ("USE_NOTEBOOKS", "basiclive.core.notebooks", "notebooks"),
            ("USE_PUBLICATIONS", "basiclive.core.publications", "publications"),
        ]
        for toggle, app_path, label in cases:
            with self.subTest(toggle=toggle):
                settings = self._get_base_settings()
                settings["BASICLIVE_LIMS"][toggle] = False
                with patch.dict(sys.modules, {"local.settings": None}):
                    configure(settings)

                self.assertNotIn(app_path, settings["INSTALLED_APPS"])
                self.assertNotIn(label, settings["REPORTCRAFT_APPS"])

    def test_configure_middleware_ordering_end_to_end(self):
        settings = self._get_base_settings()
        with patch.dict(sys.modules, {"local.settings": None}):
            configure(settings)

        middleware = settings["MIDDLEWARE"]
        self.assertEqual(
            middleware[0],
            "basiclive.core.acl.middleware.TrustedAccessMiddleware",
        )
        api_idx = middleware.index("basiclive.core.api.middleware.APIAuthenticationMiddleware")
        project_idx = middleware.index("basiclive.core.lims.middleware.ProjectContextMiddleware")
        self.assertLess(api_idx, project_idx)

    def test_configure_basiclive_api_jwt_settings_and_overrides(self):
        settings = self._get_base_settings()
        settings["BASICLIVE_API"] = {
            "AUTH_HEADER_NAME": "HTTP_X_CUSTOM_TOKEN",
            "ACCESS_TOKEN_LIFETIME": timedelta(hours=2),
        }
        settings["SIMPLE_JWT"] = {
            "REFRESH_TOKEN_LIFETIME": timedelta(days=14),
        }
        with patch.dict(sys.modules, {"local.settings": None}):
            configure(settings)

        self.assertEqual(settings["SIMPLE_JWT"]["AUTH_HEADER_NAME"], "HTTP_X_CUSTOM_TOKEN")
        self.assertEqual(settings["SIMPLE_JWT"]["ACCESS_TOKEN_LIFETIME"], timedelta(hours=2))
        self.assertEqual(settings["SIMPLE_JWT"]["REFRESH_TOKEN_LIFETIME"], timedelta(days=14))

    def test_configure_tolerates_missing_basiclive_lims(self):
        settings = self._get_base_settings()
        del settings["BASICLIVE_LIMS"]
        with patch.dict(sys.modules, {"local.settings": None}):
            configure(settings)

        for app in (
            "basiclive.core.acl",
            "basiclive.core.crm",
            "basiclive.core.schedule",
            "basiclive.core.notebooks",
            "basiclive.core.publications",
        ):
            self.assertIn(app, settings["INSTALLED_APPS"])

    def test_configure_login_and_logout_url_defaults_and_overrides(self):
        settings = self._get_base_settings()
        with patch.dict(sys.modules, {"local.settings": None}):
            configure(settings)
        self.assertEqual(settings["LOGIN_URL"], "login")
        self.assertEqual(settings["LOGOUT_URL"], "logout")

        custom = self._get_base_settings()
        custom["LOGIN_URL"] = "/custom/login/"
        custom["LOGOUT_URL"] = "/custom/logout/"
        with patch.dict(sys.modules, {"local.settings": None}):
            configure(custom)
        self.assertEqual(custom["LOGIN_URL"], "/custom/login/")
        self.assertEqual(custom["LOGOUT_URL"], "/custom/logout/")
