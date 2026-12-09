import importlib.util
import sys
from typing import Any

from django.conf import settings as django_settings
from django.contrib.auth.views import LoginView, LogoutView
from django.urls import include, path

from basiclive.utils.conf import resolve_auth_provider

AUTH_APP_PREFIX = "basiclive.auth."


def _urls_module_exists(app_module: str) -> bool:
    module_name = f"{app_module}.urls"
    if module_name in sys.modules:
        return sys.modules[module_name] is not None
    try:
        return importlib.util.find_spec(module_name) is not None
    except (ModuleNotFoundError, ValueError):
        return False


def _local_urlpatterns() -> list[Any]:
    return [
        path("login/", LoginView.as_view(template_name="lims/login.html"), name="login"),
        path("logout/", LogoutView.as_view(), name="logout"),
    ]


def _resolve_provider_apps() -> list[str]:
    """
    Resolve active authentication provider app module paths in priority order.

    Reads ``settings.BASICLIVE_AUTH_PROVIDERS`` first; if unset or empty, falls
    back to any ``basiclive.auth.<name>`` entries present in ``INSTALLED_APPS``.
    """
    configured_providers = getattr(django_settings, "BASICLIVE_AUTH_PROVIDERS", None) or ()
    if configured_providers:
        candidates = [resolve_auth_provider(p) for p in configured_providers if isinstance(p, str) and p]
    else:
        candidates = [
            entry
            for entry in getattr(django_settings, "INSTALLED_APPS", ())
            if isinstance(entry, str) and entry.startswith(AUTH_APP_PREFIX)
        ]

    seen: set[str] = set()
    resolved: list[str] = []
    for app in candidates:
        if app not in seen:
            seen.add(app)
            resolved.append(app)
    return resolved


def get_urlpatterns() -> list[Any]:
    """
    Build authentication URL patterns dynamically from configured auth providers.

    - 0 providers: mount Django's built-in LoginView/LogoutView as canonical ``login``/``logout``.
    - 1+ providers: first provider with a ``urls`` module owns canonical ``login``/``logout`` at root;
      when multiple providers are active, each provider is also mounted under ``<slug>/`` with namespace
      ``<slug>``; local Django login/logout is always available under ``local/`` (namespace ``local``).
    """
    provider_apps = [app for app in _resolve_provider_apps() if _urls_module_exists(app)]
    if not provider_apps:
        return _local_urlpatterns()

    patterns: list[Any] = [
        path("", include(f"{provider_apps[0]}.urls")),
    ]

    if len(provider_apps) > 1:
        used_slugs: set[str] = {"local"}
        for app in provider_apps:
            slug = app.rsplit(".", 1)[-1]
            if slug in used_slugs:
                continue
            used_slugs.add(slug)
            patterns.append(path(f"{slug}/", include((f"{app}.urls", slug), namespace=slug)))

    patterns.append(path("local/", include((_local_urlpatterns(), "local"), namespace="local")))
    return patterns


urlpatterns = get_urlpatterns()
