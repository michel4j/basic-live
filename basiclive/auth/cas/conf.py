from typing import Any

from basiclive.utils.conf import AppSettings

DEFAULTS: dict[str, Any] = {
    "SERVER_URL": "https://cas-test.clsi.ca/",
    "VERSION": 3,
    "SERVICE_DESCRIPTION": "LIVE",
    "LOGOUT_COMPLETELY": True,
    "VERIFY_SSL_CERTIFICATE": True,
    "CREATE_USER": True,
    "REDIRECT_URL": "/",
    "ADMIN_PREFIX": "/admin/",
    "ADMIN_REDIRECT": True,
    "CHECK_NEXT": True,
    "STORE_NEXT": True,
    "FORCE_SSL_SERVICE": False,
    "LOGIN_URL_NAME": "login",
    "LOGOUT_URL_NAME": "logout",
    "RENAME_ATTRIBUTES": {
        "cn": "first_name",
        "sn": "last_name",
        "mail": "email",
    }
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
                "CAS_VERSION": self.VERSION,
                "CAS_SERVICE_DESCRIPTION": self.SERVICE_DESCRIPTION,
                "CAS_LOGOUT_COMPLETELY": self.LOGOUT_COMPLETELY,
                "CAS_VERIFY_SSL_CERTIFICATE":  self.VERIFY_SSL_CERTIFICATE,
                "CAS_CREATE_USER": self.CREATE_USER,
                "CAS_ADMIN_PREFIX": self.ADMIN_PREFIX,
                "CAS_CHECK_NEXT": self.CHECK_NEXT,
                "CAS_FORCE_SSL_SERVICE_URL": self.FORCE_SSL_SERVICE,
                "CAS_STORE_NEXT": self.STORE_NEXT,
                "CAS_REDIRECT_URL": self.REDIRECT_URL,
                "CAS_ADMIN_REDIRECT": self.ADMIN_REDIRECT,
                "CAS_LOGIN_URL_NAME": self.LOGIN_URL_NAME,
                "CAS_LOGOUT_URL_NAME": self.LOGOUT_URL_NAME,
                "CAS_EXTRA_LOGIN_PARAMS": {'renew': True},
                "CAS_USERNAME_ATTRIBUTE": "cas:user",
                "CAS_RENEW": True,
                "CAS_PROXY_CALLBACK": None,
                "CAS_SESSION_FACTORY": None,
            },
        )


settings = CasSettings("CAS", DEFAULTS, aliases=("BASICLIVE_AUTH_CAS",))
