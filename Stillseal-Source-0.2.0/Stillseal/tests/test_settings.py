"""Disposable-vault coverage for accent settings, key-backup round-trip, and wipe."""
from pathlib import Path
import tempfile
import unittest

from stillseal import archive
from stillseal.service import Service
from stillseal.vault import ACCENTS, DEFAULT_ACCENT, SETTINGS, WIPE_PHRASE, VaultError

PASSWORD = "fixture-only spruce opal 297"
HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


class Settings(unittest.TestCase):
    def setUp(self):
        test = tempfile.TemporaryDirectory(prefix="stillseal-settings-")
        self.addCleanup(test.cleanup)
        self.root = Path(test.name)
        self.service = Service(self.root / "vault")
        self.call("createVault", {"password": PASSWORD})
        self.addCleanup(self.service.vault.lock)

    def call(self, op, data=None, paths=None):
        return self.service.run(op, data or {}, paths or {})

    def test_default_accent_is_blue(self):
        status = self.call("state")
        self.assertEqual(status["accent"], DEFAULT_ACCENT)
        self.assertEqual(DEFAULT_ACCENT, "blue")
        self.assertNotIn(SETTINGS, self.service.vault._data)

    def test_changing_color_persists_across_lock(self):
        self.call("setAccent", {"accent": "green"})
        self.assertEqual(self.call("state")["accent"], "green")
        self.assertEqual(self.service.vault._data[SETTINGS], {"accent": "green"})
        self.service.vault.lock()
        self.call("unlockVault", {"password": PASSWORD})
        self.assertEqual(self.call("state")["accent"], "green")

    def test_color_round_trips_through_vault_backup(self):
        ident = self.call("generateKey", {"name": "Recipient"})
        self.call("setAccent", {"accent": "purple"})
        copy = self.root / "vault.ssvault"
        self.call("exportBackup", {"password": PASSWORD}, {"out": copy})
        raw = copy.read_bytes()
        self.assertNotIn(b"purple", raw)
        restored = Service(self.root / "restored")
        self.addCleanup(restored.vault.lock)
        restored.run("importBackup", {"password": PASSWORD}, {"source": copy})
        self.assertEqual(restored.run("state", {})["accent"], "purple")
        self.assertEqual({row["id"] for row in restored.run("state", {})["identities"]}, {ident})

    def test_color_round_trips_through_identity_backup(self):
        ident = self.call("generateKey", {"name": "Travel key"})
        self.call("setAccent", {"accent": "orange"})
        copy = self.root / "key.ssvault"
        self.call("exportIdentityBackup", {"password": PASSWORD, "id": ident}, {"out": copy})
        other = Service(self.root / "other")
        other.run("createVault", {"password": PASSWORD})
        self.addCleanup(other.vault.lock)
        other.run("setAccent", {"accent": "pink"})
        other.run("importIdentityBackup", {"password": PASSWORD}, {"source": copy})
        self.assertEqual(other.run("state", {})["accent"], "orange")
        self.assertEqual({row["id"] for row in other.run("state", {})["identities"]}, {ident})

    def test_old_backup_without_theme_defaults_to_blue(self):
        ident = self.call("generateKey", {"name": "Legacy"})
        copy = self.root / "legacy.ssvault"
        self.call("exportBackup", {"password": PASSWORD}, {"out": copy})
        self.assertNotIn(SETTINGS, self.service.vault._data)
        restored = Service(self.root / "from-legacy")
        self.addCleanup(restored.vault.lock)
        restored.run("importBackup", {"password": PASSWORD}, {"source": copy})
        self.assertEqual(restored.run("state", {})["accent"], "blue")
        self.assertEqual(restored.run("state", {})["identities"][0]["id"], ident)
        self.assertNotIn(SETTINGS, restored.vault._data)

    def test_wipe_requires_exact_phrase_and_clears_keys(self):
        self.call("generateKey", {"name": "Mine"})
        other_pub, _priv = archive.make_keys()
        source = self.root / "friend.mlapub"
        source.write_bytes(other_pub)
        self.call("importPublic", {"name": "Friend"}, {"source": source})
        self.call("setAccent", {"accent": "red"})
        with self.assertRaisesRegex(VaultError, "WIPE ME"):
            self.call("wipeVault", {"confirm": "wipe me"})
        with self.assertRaisesRegex(VaultError, "WIPE ME"):
            self.call("wipeVault", {"confirm": "WIPE ME "})
        with self.assertRaisesRegex(VaultError, "WIPE ME"):
            self.call("wipeVault", {"confirm": "WIPE"})
        status = self.call("state")
        self.assertTrue(status["exists"])
        self.assertEqual(len(status["identities"]), 1)
        self.assertEqual(len(status["contacts"]), 1)
        self.call("wipeVault", {"confirm": WIPE_PHRASE})
        status = self.call("state")
        self.assertFalse(status["exists"])
        self.assertFalse(status["unlocked"])
        self.assertEqual(status["identities"], [])
        self.assertEqual(status["contacts"], [])
        self.assertEqual(status["accent"], "blue")
        self.call("createVault", {"password": PASSWORD})
        self.assertEqual(self.call("state")["accent"], "blue")
        self.assertEqual(self.call("state")["identities"], [])

    def test_wipe_revision_mismatch_refuses(self):
        self.call("generateKey", {"name": "Mine"})
        stale = self.call("state")["revision"]
        self.assertTrue(stale)
        another = Service(self.root / "vault")
        self.addCleanup(another.vault.lock)
        another.run("unlockVault", {"password": PASSWORD})
        self.call("setAccent", {"accent": "green"})
        with self.assertRaisesRegex(VaultError, "changed"):
            another.run("wipeVault", {"confirm": WIPE_PHRASE})
        self.assertTrue(another.vault.status()["locked"])
        status = self.call("state")
        self.assertTrue(status["exists"])
        self.assertEqual(status["accent"], "green")
        with self.assertRaisesRegex(VaultError, "changed"):
            self.call("wipeVault", {"confirm": WIPE_PHRASE, "revision": stale})
        self.assertTrue(self.call("state")["locked"])
        self.call("unlockVault", {"password": PASSWORD})
        self.assertTrue(self.call("state")["exists"])
        self.call("wipeVault", {"confirm": WIPE_PHRASE, "revision": self.call("state")["revision"]})
        self.assertFalse(self.call("state")["exists"])

    def test_android_and_desktop_share_setting_keys(self):
        java = (ROOT / "android" / "src" / "org" / "stillseal" / "app" / "SettingsRecords.java").read_text(
            encoding="utf-8"
        )
        js = (ROOT / "ui" / "app.js").read_text(encoding="utf-8")
        self.assertIn('MEMBER = "settings"', java)
        self.assertIn('ACCENT = "accent"', java)
        self.assertIn('DEFAULT_ACCENT = "blue"', java)
        self.assertIn('WIPE_PHRASE = "WIPE ME"', java)
        self.assertIn("setAccent", java)
        self.assertIn("wipeVault", java)
        for name in ACCENTS:
            self.assertIn('"' + name + '"', java)
            self.assertIn(name + ":", js)
        self.assertIn("WIPE ME", js)
        self.assertIn("setAccent", js)
        self.assertIn("wipeVault", js)
        self.assertIn("Erase this device’s vault", js)
        self.assertIn("Save or load a backup", js)
        self.assertIn("export-backup", js)
        self.assertIn("import-backup", js)
        self.assertIn("Save a backup file", js)
        self.assertIn("Load a backup file", js)
        self.assertIn("This phone or computer does not change.", js)
        self.assertIn(
            "The keys, contacts, and settings on this phone or computer will be removed",
            js,
        )
        self.assertIn("How to use StillSeal", js)
        self.assertIn("Write this password down", js)
        self.assertIn("Load this backup file?", js)
        self.assertIn("Load backup file", js)
        self.assertIn("The backup file itself is not deleted.", js)
        self.assertIn("the password for that backup file", js)
        self.assertIn("Save a copy of this key", js)
        self.assertIn("Load a key backup", js)
        self.assertIn("restore && !single && vault.exists && !confirmed", js)
        self.assertNotIn("Use this backup on this device?", js)
        self.assertNotIn("Use this backup", js)
        self.assertNotIn("Replace everything on this device?", js)
        self.assertNotIn("Replace vault", js)
        self.assertNotIn("replace everything", js.lower())
        self.assertNotIn("this device will then use", js.lower())
        self.assertNotIn("Restore backup", js)
        self.assertIn("password-toggle", js)
        self.assertIn("Make my key", js)
        self.assertIn("vault: 'Keys'", js)
        self.assertIn("Let StillSeal choose", js)
        self.assertIn("Safety code", js)
        self.assertIn("Who can open this", js)
        self.assertIn("setup-share-key", js)
        self.assertIn("Make your first key", js)
        self.assertIn("Set up StillSeal", js)
        self.assertNotIn("Key Vault", js)
        self.assertNotIn("About StillSeal", js)
        self.assertNotIn("Match automatically", js)
        self.assertNotIn("vault-backups", js)
        self.assertNotIn("open-passwords", js)
        self.assertNotIn("StillsealPasswords", js)
        self.assertNotIn("Manage passwords", js)
        html = (ROOT / "ui" / "index.html").read_text(encoding="utf-8")
        self.assertNotIn("passwords.js", html)
        self.assertNotIn("password-generator.js", html)
        self.assertFalse((ROOT / "tools" / "update_ui.py").is_file())
        self.assertFalse((ROOT / "stillseal" / "passwords.py").is_file())
        self.assertFalse((ROOT / "ui" / "passwords.js").is_file())
        self.assertFalse((ROOT / "ui" / "password-generator.js").is_file())
        self.assertIn("revision", js)
        self.assertEqual(SETTINGS, "settings")
        self.assertEqual(WIPE_PHRASE, "WIPE ME")

    def test_import_backup_replaces_unlocked_vault_identities_and_contacts(self):
        first = self.call("generateKey", {"name": "Original"})
        public, _private = archive.make_keys()
        source = self.root / "friend.mlapub"
        source.write_bytes(public)
        contact = self.call("importPublic", {"name": "Friend"}, {"source": source})
        self.call("setAccent", {"accent": "green"})
        copy = self.root / "vault.ssvault"
        self.call("exportBackup", {"password": PASSWORD}, {"out": copy})
        extra = self.call("generateKey", {"name": "Later"})
        other_pub, _priv = archive.make_keys()
        extra_contact = self.root / "other.mlapub"
        extra_contact.write_bytes(other_pub)
        self.call("importPublic", {"name": "Other"}, {"source": extra_contact})
        self.call("setAccent", {"accent": "red"})
        self.call("importBackup", {"password": PASSWORD}, {"source": copy})
        status = self.call("state")
        self.assertEqual({row["id"] for row in status["identities"]}, {first})
        self.assertEqual({row["id"] for row in status["contacts"]}, {contact})
        self.assertNotIn(extra, {row["id"] for row in status["identities"]})
        self.assertEqual(status["accent"], "green")
        self.assertTrue(status["unlocked"])

    def test_import_backup_over_existing_requires_unlock(self):
        self.call("generateKey", {"name": "Mine"})
        copy = self.root / "vault.ssvault"
        self.call("exportBackup", {"password": PASSWORD}, {"out": copy})
        self.service.vault.lock()
        with self.assertRaisesRegex(VaultError, "Unlock"):
            self.call("importBackup", {"password": PASSWORD}, {"source": copy})
        self.assertTrue(self.call("state")["exists"])
        self.assertFalse(self.call("state")["unlocked"])
        self.call("unlockVault", {"password": PASSWORD})
        self.assertEqual(len(self.call("state")["identities"]), 1)

    def test_wrong_backup_password_does_not_replace_vault(self):
        ident = self.call("generateKey", {"name": "Keep me"})
        copy = self.root / "vault.ssvault"
        self.call("exportBackup", {"password": PASSWORD}, {"out": copy})
        with self.assertRaises(VaultError):
            self.call("importBackup", {"password": PASSWORD + "-bad"}, {"source": copy})
        status = self.call("state")
        self.assertEqual(status["identities"][0]["id"], ident)
        self.assertTrue(status["unlocked"])

    def test_unsupported_accent_is_rejected(self):
        with self.assertRaisesRegex(VaultError, "accent"):
            self.call("setAccent", {"accent": "cyan"})
        self.assertEqual(self.call("state")["accent"], "blue")


if __name__ == "__main__":
    unittest.main()
