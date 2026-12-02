import unittest
from typing import Any

from django.test import RequestFactory, SimpleTestCase, override_settings

from basiclive.utils.conf import AppSettings, settings as utils_settings
from basiclive.utils.functions import get_hours_per_shift
from basiclive.utils.mixins import CACHE_PREFIX, CACHE_TIMEOUT, TEMP_PREFIX
from basiclive.utils.network import get_client_address, get_trusted_proxies


class UtilsConfTests(SimpleTestCase):
    def setUp(self):
        self.factory = RequestFactory()

    def test_default_settings(self):
        self.assertEqual(utils_settings.TRUSTED_PROXIES, 2)
        self.assertEqual(utils_settings.PDF_TEMP_PREFIX, "render_pdf-")
        self.assertEqual(utils_settings.PDF_CACHE_PREFIX, "render-pdf")
        self.assertEqual(utils_settings.PDF_CACHE_TIMEOUT, 30)

        # Mixin module-level exports
        self.assertEqual(TEMP_PREFIX, "render_pdf-")
        self.assertEqual(CACHE_PREFIX, "render-pdf")
        self.assertEqual(CACHE_TIMEOUT, 30)

    def test_override_via_basiclive_utils(self):
        with override_settings(
            BASICLIVE_UTILS={
                "TRUSTED_PROXIES": 4,
                "PDF_TEMP_PREFIX": "custom_temp-",
                "PDF_CACHE_PREFIX": "custom_cache",
                "PDF_CACHE_TIMEOUT": 120,
            }
        ):
            self.assertEqual(utils_settings.TRUSTED_PROXIES, 4)
            self.assertEqual(utils_settings.PDF_TEMP_PREFIX, "custom_temp-")
            self.assertEqual(utils_settings.PDF_CACHE_PREFIX, "custom_cache")
            self.assertEqual(utils_settings.PDF_CACHE_TIMEOUT, 120)

        # Restores to defaults
        self.assertEqual(utils_settings.TRUSTED_PROXIES, 2)
        self.assertEqual(utils_settings.PDF_TEMP_PREFIX, "render_pdf-")

    def test_trusted_proxies_resolution_hierarchy(self):
        # Default
        self.assertEqual(get_trusted_proxies(), 2)

        # When set in BASICLIVE_ACL
        with override_settings(BASICLIVE_ACL={"TRUSTED_PROXIES": 5}):
            self.assertEqual(get_trusted_proxies(), 5)

        # Restores
        self.assertEqual(get_trusted_proxies(), 2)

    def test_get_client_address(self):
        # Direct remote address
        req1 = self.factory.get("/", REMOTE_ADDR="198.51.100.1")
        self.assertEqual(get_client_address(req1), "198.51.100.1")

        # Forwarded for header (default depth 2: selects second from right)
        req2 = self.factory.get(
            "/",
            REMOTE_ADDR="10.0.0.1",
            HTTP_X_FORWARDED_FOR="203.0.113.195, 70.41.3.18, 150.172.238.178",
        )
        self.assertEqual(get_client_address(req2), "70.41.3.18")

        # Forwarded for with custom depth via BASICLIVE_ACL
        with override_settings(BASICLIVE_ACL={"TRUSTED_PROXIES": 1}):
            self.assertEqual(get_client_address(req2), "150.172.238.178")

    def test_functions_hours_per_shift_resolution(self):
        # Default
        self.assertEqual(get_hours_per_shift(), 8)

        # Overridden in schedule
        with override_settings(BASICLIVE_SCHEDULE={"HOURS_PER_SHIFT": 12}):
            self.assertEqual(get_hours_per_shift(), 12)

        self.assertEqual(get_hours_per_shift(), 8)


