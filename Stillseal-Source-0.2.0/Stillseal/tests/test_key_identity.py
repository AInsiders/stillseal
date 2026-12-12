"""A fingerprint cannot be stored as both an identity and a contact."""
from pathlib import Path
import tempfile
import unittest

from stillseal import archive
from stillseal.service import Service
from stillseal.vault import VaultError

PASSWORD = "fixture-only spruce opal 297"


class KeyIdentity(unittest.TestCase):
    def setUp(self):
        test = tempfile.TemporaryDirectory(prefix="stillseal-key-identity-")
        self.addCleanup(test.cleanup)
        self.root = Path(test.name)
        self.service = Service(self.root / "vault")
        self.call("createVault", {"password": PASSWORD})
        self.addCleanup(self.service.vault.lock)

    def call(self, op, data=None, paths=None):
        return self.service.run(op, data or {}, paths or {})

    def test_generated_identities_and_imported_contact_have_distinct_fingerprints(self):
        first = self.call("generateKey", {"name": "Recipient"})
        second = self.call("generateKey", {"name": "Sender"})
        public, _private = archive.make_keys()
        source = self.root / "contact.mlapub"
        source.write_bytes(public)
        contact = self.call("importPublic", {"name": "Outside"}, {"source": source})
        fingerprints = {first, second, contact}
        self.assertEqual(len(fingerprints), 3)
        self.assertTrue(all(len(item) == 64 and item.isupper() for item in fingerprints))
        status = self.service.vault.status()
        self.assertEqual({row["id"] for row in status["identities"]}, {first, second})
        self.assertEqual({row["id"] for row in status["contacts"]}, {contact})

    def test_contact_with_identity_fingerprint_is_rejected(self):
        ident = self.call("generateKey", {"name": "Mine"})
        source = self.root / "self.mlapub"
        source.write_bytes(self.service.vault.public(ident))
        with self.assertRaises(VaultError) as raised:
            self.call("importPublic", {"name": "Not mine"}, {"source": source})
        self.assertIn("already saved", str(raised.exception))
        self.assertEqual(self.service.vault.status()["contacts"], [])

    def test_identity_with_contact_fingerprint_is_rejected(self):
        public, private = archive.make_keys()
        pub_path = self.root / "other.mlapub"
        priv_path = self.root / "other.mlapriv"
        pub_path.write_bytes(public)
        priv_path.write_bytes(private)
        contact = self.call("importPublic", {"name": "Outside"}, {"source": pub_path})
        with self.assertRaises(VaultError) as raised:
            self.call("importPrivate", {"name": "Clone"}, {"source": priv_path})
        self.assertIn("already saved", str(raised.exception))
        status = self.service.vault.status()
        self.assertEqual({row["id"] for row in status["contacts"]}, {contact})
        self.assertEqual(status["identities"], [])

    def test_revoke_and_delete_identity_and_contact(self):
        ident = self.call("generateKey", {"name": "Mine"})
        public, _private = archive.make_keys()
        source = self.root / "friend.mlapub"
        source.write_bytes(public)
        contact = self.call("importPublic", {"name": "Friend"}, {"source": source})
        self.call("revokeKey", {"id": ident})
        status = self.service.vault.status()
        row = next(item for item in status["identities"] if item["id"] == ident)
        self.assertFalse(row["active"])
        with self.assertRaises(VaultError) as raised:
            self.call("revokeKey", {"id": ident})
        self.assertIn("already revoked", str(raised.exception))
        with self.assertRaises(VaultError):
            self.call(
                "encrypt",
                {"mode": "text", "text": "no", "recipientIds": [ident]},
            )
        self.call("deleteIdentity", {"id": ident})
        self.assertEqual(self.service.vault.status()["identities"], [])
        self.call("removeContact", {"id": contact})
        self.assertEqual(self.service.vault.status()["contacts"], [])

    def test_public_key_text_exports_and_imports(self):
        ident = self.call("generateKey", {"name": "Mine"})
        exported = self.call("publicText", {"id": ident})
        self.assertEqual(exported["text"].encode("ascii"), self.service.vault.public(ident))
        other = Service(self.root / "other")
        other.run("createVault", {"password": PASSWORD})
        self.addCleanup(other.vault.lock)
        contact = other.run(
            "importPublicText",
            {"name": "Friend", "text": "\n" + exported["text"] + " \n"},
        )
        self.assertEqual(contact, ident)
        self.assertEqual(other.run("publicText", {"id": contact})["text"], exported["text"])
        with self.assertRaises(VaultError) as raised:
            other.run("importPublicText", {"name": "Again", "text": exported["text"]})
        self.assertIn("already saved", str(raised.exception))
        for bad in ("", "not a key", "ü", "x" * 16385, "x" * 20001, None):
            with self.assertRaises(VaultError) as rejected:
                other.run("importPublicText", {"name": "Nope", "text": bad})
            self.assertIn("Paste a StillSeal public key.", str(rejected.exception))


if __name__ == "__main__":
    unittest.main()
