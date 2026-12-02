from typing import Any

from basiclive.utils.conf import AppSettings

DEFAULTS: dict[str, Any] = {
    "HOURS_PER_SHIFT": 8,
    "SCHEDULE_PROVIDER": None,
    "MIN_SUPPORT_HOUR": 0,
    "MAX_SUPPORT_HOUR": 24,
    "APP_NAME": "basiclive",
    "FROM_EMAIL": "sender@no-reply.ca",
    "USE_PUBLICATIONS": True,
}


class ScheduleSettings(AppSettings):
    def update_settings(self, global_settings: dict[str, Any]) -> None:
        self.update_list(global_settings, "REPORTCRAFT_APPS", ["schedule"])


settings = ScheduleSettings("SCHEDULE", DEFAULTS)
