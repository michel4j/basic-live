import copy
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any, Self

from django.conf import settings as django_settings
from django.utils.csp import CSP


class AppSettings:
    """
    Dynamic configuration proxy for BasicLIVE applications.

    Resolves settings from a dictionary namespace in django.conf.settings
    (e.g., BASICLIVE_LIMS) with fallback to application defaults.
    Evaluates dynamically on each attribute access to ensure compatibility
    with Django's @override_settings in tests.

    Supports pre-Django evaluation via ``bind(global_settings)`` and
    per-app Django settings registration via ``configure(global_settings)``
    and ``update_settings(global_settings)``.
    """

    def __init__(
        self,
        prefix: str,
        defaults: dict[str, Any],
        *,
        namespace: str | None = None,
        aliases: Sequence[str] = (),
    ):
        """
        :param prefix: The application prefix for the settings dictionary,
                       e.g. 'LIMS' for settings.BASICLIVE_LIMS.
                       Can also be passed as a full name like 'BASICLIVE_LIMS'.
        :param defaults: Dictionary of default setting names and values.
        :param namespace: Optional explicit dictionary namespace name.
                          Defaults to ``BASICLIVE_<PREFIX>`` (or ``prefix`` as-is
                          if it already starts with ``BASICLIVE_``).
        :param aliases: Fallback dictionary namespace names checked in order
                        when the primary namespace is absent or not a ``dict``.
        """
        upper_prefix = prefix.upper()
        if not upper_prefix.startswith("BASICLIVE_"):
            raw_prefix = upper_prefix
            default_namespace = f"BASICLIVE_{raw_prefix}"
        else:
            raw_prefix = upper_prefix.removeprefix("BASICLIVE_")
            default_namespace = upper_prefix

        resolved_namespace = namespace if namespace is not None else default_namespace
        resolved_aliases = tuple(aliases)

        object.__setattr__(self, "_prefix", raw_prefix)
        object.__setattr__(self, "_namespace", resolved_namespace)
        object.__setattr__(self, "_aliases", resolved_aliases)
        object.__setattr__(self, "_defaults", dict(defaults))
        object.__setattr__(self, "_source", None)

    @property
    def namespace(self) -> str:
        return self._namespace

    @property
    def aliases(self) -> tuple[str, ...]:
        return self._aliases

    @property
    def defaults(self) -> dict[str, Any]:
        return self._defaults

    def __copy__(self) -> Self:
        clone = self.__class__.__new__(self.__class__)
        clone.__dict__.update(self.__dict__)
        return clone

    def bind(self, global_settings: Mapping[str, Any]) -> Self:
        """
        Return a shallow copy bound to ``global_settings`` instead of
        ``django.conf.settings``.

        Pure and thread-safe: does not mutate ``self`` and works for any
        subclass without re-running ``__init__``.
        """
        bound = copy.copy(self)
        object.__setattr__(bound, "_source", global_settings)
        return bound

    def configure(self, global_settings: dict[str, Any]) -> None:
        """
        Bind to ``global_settings`` and invoke ``update_settings`` to apply
        app-specific Django configuration prior to Django initialization.
        """
        self.bind(global_settings).update_settings(global_settings)

    def update_settings(self, global_settings: dict[str, Any]) -> None:
        """
        Hook for subclasses to register app-specific Django settings.
        Base implementation is a no-op.
        """

    @staticmethod
    def set_defaults(global_settings: dict[str, Any], mapping: Mapping[str, Any]) -> None:
        """
        Set default values for keys absent from ``global_settings`` using
        deep copies. Preserves explicit values including ``None``.
        """
        for key, value in mapping.items():
            if key not in global_settings:
                global_settings[key] = copy.deepcopy(value)

    @staticmethod
    def _merge_dict_recursive(target: dict[str, Any], defaults: Mapping[str, Any]) -> None:
        for subkey, value in defaults.items():
            if subkey not in target:
                target[subkey] = copy.deepcopy(value)
            elif isinstance(target[subkey], dict) and isinstance(value, dict):
                AppSettings._merge_dict_recursive(target[subkey], value)

    @staticmethod
    def merge_dict(global_settings: dict[str, Any], key: str, defaults: Mapping[str, Any]) -> None:
        """
        Recursively merge ``defaults`` into ``global_settings[key]``, filling
        only missing subkeys with deep copies. Recurses only when both existing
        and default values are ``dict``; never overwrites user scalar or list leaves.
        """
        if key not in global_settings:
            global_settings[key] = copy.deepcopy(dict(defaults))
            return
        existing = global_settings[key]
        if isinstance(existing, dict):
            AppSettings._merge_dict_recursive(existing, defaults)

    @staticmethod
    def update_list(
        global_settings: dict[str, Any],
        key: str,
        items: Iterable[Any],
        *,
        prepend: bool = False,
        before: Any = None,
        after: Any = None,
        default: Iterable[Any] | None = None,
    ) -> None:
        """
        Non-destructively update a list setting in ``global_settings[key]``.

        Initializes from ``list(default)`` or ``[]`` if absent, normalizes
        existing tuples/iterables to ``list``, skips items already present
        (preserving user position), and inserts new items according to
        ``prepend``, ``before``, ``after``, or default append (with missing
        ``before``/``after`` anchors falling back to append).
        """
        modes = sum([bool(prepend), before is not None, after is not None])
        if modes > 1:
            raise ValueError("Specify at most one of 'prepend', 'before', or 'after'.")

        if key not in global_settings:
            current: list[Any] = list(default) if default is not None else []
            global_settings[key] = current
        else:
            existing = global_settings[key]
            if isinstance(existing, list):
                current = existing
            else:
                current = list(existing)
                global_settings[key] = current

        to_add: list[Any] = []
        for item in items:
            if item not in current and item not in to_add:
                to_add.append(item)

        if not to_add:
            return

        if prepend:
            current[0:0] = to_add
        elif before is not None or after is not None:
            anchor, offset = (before, 0) if before is not None else (after, 1)
            try:
                idx = current.index(anchor) + offset
            except ValueError:
                current.extend(to_add)
            else:
                current[idx:idx] = to_add
        else:
            current.extend(to_add)

    def _get_namespace(self, name: str) -> Any:
        if self._source is not None:
            return self._source.get(name)
        return getattr(django_settings, name, None)

    def _get_user_settings(self) -> dict[str, Any] | None:
        user_settings = self._get_namespace(self._namespace)
        if isinstance(user_settings, dict):
            return user_settings
        for alias in self._aliases:
            candidate = self._get_namespace(alias)
            if isinstance(candidate, dict):
                return candidate
        return None

    def is_overridden(self, name: str) -> bool:
        """
        Return ``True`` if ``name`` (or its resolved default or prefixed key)
        is explicitly present in the active user settings dictionary.
        """
        resolved_name = self._resolve_name(name)
        if resolved_name is None:
            return False
        user_settings = self._get_user_settings()
        if user_settings is None:
            return False
        return (
            name in user_settings
            or resolved_name in user_settings
            or f"{self._prefix}_{resolved_name}" in user_settings
        )

    def _resolve_name(self, name: str) -> str | None:
        if not isinstance(name, str):
            return None
        if name in self._defaults:
            return name
        prefix_tag = f"{self._prefix}_"
        if name.startswith(prefix_tag):
            unprefixed = name[len(prefix_tag):]
            if unprefixed in self._defaults:
                return unprefixed
        else:
            prefixed = f"{prefix_tag}{name}"
            if prefixed in self._defaults:
                return prefixed
        return None

    def __getattr__(self, name: str) -> Any:
        if name.startswith("__") and name.endswith("__"):
            raise AttributeError(name)
        resolved_name = self._resolve_name(name)
        if resolved_name is None:
            raise AttributeError(f"Invalid setting '{name}' for '{self._namespace}'")

        user_settings = self._get_user_settings()
        if user_settings is not None:
            if name in user_settings:
                return user_settings[name]
            if resolved_name in user_settings:
                return user_settings[resolved_name]
            prefixed = f"{self._prefix}_{resolved_name}"
            if prefixed in user_settings:
                return user_settings[prefixed]

        return self._defaults[resolved_name]

    def __getitem__(self, name: str) -> Any:
        try:
            return getattr(self, name)
        except AttributeError as e:
            raise KeyError(str(e)) from e

    def get(self, name: str, default: Any = None) -> Any:
        try:
            return getattr(self, name)
        except AttributeError:
            return default

    def __iter__(self):
        return iter(self._defaults)

    def keys(self):
        return self._defaults.keys()

    def __contains__(self, name: str) -> bool:
        return self._resolve_name(name) is not None

    def __dir__(self):
        return sorted(set(super().__dir__()) | set(self._defaults.keys()))

    def __setattr__(self, name: str, value: Any):
        raise AttributeError(
            f"'{self.__class__.__name__}' object attributes are read-only. "
            f"Configure settings via django.conf.settings.{self._namespace} "
            f"or @override_settings."
        )

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__} namespace={self._namespace!r}>"


