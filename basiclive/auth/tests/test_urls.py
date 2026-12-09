import sys
import tempfile
import types
from pathlib import Path
from unittest.mock import patch

from django.conf import settings as django_settings
from django.contrib.auth.views import LoginView, LogoutView
from django.http import HttpResponse
from django.test import SimpleTestCase, override_settings
from django.urls import include, path, resolve, reverse

from basiclive.auth.urls import get_urlpatterns


def _make_root_urlconf(auth_patterns):
    mod = types.ModuleType("_test_auth_root_urlconf")
    mod.urlpatterns = [
        path("accounts/", include(auth_patterns)),
    ]
    return mod


def _make_package(name: str) -> types.ModuleType:
    mod = types.ModuleType(name)
    mod.__path__ = []
    return mod


def _make_urls_module(name: str, marker: str) -> types.ModuleType:
    def login_view(request):
        return HttpResponse(f"login:{marker}")

    def logout_view(request):
        return HttpResponse(f"logout:{marker}")

    def callback_view(request):
        return HttpResponse(f"callback:{marker}")

    mod = types.ModuleType(name)
    mod.urlpatterns = [
        path("login/", login_view, name="login"),
        path("logout/", logout_view, name="logout"),
        path("callback/", callback_view, name=f"{marker}_callback"),
    ]
    return mod


