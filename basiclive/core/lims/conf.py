from typing import Any

from basiclive.utils.conf import AppSettings

OPTIONAL_APPS: dict[str, str] = {
    "USE_ACL": "basiclive.core.acl",
    "USE_CRM": "basiclive.core.crm",
    "USE_SCHEDULE": "basiclive.core.schedule",
    "USE_NOTEBOOKS": "basiclive.core.notebooks",
    "USE_PUBLICATIONS": "basiclive.core.publications",
}

DEFAULTS: dict[str, Any] = {
    "APP_NAME": "BasicLIVE",
    "APP_VERSION": "0.0.0",
    "SUPPORT_EMAIL": "support@lightsource.ca",
    "USE_SCHEDULE": True,
    "USE_ACL": True,
    "USE_CRM": True,
    "USE_PUBLICATIONS": True,
    "USE_NOTEBOOKS": True,
    "DOWNLOAD_PROXY_URL": "http://basiclive.core-data/download",
    "MAX_CONTAINER_DEPTH": 2,
    "RESTRICT_DOWNLOADS": False,
    "KEEP_ACTIVITY_WEEKS": 104,  # 2 years
    "SIMULATED_SESSION_LIFETIME_DAYS": 30,  # 30 days
    "LOADER_SELECT_DURATION": 5 * 60,  # 5 minutes
    "RESTRUCTUREDTEXT_FILTER_SETTINGS": {},
    "SEND_EMAILS": False,
    "BASE_DIR": "/tmp",
    "PROJECT_PROVIDER": None,
}


class LimsSettings(AppSettings):
    def update_settings(self, global_settings: dict[str, Any]) -> None:
        self.set_defaults(
            global_settings,
            {
                "AUTH_USER_MODEL": "lims.User",
                "BASICLIVE_ICON_BACKEND": "basiclive.core.lims.icons.ThemifyBackend",
            },
        )
        enabled_optional = [
            app_name for toggle, app_name in OPTIONAL_APPS.items() if getattr(self, toggle)
        ]
        self.update_list(global_settings, "INSTALLED_APPS", enabled_optional)
        self.update_list(
            global_settings,
            "MIDDLEWARE",
            ["basiclive.core.lims.middleware.ProjectContextMiddleware"],
        )
        self.update_list(global_settings, "REPORTCRAFT_APPS", ["lims"])


settings = LimsSettings("LIMS", DEFAULTS)
