from typing import Any

from basiclive.utils.conf import AppSettings

DEFAULTS: dict[str, Any] = {
    "SERVER_URL": "https://cas-test.clsi.ca/",
    "SERVICE_DESCRIPTION": "LIVE",
    "LOGOUT_COMPLETELY": True,
    "CREATE_USER": True,
    "REDIRECT_URL": "login",
    "LOGIN_URL_NAME": "login",
    "LOGOUT_URL_NAME": "logout",
}

class CasSettings(AppSettings):
    """CAS authentication settings."""

    def update_settings(self, global_settings: dict[str, Any]) -> None:
        self.update_list(global_settings, "INSTALLED_APPS", ["django_cas_ng"])
        self.update_list(
            global_settings,
            "MIDDLEWARE",
            ["django_cas_ng.middleware.CASMiddleware"],
            after="django.contrib.auth.middleware.AuthenticationMiddleware",
        )
        self.update_list(
            global_settings,
            "AUTHENTICATION_BACKENDS",
            ["django_cas_ng.backends.CASBackend"],
            default=["django.contrib.auth.backends.ModelBackend"],
        )
        self.set_defaults(
            global_settings,
            {
                "CAS_SERVER_URL": self.SERVER_URL,
                "CAS_SERVICE_DESCRIPTION": self.SERVICE_DESCRIPTION,
                "CAS_LOGOUT_COMPLETELY": self.LOGOUT_COMPLETELY,
                "CAS_CREATE_USER": self.CREATE_USER,
                "CAS_REDIRECT_URL": self.REDIRECT_URL,
                "CAS_LOGIN_URL_NAME": self.LOGIN_URL_NAME,
                "CAS_LOGOUT_URL_NAME": self.LOGOUT_URL_NAME,
            },
        )


settings = CasSettings("CAS", DEFAULTS, aliases=("BASICLIVE_AUTH_CAS",))
