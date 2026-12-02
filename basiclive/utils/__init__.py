from datetime import timedelta
import importlib
import importlib.util
import sys
from typing import Any

from basiclive.utils import conf as utils_conf
from basiclive.utils.conf import AppSettings


def _module_exists(module_name: str) -> bool:
    if module_name in sys.modules:
        return sys.modules[module_name] is not None
    try:
        return importlib.util.find_spec(module_name) is not None
    except (ModuleNotFoundError, ValueError):
        return False


def _resolve_app_module(entry: str) -> str | None:
    """
    Resolve an INSTALLED_APPS entry (module path or AppConfig dotted path)
    to its app module path without initializing Django's app registry.
    """
    if not isinstance(entry, str) or not entry:
        return None
    if _module_exists(entry):
        return entry
    if "." not in entry:
        return None

    module_path, attr = entry.rsplit(".", 1)
    if not _module_exists(module_path):
        return None
    try:
        mod = importlib.import_module(module_path)
    except Exception:
        return None

    cls = getattr(mod, attr, None)
    if cls is None:
        return None
    name = getattr(cls, "name", None)
    if isinstance(name, str) and name:
        return name
    return module_path.rpartition(".")[0] or module_path


# Transitional until #192/#193: keep core and auth defaults working while
# individual apps migrate their wiring into AppSettings.update_settings().
def _apply_transitional_defaults(settings: dict[str, Any]) -> None:
    # Transitional until #192 (basiclive.core.{lims,api,acl,crm,schedule,notebooks,publications})
    AppSettings.set_defaults(
        settings,
        {
            "AUTH_USER_MODEL": "lims.User",
            "BASICLIVE_ICON_BACKEND": "basiclive.core.lims.icons.ThemifyBackend",
        },
    )
    AppSettings.merge_dict(
        settings,
        "REST_FRAMEWORK",
        {
            "DEFAULT_AUTHENTICATION_CLASSES": (
                "rest_framework_simplejwt.authentication.JWTAuthentication",
            ),
        },
    )
    AppSettings.merge_dict(
        settings,
        "SIMPLE_JWT",
        {
            # "X-Access-Token" works better as it's not removed by earlier middleware in the client request
            "AUTH_HEADER_NAME": "HTTP_X_ACCESS_TOKEN",
            "ACCESS_TOKEN_LIFETIME": timedelta(days=7),
            "REFRESH_TOKEN_LIFETIME": timedelta(days=365),
        },
    )

    lims_config = settings.get("BASICLIVE_LIMS")
    if not isinstance(lims_config, dict):
        lims_config = {}
    optional_apps = {
        "USE_ACL": "basiclive.core.acl",
        "USE_CRM": "basiclive.core.crm",
        "USE_SCHEDULE": "basiclive.core.schedule",
        "USE_NOTEBOOKS": "basiclive.core.notebooks",
        "USE_PUBLICATIONS": "basiclive.core.publications",
    }
    extra_apps = ["rest_framework"] + [
        app_name for toggle, app_name in optional_apps.items() if lims_config.get(toggle, True)
    ]
    AppSettings.update_list(settings, "INSTALLED_APPS", extra_apps)

    installed = settings.get("INSTALLED_APPS", ())
    if "basiclive.core.acl" in installed:
        AppSettings.update_list(
            settings,
            "MIDDLEWARE",
            ["basiclive.core.acl.middleware.TrustedAccessMiddleware"],
            prepend=True,
        )
    AppSettings.update_list(
        settings,
        "MIDDLEWARE",
        ["basiclive.core.lims.middleware.ProjectContextMiddleware"],
    )
    AppSettings.update_list(
        settings,
        "MIDDLEWARE",
        ["basiclive.core.api.middleware.APIAuthenticationMiddleware"],
        before="basiclive.core.lims.middleware.ProjectContextMiddleware",
    )

    # Transitional until #193 (basiclive.auth.{ldap,cas})
    if "basiclive.auth.ldap" in installed:
        AppSettings.update_list(
            settings,
            "AUTHENTICATION_BACKENDS",
            ["django_python3_ldap.auth.LDAPBackend"],
            default=["django.contrib.auth.backends.ModelBackend"],
        )
        AppSettings.set_defaults(
            settings,
            {"LDAP_AUTH_CLEAN_USER_DATA": "basiclive.auth.ldap.utils.clean_user_data"},
        )
    if "basiclive.auth.cas" in installed:
        AppSettings.update_list(
            settings,
            "AUTHENTICATION_BACKENDS",
            ["django_cas_ng.backends.CASBackend"],
            default=["django.contrib.auth.backends.ModelBackend"],
        )


def configure(settings: dict[str, Any]) -> None:
    """
    Called from the bottom of Django settings.py. Runs a 3-phase configuration
    orchestrator:
      1. Load ``local.settings`` (if present) into ``settings``.
      2. Configure base framework settings via ``basiclive.utils.conf.settings``.
      3. Discover and run ``<app>.conf.settings.configure(settings)`` across
         ``INSTALLED_APPS`` until a fixed point is reached.

    :param settings: settings dictionary, use ``globals()`` from within ``settings.py``
    """
    # Phase 1: Load local.settings overrides first so app hooks see them
    try:
        local_settings = importlib.import_module("local.settings")
    except ModuleNotFoundError as exc:
        if exc.name not in ("local", "local.settings"):
            raise
        print("local.settings not found, using default settings")
    else:
        settings.update(
            {
                key: val
                for key, val in vars(local_settings).items()
                if not key.startswith("_") and not callable(val)
            }
        )

    # Phase 2: Apply base framework configuration from basiclive.utils.conf
    utils_conf.settings.configure(settings)
    configured: set[str] = {"basiclive.utils"}

    # Transitional until #192/#193
    _apply_transitional_defaults(settings)

    # Phase 3: Fixed-point discovery across INSTALLED_APPS
    while True:
        progressed = False
        for entry in list(settings.get("INSTALLED_APPS", ())):
            app_module = _resolve_app_module(entry)
            if not app_module or app_module in configured:
                continue
            configured.add(app_module)
            progressed = True

            conf_module_name = f"{app_module}.conf"
            if not _module_exists(conf_module_name):
                continue
            conf_mod = importlib.import_module(conf_module_name)
            app_settings = getattr(conf_mod, "settings", None)
            if isinstance(app_settings, AppSettings):
                app_settings.configure(settings)
        if not progressed:
            break