class AppSettingsBindAndConfigureTests(SimpleTestCase):
    def test_bind_purity_and_isolation_from_django_settings(self):
        conf = AppSettings("BINDTEST", {"HOST": "default.local", "PORT": 8000})

        with override_settings(BASICLIVE_BINDTEST={"HOST": "django.local", "PORT": 9000}):
            # Unbound reads django.conf.settings
            self.assertEqual(conf.HOST, "django.local")
            self.assertEqual(conf.PORT, 9000)

            # Bound to empty mapping must NOT fall back to django.conf.settings
            bound_empty = conf.bind({})
            self.assertIsNot(bound_empty, conf)
            self.assertEqual(bound_empty.HOST, "default.local")
            self.assertEqual(bound_empty.PORT, 8000)

            # Bound to populated mapping reads only from that mapping
            bound_custom = conf.bind({"BASICLIVE_BINDTEST": {"HOST": "bound.local"}})
            self.assertEqual(bound_custom.HOST, "bound.local")
            self.assertEqual(bound_custom.PORT, 8000)

            # Original remains pure and unbound
            self.assertEqual(conf.HOST, "django.local")
            self.assertEqual(conf.PORT, 9000)

            # Bound instance remains read-only
            with self.assertRaises(AttributeError):
                bound_custom.HOST = "mutated"

    def test_bind_preserves_subclass_without_rerunning_init(self):
        init_calls = 0

        class CustomAppSettings(AppSettings):
            def __init__(self):
                nonlocal init_calls
                init_calls += 1
                super().__init__("SUBTEST", {"ENABLED": False})

        conf = CustomAppSettings()
        self.assertEqual(init_calls, 1)

        bound = conf.bind({"BASICLIVE_SUBTEST": {"ENABLED": True}})
        self.assertIsInstance(bound, CustomAppSettings)
        self.assertEqual(init_calls, 1)
        self.assertIs(bound.ENABLED, True)
        self.assertIs(conf.ENABLED, False)

    def test_configure_base_is_noop(self):
        conf = AppSettings("NOOP", {"KEY": "val"})
        gs: dict[str, Any] = {"EXISTING": 1}
        conf.configure(gs)
        self.assertEqual(gs, {"EXISTING": 1})

    def test_configure_delegates_to_update_settings_with_bound_self(self):
        observed_bound_state: list[bool] = []

        class FeatureSettings(AppSettings):
            def update_settings(self, global_settings: dict[str, Any]) -> None:
                observed_bound_state.append(self._source is global_settings)
                if self.ENABLE_FEATURE:
                    self.update_list(global_settings, "INSTALLED_APPS", ["feature.app"])
                self.set_defaults(global_settings, {"FEATURE_MODE": self.MODE})

        conf = FeatureSettings("FEAT", {"ENABLE_FEATURE": False, "MODE": "standard"})

        with override_settings(BASICLIVE_FEAT={"ENABLE_FEATURE": False, "MODE": "from_django"}):
            gs: dict[str, Any] = {
                "BASICLIVE_FEAT": {"ENABLE_FEATURE": True, "MODE": "from_globals"},
                "INSTALLED_APPS": ["core.app"],
            }
            conf.configure(gs)

            self.assertEqual(observed_bound_state, [True])
            self.assertEqual(gs["INSTALLED_APPS"], ["core.app", "feature.app"])
            self.assertEqual(gs["FEATURE_MODE"], "from_globals")

            # Original instance remains unbound after configure()
            self.assertIsNone(conf._source)
            self.assertEqual(conf.MODE, "from_django")


