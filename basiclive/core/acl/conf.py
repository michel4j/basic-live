from typing import Any

from basiclive.utils.conf import AppSettings

DEFAULTS: dict[str, Any] = {
    "TRUSTED_IPS": ["127.0.0.1/32"],
    "TRUSTED_URLS": ['^/json', '^/api'],
    "TRUSTED_PROXIES": 2,
    "MAX_OPEN_AGE": 30  # Maximum time in days for connections to be open before they are closed automatically
}


class AclSettings(AppSettings):
    def update_settings(self, global_settings: dict[str, Any]) -> None:
        self.update_list(
            global_settings,
            "MIDDLEWARE",
            ["basiclive.core.acl.middleware.TrustedAccessMiddleware"],
            prepend=True,
        )
        self.update_list(global_settings, "REPORTCRAFT_APPS", ["acl"])


settings = AclSettings("ACL", DEFAULTS)
