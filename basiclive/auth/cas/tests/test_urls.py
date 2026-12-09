import types

from django.conf import settings as django_settings
from django.contrib.auth.views import LoginView
from django.test import SimpleTestCase, override_settings
from django.urls import include, path, resolve, reverse

from basiclive.auth.urls import get_urlpatterns


def _make_root_urlconf(auth_patterns):
    mod = types.ModuleType("_test_cas_root_urlconf")
    mod.urlpatterns = [
        path("accounts/", include(auth_patterns)),
    ]
    return mod


class CasUrlsTests(SimpleTestCase):
    def test_cas_as_primary_auth_provider(self):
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
            self.assertIs(resolve("/accounts/callback/", urlconf=urlconf).func.view_class, casviews.CallbackView)
            self.assertIs(resolve("/accounts/local/login/", urlconf=urlconf).func.view_class, LoginView)

    def test_cas_as_secondary_namespaced_provider(self):
        with override_settings(
            INSTALLED_APPS=[*django_settings.INSTALLED_APPS, "django_cas_ng"],
            BASICLIVE_AUTH_PROVIDERS=["ldap", "cas"],
        ):
            from django_cas_ng import views as casviews

            urlconf = _make_root_urlconf(get_urlpatterns())
            self.assertEqual(reverse("cas:login", urlconf=urlconf), "/accounts/cas/login/")
            self.assertEqual(reverse("cas:logout", urlconf=urlconf), "/accounts/cas/logout/")
            self.assertEqual(reverse("cas:cas_ng_proxy_callback", urlconf=urlconf), "/accounts/cas/callback/")

            self.assertIs(resolve("/accounts/cas/login/", urlconf=urlconf).func.view_class, casviews.LoginView)
            self.assertIs(resolve("/accounts/cas/logout/", urlconf=urlconf).func.view_class, casviews.LogoutView)
            self.assertIs(resolve("/accounts/cas/callback/", urlconf=urlconf).func.view_class, casviews.CallbackView)
