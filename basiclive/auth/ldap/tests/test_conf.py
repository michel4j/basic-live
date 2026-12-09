import unittest
from unittest.mock import MagicMock, patch

from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase, override_settings

from basiclive.auth.ldap import slap
from basiclive.auth.ldap.conf import settings as ldap_settings
from basiclive.auth.ldap.models import is_directory_management_enabled

User = get_user_model()


class LdapConfTests(SimpleTestCase):
    def test_default_settings(self):
        self.assertEqual(ldap_settings.BASE_DN, "dc=demo1,dc=freeipa,dc=org")
        self.assertEqual(ldap_settings.SERVER_URI, "ldap://ipa.demo1.freeipa.org:389")
        self.assertIsNone(ldap_settings.MANAGER_DN)
        self.assertIsNone(ldap_settings.MANAGER_SECRET)
        self.assertEqual(ldap_settings.USER_TABLE, "ou=People")
        self.assertEqual(ldap_settings.USER_ROOT, "/home")
        self.assertEqual(ldap_settings.GROUP_TABLE, "ou=Groups")
        self.assertEqual(ldap_settings.USER_SHELL, "/bin/bash")
        self.assertEqual(ldap_settings.WORDS_DICTIONARY, "/usr/share/dict/words")
        self.assertEqual(ldap_settings.PASSPHRASE_SEPARATORS, " -/")
        self.assertIs(ldap_settings.MANAGE_DIRECTORY, False)
        self.assertIs(ldap_settings.SEND_EMAILS, False)
        self.assertEqual(ldap_settings.ADMIN_UIDS, [2000])
        self.assertEqual(ldap_settings.AUTH_URL, "ldap://ipa.demo1.freeipa.org:389")
        self.assertEqual(
            ldap_settings.AUTH_SEARCH_BASE,
            "ou=People,dc=demo1,dc=freeipa,dc=org",
        )
        self.assertEqual(ldap_settings.AUTH_OBJECT_CLASS, "posixAccount")
        self.assertEqual(ldap_settings.AUTH_USER_LOOKUP_FIELDS, ("username",))
        self.assertIs(ldap_settings.AUTH_USE_TLS, True)
        self.assertIn("username", ldap_settings.AUTH_USER_FIELDS)
        self.assertEqual(
            ldap_settings.AUTH_CLEAN_USER_DATA,
            "basiclive.auth.ldap.utils.clean_user_data",
        )

    def test_prefixed_and_unprefixed_attribute_access(self):
        # Accessing with and without LDAP_ prefix should resolve identically
        self.assertEqual(ldap_settings.MANAGE_DIRECTORY, False)
        self.assertEqual(ldap_settings.LDAP_MANAGE_DIRECTORY, False)

        self.assertEqual(ldap_settings.SERVER_URI, "ldap://ipa.demo1.freeipa.org:389")
        self.assertEqual(ldap_settings.LDAP_SERVER_URI, "ldap://ipa.demo1.freeipa.org:389")

        self.assertEqual(ldap_settings.BASE_DN, "dc=demo1,dc=freeipa,dc=org")
        self.assertEqual(ldap_settings.LDAP_BASE_DN, "dc=demo1,dc=freeipa,dc=org")

    def test_override_via_basiclive_ldap_unprefixed_keys(self):
        with override_settings(
            BASICLIVE_LDAP={
                "MANAGE_DIRECTORY": True,
                "SERVER_URI": "ldap://custom-ldap.facility.ca:389",
                "BASE_DN": "dc=facility,dc=ca",
            }
        ):
            self.assertIs(ldap_settings.MANAGE_DIRECTORY, True)
            self.assertIs(ldap_settings.LDAP_MANAGE_DIRECTORY, True)
            self.assertEqual(ldap_settings.SERVER_URI, "ldap://custom-ldap.facility.ca:389")
            self.assertEqual(ldap_settings.LDAP_SERVER_URI, "ldap://custom-ldap.facility.ca:389")
            self.assertEqual(ldap_settings.BASE_DN, "dc=facility,dc=ca")

        # Restored
        self.assertIs(ldap_settings.MANAGE_DIRECTORY, False)
        self.assertEqual(ldap_settings.SERVER_URI, "ldap://ipa.demo1.freeipa.org:389")

    def test_override_via_basiclive_ldap_prefixed_keys(self):
        with override_settings(
            BASICLIVE_LDAP={
                "LDAP_MANAGE_DIRECTORY": True,
                "LDAP_SERVER_URI": "ldap://prefixed-ldap.facility.ca:389",
            }
        ):
            self.assertIs(ldap_settings.MANAGE_DIRECTORY, True)
            self.assertIs(ldap_settings.LDAP_MANAGE_DIRECTORY, True)
            self.assertEqual(ldap_settings.SERVER_URI, "ldap://prefixed-ldap.facility.ca:389")
            self.assertEqual(ldap_settings.LDAP_SERVER_URI, "ldap://prefixed-ldap.facility.ca:389")

        # Restored
        self.assertIs(ldap_settings.MANAGE_DIRECTORY, False)
        self.assertEqual(ldap_settings.SERVER_URI, "ldap://ipa.demo1.freeipa.org:389")

    def test_override_via_fallback_namespace(self):
        with override_settings(BASICLIVE_AUTH_LDAP={"MANAGE_DIRECTORY": True}):
            self.assertIs(ldap_settings.MANAGE_DIRECTORY, True)

        self.assertIs(ldap_settings.MANAGE_DIRECTORY, False)

    def test_is_directory_management_enabled(self):
        # Default is False
        self.assertFalse(is_directory_management_enabled())

        # Enabled via MANAGE_DIRECTORY
        with override_settings(BASICLIVE_LDAP={"MANAGE_DIRECTORY": True}):
            self.assertTrue(is_directory_management_enabled())

        # Enabled via LDAP_MANAGE_DIRECTORY
        with override_settings(BASICLIVE_LDAP={"LDAP_MANAGE_DIRECTORY": True}):
            self.assertTrue(is_directory_management_enabled())

        # Enabled via MANAGER_DN
        with override_settings(BASICLIVE_LDAP={"MANAGER_DN": "cn=admin,dc=example,dc=org"}):
            self.assertTrue(is_directory_management_enabled())

        # Enabled via LDAP_MANAGER_DN
        with override_settings(BASICLIVE_LDAP={"LDAP_MANAGER_DN": "cn=admin,dc=example,dc=org"}):
            self.assertTrue(is_directory_management_enabled())

        # Reverts to False
        self.assertFalse(is_directory_management_enabled())

    def test_slap_directory_helpers(self):
        mock_server = MagicMock()
        with patch.object(slap, "Server", return_value=mock_server), \
             patch.object(slap, "ldap3", MagicMock()):
            d = slap.Directory()
            self.assertEqual(d._base_dn(), "dc=demo1,dc=freeipa,dc=org")
            self.assertEqual(d._user_table(), "ou=People")
            self.assertEqual(d._group_table(), "ou=Groups")
            self.assertEqual(d._user_root(), "/home")
            self.assertEqual(d._user_shell(), "/bin/bash")

            with override_settings(BASICLIVE_LDAP={"BASE_DN": "dc=overridden,dc=org"}):
                self.assertEqual(d._base_dn(), "dc=overridden,dc=org")


