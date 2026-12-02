# Per-App Django Configuration via `AppSettings` in `conf.py`

**Status**: Proposed (supersedes [ADR-0027](0027-simplified-django-configuration-via-utils-configure.md))

ADR-0027 centralized Django instance wiring inside `basiclive.utils.configure(globals())`, eliminating boilerplate from downstream `settings.py` files. However, keeping every app's `INSTALLED_APPS`, `MIDDLEWARE`, `AUTHENTICATION_BACKENDS`, and third-party settings (`REST_FRAMEWORK`, `SIMPLE_JWT`, `LDAP_AUTH_*`, `CAS_*`) hardcoded in `basiclive/utils/__init__.py` created a central bottleneck: adding new apps (such as `basiclive.auth.keycloak` or facility-specific downstream apps) required editing `basiclive.utils`, and destructive `settings.update(...)` calls prevented pre-`configure` overrides in `settings.py`.

We decided to generalize `basiclive.utils.configure(settings)` into a 3-phase orchestrator that discovers and delegates global-settings updates to each installed app's `conf.py` module via `AppSettings`:

## Decision

1. **`AppSettings` Template Method & Pre-Django Evaluation (`basiclive/utils/conf.py`)**:
   - Subclasses override `update_settings(self, global_settings: dict[str, Any]) -> None` (base no-op).
   - Public entrypoint `configure(self, global_settings: dict[str, Any]) -> None` binds `self` via `bind(global_settings)` (a pure shallow copy whose `_source` points at `global_settings` instead of `django.conf.settings`) and delegates to `update_settings(global_settings)`. This prevents accidental reads of uninitialized `django.conf.settings` during `settings.py` import and keeps runtime `@override_settings` behavior intact.
   - Constructor adds keyword-only `namespace: str | None = None` (defaulting to `BASICLIVE_<PREFIX>`) and `aliases: Sequence[str] = ()` (replacing hardcoded `LDAP`/`CAS` fallbacks), enabling downstream apps to participate with custom namespaces.
   - Three non-destructive helper methods on `AppSettings` enforce consistent override precedence where explicit user settings in `settings.py` or `local/settings.py` always win:
     - `set_defaults(global_settings, mapping)`: `setdefault` semantics with `deepcopy` of defaults; preserves explicit `None`.
     - `merge_dict(global_settings, key, defaults)`: recursive dict merge that fills missing subkeys (deepcopied) while leaving user-defined scalars and lists untouched.
     - `update_list(global_settings, key, items, *, prepend=False, before=None, after=None, default=None)`: deduplicating ordered-list update preserving user placement, normalizing tuples to lists, and falling back to `append` when a `before`/`after` anchor is absent.

2. **3-Phase Orchestrator Lifecycle (`basiclive.utils.configure`)**:
   - **Phase 1**: Import `local.settings` (if present) into `settings` first, so environment overrides beat base `settings.py` and are visible to all app `conf.py` hooks.
   - **Phase 2**: Invoke `basiclive.utils.conf.settings.configure(settings)` (registering base framework apps, resolving `BASICLIVE_AUTH_PROVIDERS`, and applying non-destructive framework defaults for static/media roots, Crispy, CSP, and ReportCraft functions/mixins) and mark `'basiclive.utils'` as configured.
   - **Phase 3**: Run a fixed-point loop over `settings["INSTALLED_APPS"]` tracking `configured: set[str]`. Resolve both dotted module paths and `AppConfig` dotted paths via `importlib.util.find_spec` without initializing Django's app registry. Skip missing `<app>.conf` modules silently, import existing ones (letting real import/syntax errors propagate loudly), and invoke `conf.settings.configure(settings)` whenever `isinstance(conf.settings, AppSettings)`.

3. **Activation Model & Per-App Ownership**:
   - **`BASICLIVE_AUTH_PROVIDERS`**: Retained in `basiclive.utils.conf` as shorthand mapping short names without `.` to `basiclive.auth.<provider>` (and passing dotted paths through as-is) into `INSTALLED_APPS`. Direct `INSTALLED_APPS` entries work identically.
   - **`OPTIONAL_APPS` (`basiclive.core.lims.conf`)**: Moved alongside `USE_*` defaults in `LimsSettings`, including `USE_ACL` (default `True`). Newly added apps are automatically discovered and configured by Phase 3's fixed-point loop.
   - **`REPORTCRAFT_APPS`**: Each ReportCraft-enabled app (`lims`, `acl`, `crm`, `schedule`, `notebooks`, `publications`) registers its own label via `update_list`, keeping `REPORTCRAFT_APPS` accurate when optional apps are disabled.
   - **Middleware ordering**: Enforced via `INSTALLED_APPS` order plus `update_list` positioning (`TrustedAccessMiddleware` prepended at index 0; `APIAuthenticationMiddleware` inserted `before=ProjectContextMiddleware`; `CASMiddleware` inserted `after=AuthenticationMiddleware`).

## Consequences

- **Locality & Extensibility**: Each BasicLIVE app and any downstream facility app owns its third-party Django wiring alongside its `DEFAULTS` in `<app>/conf.py`; `basiclive/utils/__init__.py` no longer changes when new apps or auth providers are added.
- **Predictable Precedence**: Loading `local.settings` first and applying all framework/app wiring non-destructively ensures explicit deployment overrides in either `settings.py` or `local/settings.py` always win while keeping simplified `BASICLIVE_*` configuration effortless.
- **Safe Failure Modes**: Using `find_spec` before importing `<app>.conf` prevents silently swallowing broken imports inside real `conf.py` modules, and fixed-point tracking guarantees idempotency and cycle safety.