class AppSettingsNamespaceAndAliasesTests(SimpleTestCase):
    def test_custom_namespace_runtime_and_bound(self):
        conf = AppSettings("FACILITY", {"BEAMLINE": "08ID-1"}, namespace="CUSTOM_FACILITY_CONF")
        self.assertEqual(conf.namespace, "CUSTOM_FACILITY_CONF")
        self.assertEqual(conf.BEAMLINE, "08ID-1")

        with override_settings(CUSTOM_FACILITY_CONF={"BEAMLINE": "08B1-1"}):
            self.assertEqual(conf.BEAMLINE, "08B1-1")

        bound = conf.bind({"CUSTOM_FACILITY_CONF": {"BEAMLINE": "bound-bl"}})
        self.assertEqual(bound.BEAMLINE, "bound-bl")

    def test_aliases_precedence_runtime(self):
        conf = AppSettings(
            "MYAUTH",
            {"SERVER": "default", "TIMEOUT": 10},
            aliases=("LEGACY_AUTH_1", "LEGACY_AUTH_2"),
        )
        self.assertEqual(conf.aliases, ("LEGACY_AUTH_1", "LEGACY_AUTH_2"))

        # Primary wins over aliases when primary is a dict
        with override_settings(
            BASICLIVE_MYAUTH={"SERVER": "primary"},
            LEGACY_AUTH_1={"SERVER": "alias1", "TIMEOUT": 20},
            LEGACY_AUTH_2={"SERVER": "alias2", "TIMEOUT": 30},
        ):
            self.assertEqual(conf.SERVER, "primary")
            # Does not fall through to alias when primary is a valid dict
            self.assertEqual(conf.TIMEOUT, 10)

        # Falls back to first alias dict when primary is absent
        with override_settings(
            LEGACY_AUTH_1={"SERVER": "alias1"},
            LEGACY_AUTH_2={"SERVER": "alias2"},
        ):
            self.assertEqual(conf.SERVER, "alias1")

        # Skips non-dict primary and non-dict first alias to reach second alias
        with override_settings(
            BASICLIVE_MYAUTH="not-a-dict",
            LEGACY_AUTH_1=None,
            LEGACY_AUTH_2={"SERVER": "alias2"},
        ):
            self.assertEqual(conf.SERVER, "alias2")

    def test_aliases_precedence_bound(self):
        conf = AppSettings(
            "MYAUTH",
            {"SERVER": "default"},
            aliases=("LEGACY_AUTH_1", "LEGACY_AUTH_2"),
        )

        # Primary wins
        bound1 = conf.bind({
            "BASICLIVE_MYAUTH": {"SERVER": "primary"},
            "LEGACY_AUTH_1": {"SERVER": "alias1"},
        })
        self.assertEqual(bound1.SERVER, "primary")

        # Absent primary -> first alias
        bound2 = conf.bind({
            "LEGACY_AUTH_1": {"SERVER": "alias1"},
            "LEGACY_AUTH_2": {"SERVER": "alias2"},
        })
        self.assertEqual(bound2.SERVER, "alias1")

        # Non-dict primary & first alias -> second alias
        bound3 = conf.bind({
            "BASICLIVE_MYAUTH": 123,
            "LEGACY_AUTH_1": ["not", "a", "dict"],
            "LEGACY_AUTH_2": {"SERVER": "alias2"},
        })
        self.assertEqual(bound3.SERVER, "alias2")

        # Bound with empty dict ignores runtime aliases in django.conf.settings
        with override_settings(LEGACY_AUTH_1={"SERVER": "runtime-alias"}):
            self.assertEqual(conf.bind({}).SERVER, "default")

    def test_no_implicit_aliases_for_ldap_or_cas(self):
        ldap_conf = AppSettings("LDAP", {"URL": "ldap://default"})
        cas_conf = AppSettings("CAS", {"URL": "https://default"})
        self.assertEqual(ldap_conf.aliases, ())
        self.assertEqual(cas_conf.aliases, ())
        self.assertEqual(
            ldap_conf.bind({"BASICLIVE_AUTH_LDAP": {"URL": "ldap://ignored"}}).URL,
            "ldap://default",
        )
        self.assertEqual(
            cas_conf.bind({"BASICLIVE_AUTH_CAS": {"URL": "https://ignored"}}).URL,
            "https://default",
        )

    def test_is_overridden_runtime_bound_and_aliases(self):
        conf = AppSettings(
            "MYAUTH",
            {"SERVER": "default", "TIMEOUT": 10, "MYAUTH_FLAG": False},
            aliases=("LEGACY_AUTH_1", "LEGACY_AUTH_2"),
        )

        # Unset at runtime
        self.assertFalse(conf.is_overridden("SERVER"))
        self.assertFalse(conf.is_overridden("TIMEOUT"))
        self.assertFalse(conf.is_overridden("UNKNOWN"))

        # Runtime primary namespace: unprefixed, prefixed, explicit None, unknown
        with override_settings(
            BASICLIVE_MYAUTH={
                "SERVER": None,
                "MYAUTH_TIMEOUT": 20,
                "FLAG": True,
                "UNKNOWN": "ignored",
            }
        ):
            self.assertTrue(conf.is_overridden("SERVER"))
            self.assertTrue(conf.is_overridden("MYAUTH_SERVER"))
            self.assertTrue(conf.is_overridden("TIMEOUT"))
            self.assertTrue(conf.is_overridden("MYAUTH_TIMEOUT"))
            self.assertTrue(conf.is_overridden("FLAG"))
            self.assertFalse(conf.is_overridden("UNKNOWN"))

        # Runtime alias fallback when primary absent or non-dict
        with override_settings(
            BASICLIVE_MYAUTH="not-a-dict",
            LEGACY_AUTH_1=None,
            LEGACY_AUTH_2={"SERVER": "alias2"},
        ):
            self.assertTrue(conf.is_overridden("SERVER"))
            self.assertFalse(conf.is_overridden("TIMEOUT"))

        # Bound: primary wins over alias and is isolated from django.conf.settings
        with override_settings(BASICLIVE_MYAUTH={"TIMEOUT": 99}):
            bound_primary = conf.bind({
                "BASICLIVE_MYAUTH": {"SERVER": "bound"},
                "LEGACY_AUTH_1": {"TIMEOUT": 30},
            })
            self.assertTrue(bound_primary.is_overridden("SERVER"))
            self.assertFalse(bound_primary.is_overridden("TIMEOUT"))

            # Bound alias fallback
            bound_alias = conf.bind({
                "LEGACY_AUTH_1": {"MYAUTH_TIMEOUT": 30},
            })
            self.assertFalse(bound_alias.is_overridden("SERVER"))
            self.assertTrue(bound_alias.is_overridden("TIMEOUT"))
            self.assertTrue(bound_alias.is_overridden("MYAUTH_TIMEOUT"))

            # Bound empty mapping does not leak runtime settings
            bound_empty = conf.bind({})
            self.assertFalse(bound_empty.is_overridden("TIMEOUT"))


