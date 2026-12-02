from typing import Any

from basiclive.utils.conf import AppSettings

DEFAULTS: dict[str, Any] = {
    "BASE_DN": "dc=demo1,dc=freeipa,dc=org",
    "SERVER_URI": "ipa.demo1.freeipa.org",
    "MANAGER_DN": None,
    "MANAGER_SECRET": None,
    "USER_TABLE": "ou=People",
    "USER_ROOT": "/home",
    "GROUP_TABLE": "ou=Groups",
    "USER_SHELL": "/bin/bash",
    "WORDS_DICTIONARY": "/usr/share/dict/words",
    "PASSPHRASE_SEPARATORS": " -/",
    "MANAGE_DIRECTORY": False,
    "SEND_EMAILS": False,
    "ADMIN_UIDS": [2000],
    "AUTH_URL": "ldap://ipa.demo1.freeipa.org:389",
    "AUTH_SEARCH_BASE": "ou=People,dc=demo1,dc=freeipa,dc=org",
    "AUTH_OBJECT_CLASS": "posixAccount",
    "AUTH_USER_LOOKUP_FIELDS": ("username",),
    "AUTH_USE_TLS": True,
    "AUTH_USER_FIELDS": {
        "username": "uid",
        "first_name": "givenName",
        "last_name": "sn",
        "email": "mail",
    },
    "AUTH_CLEAN_USER_DATA": "basiclive.auth.ldap.utils.clean_user_data",
}


class LdapSettings(AppSettings):
    """LDAP authentication and directory management settings."""

    def _is_explicitly_set(self, name: str) -> bool:
        user_settings = self._get_namespace(self._namespace)
        if not isinstance(user_settings, dict):
            for alias in self._aliases:
                candidate = self._get_namespace(alias)
                if isinstance(candidate, dict):
                    user_settings = candidate
                    break
        if not isinstance(user_settings, dict):
            return False
        prefixed = f"{self._prefix}_{name}"
        return name in user_settings or prefixed in user_settings

    def update_settings(self, global_settings: dict[str, Any]) -> None:
        self.update_list(global_settings, "INSTALLED_APPS", ["django_python3_ldap"])
        self.update_list(
            global_settings,
            "AUTHENTICATION_BACKENDS",
            ["django_python3_ldap.auth.LDAPBackend"],
            default=["django.contrib.auth.backends.ModelBackend"],
        )

        auth_url = (
            self.AUTH_URL
            if self._is_explicitly_set("AUTH_URL")
            else f"ldap://{self.SERVER_URI}:389"
        )
        search_base = (
            self.AUTH_SEARCH_BASE
            if self._is_explicitly_set("AUTH_SEARCH_BASE")
            else f"{self.USER_TABLE},{self.BASE_DN}"
        )

        self.set_defaults(
            global_settings,
            {
                "LDAP_AUTH_URL": auth_url,
                "LDAP_AUTH_SEARCH_BASE": search_base,
                "LDAP_AUTH_OBJECT_CLASS": self.AUTH_OBJECT_CLASS,
                "LDAP_AUTH_USER_LOOKUP_FIELDS": self.AUTH_USER_LOOKUP_FIELDS,
                "LDAP_AUTH_USE_TLS": self.AUTH_USE_TLS,
                "LDAP_AUTH_CLEAN_USER_DATA": self.AUTH_CLEAN_USER_DATA,
            },
        )
        self.merge_dict(global_settings, "LDAP_AUTH_USER_FIELDS", self.AUTH_USER_FIELDS)


settings = LdapSettings("LDAP", DEFAULTS, aliases=("BASICLIVE_AUTH_LDAP",))
