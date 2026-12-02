from datetime import timedelta
from typing import Any

from basiclive.utils.conf import AppSettings

DEFAULTS: dict[str, Any] = {
    # "X-Access-Token" works better as it's not removed by earlier middleware in the client request
    "AUTH_HEADER_NAME": "HTTP_X_ACCESS_TOKEN",
    "ACCESS_TOKEN_LIFETIME": timedelta(days=7),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=365),
}


class ApiSettings(AppSettings):
    def update_settings(self, global_settings: dict[str, Any]) -> None:
        self.update_list(global_settings, "INSTALLED_APPS", ["rest_framework"])
        self.update_list(
            global_settings,
            "MIDDLEWARE",
            ["basiclive.core.api.middleware.APIAuthenticationMiddleware"],
            before="basiclive.core.lims.middleware.ProjectContextMiddleware",
        )
        self.merge_dict(
            global_settings,
            "REST_FRAMEWORK",
            {
                "DEFAULT_AUTHENTICATION_CLASSES": (
                    "rest_framework_simplejwt.authentication.JWTAuthentication",
                ),
            },
        )
        self.merge_dict(
            global_settings,
            "SIMPLE_JWT",
            {
                "AUTH_HEADER_NAME": self.AUTH_HEADER_NAME,
                "ACCESS_TOKEN_LIFETIME": self.ACCESS_TOKEN_LIFETIME,
                "REFRESH_TOKEN_LIFETIME": self.REFRESH_TOKEN_LIFETIME,
            },
        )


settings = ApiSettings("API", DEFAULTS)