class LdapConfigureTests(SimpleTestCase):
    def test_configure_defaults_and_model_backend_seeding(self):
        self.assertEqual(ldap_settings.aliases, ("BASICLIVE_AUTH_LDAP",))

        gs = {}
        ldap_settings.configure(gs)

        self.assertEqual(gs["INSTALLED_APPS"], ["django_python3_ldap"])
        self.assertEqual(
            gs["AUTHENTICATION_BACKENDS"],
            [
                "django.contrib.auth.backends.ModelBackend",
                "django_python3_ldap.auth.LDAPBackend",
            ],
        )
        self.assertEqual(gs["LDAP_AUTH_URL"], "ldap://ipa.demo1.freeipa.org:389")
        self.assertEqual(
            gs["LDAP_AUTH_SEARCH_BASE"],
            "ou=People,dc=demo1,dc=freeipa,dc=org",
        )
        self.assertEqual(gs["LDAP_AUTH_OBJECT_CLASS"], "posixAccount")
        self.assertEqual(gs["LDAP_AUTH_USER_LOOKUP_FIELDS"], ("username",))
        self.assertIs(gs["LDAP_AUTH_USE_TLS"], True)
        self.assertEqual(
            gs["LDAP_AUTH_CLEAN_USER_DATA"],
            "basiclive.auth.ldap.utils.clean_user_data",
        )
        self.assertEqual(
            gs["LDAP_AUTH_USER_FIELDS"],
            {
                "username": "uid",
                "first_name": "givenName",
                "last_name": "sn",
                "email": "mail",
            },
        )

    def test_configure_derives_auth_url_and_comma_fixed_search_base(self):
        gs = {
            "BASICLIVE_LDAP": {
                "SERVER_URI": "ldap://ldap.facility.ca:389",
                "USER_TABLE": "ou=Users",
                "BASE_DN": "dc=facility,dc=ca",
            }
        }
        ldap_settings.configure(gs)

        self.assertEqual(gs["LDAP_AUTH_URL"], "ldap://ldap.facility.ca:389")
        self.assertEqual(gs["LDAP_AUTH_SEARCH_BASE"], "ou=Users,dc=facility,dc=ca")

    def test_configure_explicit_auth_url_and_search_base_in_namespace_win(self):
        gs = {
            "BASICLIVE_LDAP": {
                "SERVER_URI": "ldap://ldap.facility.ca:389",
                "USER_TABLE": "ou=Users",
                "BASE_DN": "dc=facility,dc=ca",
                "AUTH_URL": "ldaps://ldap.facility.ca:636",
                "LDAP_AUTH_SEARCH_BASE": "ou=Staff,dc=facility,dc=ca",
            }
        }
        ldap_settings.configure(gs)

        self.assertEqual(gs["LDAP_AUTH_URL"], "ldaps://ldap.facility.ca:636")
        self.assertEqual(gs["LDAP_AUTH_SEARCH_BASE"], "ou=Staff,dc=facility,dc=ca")

    def test_configure_supports_basiclive_auth_ldap_alias(self):
        gs = {
            "BASICLIVE_AUTH_LDAP": {
                "SERVER_URI": "ldap://alias-ldap.facility.ca:389",
                "BASE_DN": "dc=alias,dc=ca",
                "AUTH_USE_TLS": False,
            }
        }
        ldap_settings.configure(gs)

        self.assertEqual(gs["LDAP_AUTH_URL"], "ldap://alias-ldap.facility.ca:389")
        self.assertEqual(gs["LDAP_AUTH_SEARCH_BASE"], "ou=People,dc=alias,dc=ca")
        self.assertIs(gs["LDAP_AUTH_USE_TLS"], False)

    def test_configure_explicit_top_level_overrides_win_and_merge_user_fields(self):
        gs = {
            "INSTALLED_APPS": ["django.contrib.auth"],
            "AUTHENTICATION_BACKENDS": ["custom.Backend"],
            "LDAP_AUTH_URL": "ldaps://direct.override:636",
            "LDAP_AUTH_SEARCH_BASE": "ou=Direct,dc=example,dc=org",
            "LDAP_AUTH_USE_TLS": False,
            "LDAP_AUTH_USER_FIELDS": {"username": "sAMAccountName"},
        }
        ldap_settings.configure(gs)

        self.assertEqual(
            gs["INSTALLED_APPS"],
            ["django.contrib.auth", "django_python3_ldap"],
        )
        self.assertEqual(
            gs["AUTHENTICATION_BACKENDS"],
            ["custom.Backend", "django_python3_ldap.auth.LDAPBackend"],
        )
        self.assertEqual(gs["LDAP_AUTH_URL"], "ldaps://direct.override:636")
        self.assertEqual(gs["LDAP_AUTH_SEARCH_BASE"], "ou=Direct,dc=example,dc=org")
        self.assertIs(gs["LDAP_AUTH_USE_TLS"], False)
        self.assertEqual(
            gs["LDAP_AUTH_USER_FIELDS"],
            {
                "username": "sAMAccountName",
                "first_name": "givenName",
                "last_name": "sn",
                "email": "mail",
            },
        )