class AppSettingsHelperTests(SimpleTestCase):
    def test_set_defaults_preserves_existing_including_none_and_deepcopies(self):
        source_list = ["a", "b"]
        source_dict = {"nested": [1]}
        gs: dict[str, Any] = {
            "EXPLICIT_NONE": None,
            "EXPLICIT_FALSE": False,
            "EXPLICIT_ZERO": 0,
            "EXPLICIT_EMPTY": "",
        }
        defaults = {
            "EXPLICIT_NONE": "should-not-overwrite",
            "EXPLICIT_FALSE": True,
            "EXPLICIT_ZERO": 42,
            "EXPLICIT_EMPTY": "non-empty",
            "NEW_LIST": source_list,
            "NEW_DICT": source_dict,
        }

        AppSettings.set_defaults(gs, defaults)

        self.assertIsNone(gs["EXPLICIT_NONE"])
        self.assertIs(gs["EXPLICIT_FALSE"], False)
        self.assertEqual(gs["EXPLICIT_ZERO"], 0)
        self.assertEqual(gs["EXPLICIT_EMPTY"], "")
        self.assertEqual(gs["NEW_LIST"], ["a", "b"])
        self.assertEqual(gs["NEW_DICT"], {"nested": [1]})

        # Deepcopy isolation
        gs["NEW_LIST"].append("c")
        gs["NEW_DICT"]["nested"].append(2)
        self.assertEqual(source_list, ["a", "b"])
        self.assertEqual(source_dict, {"nested": [1]})

    def test_merge_dict_recursive_and_non_destructive(self):
        default_cfg = {
            "A": 1,
            "B": {"x": 10, "y": {"deep": [1, 2]}, "z": 30},
            "LIST_KEY": ["default1", "default2"],
            "DICT_VS_SCALAR": {"k": "v"},
        }
        gs: dict[str, Any] = {
            "CFG": {
                "A": 99,
                "B": {"x": 20, "y": {"existing": True}},
                "LIST_KEY": ["user_only"],
                "DICT_VS_SCALAR": "user_scalar",
                "EXTRA": "keep",
            }
        }

        AppSettings.merge_dict(gs, "CFG", default_cfg)

        self.assertEqual(
            gs["CFG"],
            {
                "A": 99,
                "B": {"x": 20, "y": {"existing": True, "deep": [1, 2]}, "z": 30},
                "LIST_KEY": ["user_only"],
                "DICT_VS_SCALAR": "user_scalar",
                "EXTRA": "keep",
            },
        )

        # Deepcopy isolation on merged nested defaults
        gs["CFG"]["B"]["y"]["deep"].append(3)
        self.assertEqual(default_cfg["B"]["y"]["deep"], [1, 2])

    def test_merge_dict_absent_key_and_non_dict_existing(self):
        defaults = {"NESTED": {"items": [1]}}
        gs: dict[str, Any] = {}
        AppSettings.merge_dict(gs, "NEW_CFG", defaults)
        self.assertEqual(gs["NEW_CFG"], {"NESTED": {"items": [1]}})

        # Deepcopy isolation
        gs["NEW_CFG"]["NESTED"]["items"].append(2)
        self.assertEqual(defaults["NESTED"]["items"], [1])

        # Non-dict existing value (e.g. explicit None) is preserved untouched
        gs_none: dict[str, Any] = {"DISABLED_CFG": None}
        AppSettings.merge_dict(gs_none, "DISABLED_CFG", defaults)
        self.assertIsNone(gs_none["DISABLED_CFG"])

    def test_update_list_append_and_default_seeding(self):
        gs: dict[str, Any] = {}
        AppSettings.update_list(gs, "APPS", ["app1", "app2"])
        self.assertEqual(gs["APPS"], ["app1", "app2"])

        # Seeded from default when absent
        gs2: dict[str, Any] = {}
        AppSettings.update_list(gs2, "APPS", ["app3"], default=("base1", "base2"))
        self.assertEqual(gs2["APPS"], ["base1", "base2", "app3"])

        # default ignored when key already present
        gs3: dict[str, Any] = {"APPS": ["user1"]}
        AppSettings.update_list(gs3, "APPS", ["app3"], default=["base1"])
        self.assertEqual(gs3["APPS"], ["user1", "app3"])

    def test_update_list_tuple_normalization_and_deduplication(self):
        gs: dict[str, Any] = {"MW": ("m1", "m2", "m3")}
        # m2 already present -> preserved in original position; duplicate m4 in items added once
        AppSettings.update_list(gs, "MW", ["m2", "m4", "m4", "m1"])
        self.assertIsInstance(gs["MW"], list)
        self.assertEqual(gs["MW"], ["m1", "m2", "m3", "m4"])

        # Even when nothing new is added, tuple is normalized to list
        gs2: dict[str, Any] = {"MW": ("m1",)}
        AppSettings.update_list(gs2, "MW", ["m1"])
        self.assertIsInstance(gs2["MW"], list)
        self.assertEqual(gs2["MW"], ["m1"])

    def test_update_list_prepend(self):
        gs: dict[str, Any] = {"MW": ["m3", "m4"]}
        AppSettings.update_list(gs, "MW", ["m1", "m2", "m4"], prepend=True)
        # m1, m2 prepended in relative order; m4 stays at original position
        self.assertEqual(gs["MW"], ["m1", "m2", "m3", "m4"])

    def test_update_list_before_and_missing_anchor_fallback(self):
        gs: dict[str, Any] = {"MW": ["a", "anchor", "z"]}
        AppSettings.update_list(gs, "MW", ["b1", "b2", "z"], before="anchor")
        self.assertEqual(gs["MW"], ["a", "b1", "b2", "anchor", "z"])

        # Missing anchor falls back cleanly to append
        gs_missing: dict[str, Any] = {"MW": ["a", "z"]}
        AppSettings.update_list(gs_missing, "MW", ["b1", "b2"], before="absent")
        self.assertEqual(gs_missing["MW"], ["a", "z", "b1", "b2"])

    def test_update_list_after_and_missing_anchor_fallback(self):
        gs: dict[str, Any] = {"MW": ["a", "anchor", "z"]}
        AppSettings.update_list(gs, "MW", ["c1", "c2", "a"], after="anchor")
        self.assertEqual(gs["MW"], ["a", "anchor", "c1", "c2", "z"])

        # Missing anchor falls back cleanly to append
        gs_missing: dict[str, Any] = {"MW": ["a", "z"]}
        AppSettings.update_list(gs_missing, "MW", ["c1", "c2"], after="absent")
        self.assertEqual(gs_missing["MW"], ["a", "z", "c1", "c2"])

    def test_update_list_conflicting_positioning_raises(self):
        gs: dict[str, Any] = {"MW": ["a"]}
        with self.assertRaises(ValueError):
            AppSettings.update_list(gs, "MW", ["b"], prepend=True, before="a")
        with self.assertRaises(ValueError):
            AppSettings.update_list(gs, "MW", ["b"], before="a", after="a")


if __name__ == "__main__":
    unittest.main()
