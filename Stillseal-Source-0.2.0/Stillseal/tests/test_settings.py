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
        self.assertIn("local vault/database file", js)
        self.assertNotIn("open-passwords", js)
        self.assertNotIn("StillsealPasswords", js)
        self.assertIn("revision", js)
        self.assertEqual(SETTINGS, "settings")
        self.assertEqual(WIPE_PHRASE, "WIPE ME")

    def test_unsupported_accent_is_rejected(self):
        with self.assertRaisesRegex(VaultError, "accent"):
            self.call("setAccent", {"accent": "cyan"})
        self.assertEqual(self.call("state")["accent"], "blue")


if __name__ == "__main__":
    unittest.main()