BASE_APPS: tuple[str, ...] = (
    "crispy_forms",
    "crispy_bootstrap5",
    "crisp_modals",
    "itemlist",
    "reportcraft",
    "basiclive.core.lims",
    "basiclive.core.api",
)

REPORTCRAFT_FUNCTIONS: list[str] = [
    "basiclive.utils.functions.String",
    "basiclive.utils.functions.JoinArray",
    "basiclive.utils.functions.ArrayLength",
    "reportcraft.functions.postgres.Join",
    "django.contrib.postgres.aggregates.ArrayAgg",
    "django.contrib.postgres.aggregates.JSONBAgg",
    "basiclive.utils.functions.ArrayItems",
    "basiclive.utils.functions.JSONAvg",
    "basiclive.utils.functions.AgeYears",
    "basiclive.utils.functions.AgeMonths",
    "basiclive.utils.functions.YearMonth",
    "basiclive.utils.functions.Quarter",
    "basiclive.utils.functions.RootValue",
    "basiclive.utils.functions.SubMin",
    "basiclive.utils.functions.SubMax",
    "basiclive.utils.functions.SubCount",
    "basiclive.utils.functions.SubAvg",
    "basiclive.utils.functions.SubSum",
    "basiclive.utils.functions.Shifts",
    "basiclive.utils.functions.BoolMap",
    "basiclive.utils.functions.TruncateWords",
]