class AuthUrlsTests(SimpleTestCase):
    def test_zero_providers_falls_back_to_django_auth_views(self):
        with override_settings(
            BASICLIVE_AUTH_PROVIDERS=[],
            INSTALLED_APPS=["django.contrib.auth", "basiclive.core.lims"],
        ):
            urlconf = _make_root_urlconf(get_urlpatterns())
            self.assertEqual(reverse("login", urlconf=urlconf), "/accounts/login/")
            self.assertEqual(reverse("logout", urlconf=urlconf), "/accounts/logout/")

            login_match = resolve("/accounts/login/", urlconf=urlconf)
            logout_match = resolve("/accounts/logout/", urlconf=urlconf)
            self.assertIs(login_match.func.view_class, LoginView)
            self.assertIs(logout_match.func.view_class, LogoutView)

    def test_single_provider_ldap_owns_root_and_mounts_local_fallback(self):
        with override_settings(BASICLIVE_AUTH_PROVIDERS=["ldap"]):
            urlconf = _make_root_urlconf(get_urlpatterns())
            self.assertEqual(reverse("login", urlconf=urlconf), "/accounts/login/")
            self.assertEqual(reverse("logout", urlconf=urlconf), "/accounts/logout/")
            self.assertEqual(reverse("local:login", urlconf=urlconf), "/accounts/local/login/")
            self.assertEqual(reverse("local:logout", urlconf=urlconf), "/accounts/local/logout/")

            login_match = resolve("/accounts/login/", urlconf=urlconf)
            self.assertIs(login_match.func.view_class, LoginView)

    def test_single_provider_cas_owns_root_and_callback(self):
        with override_settings(
            INSTALLED_APPS=[*django_settings.INSTALLED_APPS, "django_cas_ng"],
            BASICLIVE_AUTH_PROVIDERS=["cas"],
        ):
            from django_cas_ng import views as casviews

            urlconf = _make_root_urlconf(get_urlpatterns())
            self.assertEqual(reverse("login", urlconf=urlconf), "/accounts/login/")
            self.assertEqual(reverse("logout", urlconf=urlconf), "/accounts/logout/")
            self.assertEqual(reverse("cas_ng_proxy_callback", urlconf=urlconf), "/accounts/callback/")
            self.assertEqual(reverse("local:login", urlconf=urlconf), "/accounts/local/login/")

            self.assertIs(resolve("/accounts/login/", urlconf=urlconf).func.view_class, casviews.LoginView)
            self.assertIs(resolve("/accounts/logout/", urlconf=urlconf).func.view_class, casviews.LogoutView)
            self.assertIs(resolve("/accounts/local/login/", urlconf=urlconf).func.view_class, LoginView)

    def test_direct_installed_apps_discovery_when_auth_providers_unset(self):
        with override_settings(
            BASICLIVE_AUTH_PROVIDERS=[],
            INSTALLED_APPS=[*django_settings.INSTALLED_APPS, "django_cas_ng", "basiclive.auth.cas"],
        ):
            from django_cas_ng import views as casviews

            urlconf = _make_root_urlconf(get_urlpatterns())
            self.assertIs(resolve("/accounts/login/", urlconf=urlconf).func.view_class, casviews.LoginView)
            self.assertEqual(reverse("local:login", urlconf=urlconf), "/accounts/local/login/")

    def test_multiple_providers_primary_at_root_and_namespaced_subpaths(self):
        with override_settings(
            INSTALLED_APPS=[*django_settings.INSTALLED_APPS, "django_cas_ng"],
            BASICLIVE_AUTH_PROVIDERS=["cas", "ldap"],
        ):
            from django_cas_ng import views as casviews

            urlconf = _make_root_urlconf(get_urlpatterns())
            # Primary (cas) owns canonical login/logout
            self.assertEqual(reverse("login", urlconf=urlconf), "/accounts/login/")
            self.assertEqual(reverse("logout", urlconf=urlconf), "/accounts/logout/")
            self.assertIs(resolve("/accounts/login/", urlconf=urlconf).func.view_class, casviews.LoginView)

            # Both providers mounted under namespaced sub-paths
            self.assertEqual(reverse("cas:login", urlconf=urlconf), "/accounts/cas/login/")
            self.assertEqual(reverse("ldap:login", urlconf=urlconf), "/accounts/ldap/login/")
            self.assertIs(resolve("/accounts/ldap/login/", urlconf=urlconf).func.view_class, LoginView)
            self.assertIs(resolve("/accounts/cas/login/", urlconf=urlconf).func.view_class, casviews.LoginView)

            # Break-glass local fallback mounted
            self.assertEqual(reverse("local:login", urlconf=urlconf), "/accounts/local/login/")

    def test_custom_dotted_provider_path(self):
        modules = {
            "custom_auth": _make_package("custom_auth"),
            "custom_auth.oidc": _make_package("custom_auth.oidc"),
            "custom_auth.oidc.urls": _make_urls_module("custom_auth.oidc.urls", "oidc"),
        }
        with (
            patch.dict(sys.modules, modules),
            override_settings(BASICLIVE_AUTH_PROVIDERS=["custom_auth.oidc"]),
        ):
            urlconf = _make_root_urlconf(get_urlpatterns())
            self.assertEqual(reverse("login", urlconf=urlconf), "/accounts/login/")
            self.assertEqual(reverse("oidc_callback", urlconf=urlconf), "/accounts/callback/")
            match = resolve("/accounts/login/", urlconf=urlconf)
            self.assertEqual(match.func(None).content, b"login:oidc")

    def test_missing_urls_module_skipped_silently(self):
        modules = {
            "custom_no_urls": _make_package("custom_no_urls"),
            "custom_no_urls.provider": _make_package("custom_no_urls.provider"),
        }
        with (
            patch.dict(sys.modules, modules),
            override_settings(BASICLIVE_AUTH_PROVIDERS=["custom_no_urls.provider", "ldap"]),
        ):
            urlconf = _make_root_urlconf(get_urlpatterns())
            self.assertEqual(reverse("login", urlconf=urlconf), "/accounts/login/")
            self.assertIs(resolve("/accounts/login/", urlconf=urlconf).func.view_class, LoginView)

    def test_broken_urls_module_propagates_error(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            pkg_dir = Path(tmpdir) / "broken_auth_pkg" / "provider"
            pkg_dir.mkdir(parents=True)
            (Path(tmpdir) / "broken_auth_pkg" / "__init__.py").write_text("")
            (pkg_dir / "__init__.py").write_text("")
            (pkg_dir / "urls.py").write_text("import nonexistent_dep_xyz_123\n")

            sys.path.insert(0, tmpdir)
            try:
                with override_settings(BASICLIVE_AUTH_PROVIDERS=["broken_auth_pkg.provider"]):
                    with self.assertRaises(ModuleNotFoundError) as ctx:
                        get_urlpatterns()
                    self.assertEqual(ctx.exception.name, "nonexistent_dep_xyz_123")
            finally:
                sys.path.remove(tmpdir)
                for key in list(sys.modules):
                    if key == "broken_auth_pkg" or key.startswith("broken_auth_pkg."):
                        sys.modules.pop(key, None)

    def test_vanilla_root_urlconf_resolves_accounts_login_and_logout(self):
        self.assertEqual(reverse("login"), "/accounts/login/")
        self.assertEqual(reverse("logout"), "/accounts/logout/")