class LdapAuthSignalsTests(TestCase):
    @override_settings(BASICLIVE_LDAP={'MANAGE_DIRECTORY': True})
    def test_on_user_create_signal_handles_user_model(self):
        with patch('basiclive.auth.ldap.slap.Directory') as mock_dir_cls:
            mock_ldap = MagicMock()
            mock_dir_cls.return_value = mock_ldap
            mock_ldap.add_user.return_value = {'username': 'test_ldap_user'}

            u = User.objects.create(username='test_ldap_user', first_name='John', last_name='Doe')
            mock_ldap.add_user.assert_called_once()
            call_arg = mock_ldap.add_user.call_args[0][0]
            self.assertEqual(call_arg['username'], 'test_ldap_user')
            self.assertEqual(call_arg['first_name'], 'John')
            self.assertEqual(call_arg['last_name'], 'Doe')

    @override_settings(BASICLIVE_LDAP={'MANAGE_DIRECTORY': True})
    def test_on_user_delete_signal_handles_user_model(self):
        with patch('basiclive.auth.ldap.slap.Directory') as mock_dir_cls:
            mock_ldap = MagicMock()
            mock_dir_cls.return_value = mock_ldap
            mock_ldap.add_user.return_value = {'username': 'delete_ldap_user'}

            u = User.objects.create(username='delete_ldap_user')
            u.delete()
            mock_ldap.delete_user.assert_called_once_with('delete_ldap_user')


if __name__ == "__main__":
    unittest.main()
