from typing import Any

from basiclive.utils.conf import AppSettings

DEFAULTS: dict[str, Any] = {}


class CrmSettings(AppSettings):
    def update_settings(self, global_settings: dict[str, Any]) -> None:
        self.update_list(global_settings, "REPORTCRAFT_APPS", ["crm"])


settings = CrmSettings("CRM", DEFAULTS)