REPORTCRAFT_MIXINS: dict[str, list[str]] = {
    "VIEW": ["basiclive.utils.mixins.StaffRequiredMixin"],
    "EDIT": ["basiclive.utils.mixins.AdminRequiredMixin"],
}

SECURE_CSP: dict[str, list[Any]] = {
    "default-src": [
        CSP.SELF,
        "https://cdn.jsdelivr.net",
        "https://cdnjs.cloudflare.com",
    ],
    "img-src": [
        "data:",
        CSP.SELF,
        "https://cdn.rcsb.org",
    ],
    "style-src": [
        CSP.SELF,
        CSP.UNSAFE_INLINE,
        "https://fonts.googleapis.com",
        "https://cdn.jsdelivr.net",
        "https://cdnjs.cloudflare.com",
    ],
    "font-src": [
        CSP.SELF,
        "https://fonts.gstatic.com",
    ],
    "script-src": [
        CSP.UNSAFE_INLINE,
        CSP.UNSAFE_EVAL,
        CSP.SELF,
        "https://cdn.jsdelivr.net",
        "https://cdnjs.cloudflare.com",
    ],
    "frame-src": [
        CSP.NONE,
    ],
}


def resolve_auth_provider(provider: str) -> str:
    """Resolve an auth provider shorthand (e.g. 'cas') or dotted path to an app path."""
    return provider if "." in provider else f"basiclive.auth.{provider}"


class UtilsSettings(AppSettings):
    """Framework-level BasicLIVE settings and Phase 2 base registration."""

    def update_settings(self, global_settings: dict[str, Any]) -> None:
        auth_apps = [
            resolve_auth_provider(provider)
            for provider in global_settings.get("BASICLIVE_AUTH_PROVIDERS") or ()
        ]
        self.update_list(global_settings, "INSTALLED_APPS", [*BASE_APPS, *auth_apps])

        defaults: dict[str, Any] = {
            "CRISPY_ALLOWED_TEMPLATE_PACKS": "bootstrap5",
            "CRISPY_TEMPLATE_PACK": "bootstrap5",
            "LOGIN_URL": "login",
            "LOGOUT_URL": "logout",
        }
        base_dir = global_settings.get("BASE_DIR")
        if base_dir is not None:
            base_path = Path(base_dir)
            defaults["STATIC_ROOT"] = base_path / "static"
            defaults["MEDIA_ROOT"] = base_path / "local" / "media"
        self.set_defaults(global_settings, defaults)

        project_dir = global_settings.get("PROJECT_DIR")
        if project_dir is not None:
            project_statics = Path(project_dir) / "static"
            self.update_list(
                global_settings,
                "STATICFILES_DIRS",
                [project_statics, project_statics / "assets"],
            )

        self.merge_dict(global_settings, "SECURE_CSP", SECURE_CSP)
        self.merge_dict(global_settings, "REPORTCRAFT_MIXINS", REPORTCRAFT_MIXINS)
        self.update_list(global_settings, "REPORTCRAFT_FUNCTIONS", REPORTCRAFT_FUNCTIONS)


DEFAULTS: dict[str, Any] = {
    "TRUSTED_PROXIES": 2,
    "PDF_TEMP_PREFIX": "render_pdf-",
    "PDF_CACHE_PREFIX": "render-pdf",
    "PDF_CACHE_TIMEOUT": 30,
}

settings = UtilsSettings("UTILS", DEFAULTS)
