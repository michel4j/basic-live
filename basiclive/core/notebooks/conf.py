from typing import Any

from basiclive.utils.conf import AppSettings

DEFAULTS: dict[str, Any] = {
    "PAGE_SIZE": 10,
    "MAX_ENTRY_SIZE": 25 * 1024 * 1024,  # 25 MB
}


class NotebooksSettings(AppSettings):
    def update_settings(self, global_settings: dict[str, Any]) -> None:
        self.update_list(global_settings, "REPORTCRAFT_APPS", ["notebooks"])


settings = NotebooksSettings("NOTEBOOKS", DEFAULTS)
