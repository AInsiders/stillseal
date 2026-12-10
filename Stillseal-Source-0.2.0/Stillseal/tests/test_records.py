"""Unit tests for recovered in-memory record operations using disposable values."""
import copy
import json
import unittest

from stillseal import passwords


class TestRecords(unittest.TestCase):
    def setUp(self):
        self.manager = passwords.empty()
        self.category = self.edit("savePasswordCategory", name="Travel 🗝")
        self.saved = {"title": "Membership", "username": "name@example.invalid",
                      "password": "  a fixture only  ", "categoryId": self.category,
                      "favorite": True, "notes": "one\n{two}",
                      "url": "https://example.invalid/test",
                      "fields": [{"label": "Card", "value": "sensitive test value"}]}
        self.key = self.edit("savePassword", entry=self.saved)

    def edit(self, op, **args):
        return passwords.edit(self.manager, op, args)

    def get(self):
        return passwords.read(self.manager, "getPassword", {"id": self.key})

    def test_list_discloses_only_summary(self):
        result = passwords.read(self.manager, "listPasswords", {})
        self.assertEqual(set(result["entries"][0]), {"id", "title", "username", "categoryId", "favorite"})
        for prop in ("password", "notes", "url"):
            self.assertNotIn(self.saved[prop], json.dumps(result))
        self.assertNotIn(self.saved["fields"][0]["value"], json.dumps(result))
        result["categories"].clear()
        self.assertEqual(len(self.manager["categories"]), 1)

    def test_read_edit_and_validation_roundtrip(self):
        self.assertEqual(self.get(), {**self.saved, "id": self.key})
        row = self.get()
        row["fields"][0]["value"] = "edited"
        self.assertNotEqual(self.get()["fields"], row["fields"])
        self.assertEqual(self.edit("savePassword", entry=row), self.key)
        self.assertEqual(self.get(), row)
        passwords.validate(json.loads(json.dumps(self.manager)))

    def test_delete_category_retains_login_and_fields(self):
        self.edit("savePasswordCategory", id=self.category, name="Updated")
        self.edit("deletePasswordCategory", id=self.category)
        self.assertEqual(self.get(), {**self.saved, "id": self.key, "categoryId": ""})
        self.edit("deletePassword", id=self.key)
        self.assertEqual(self.manager, passwords.empty())

    def test_bad_record_does_not_replace_original(self):
        before = copy.deepcopy(self.manager)
        for prop, value in (("categoryId","missing"), ("favorite", 1), ("username", "two\nlines"),
                            ("title", "🚀"*61), ("notes", "\ud800"), ("fields", [{}]*17)):
            with self.subTest(prop=prop), self.assertRaises(passwords.PasswordError):
                self.edit("savePassword", entry={**self.get(), prop: value})
            self.assertEqual(self.manager, before)

    def test_unknown_read_operation_is_refused(self):
        with self.assertRaises(passwords.PasswordError):
            passwords.read(self.manager, "unexpected", {"id": self.key})

    def test_duplicate_and_dangling_records_are_rejected(self):
        for item in ("entries", "categories"):
            malformed = copy.deepcopy(self.manager)
            malformed[item].append(malformed[item][0])
            with self.assertRaises(passwords.PasswordError):
                passwords.validate(malformed)
        malformed = copy.deepcopy(self.manager)
        malformed["categories"].clear()
        with self.assertRaises(passwords.PasswordError):
            passwords.validate(malformed)

    def test_empty_password_and_duplicate_category(self):
        self.assertEqual(passwords.read(self.manager, "copyPassword", {"id": self.key}),
                         self.saved["password"])
        self.edit("savePassword", entry={**self.get(), "password": ""})
        with self.assertRaises(passwords.PasswordError):
            passwords.read(self.manager, "copyPassword", {"id": self.key})
        with self.assertRaises(passwords.PasswordError):
            self.edit("savePasswordCategory", name="Travel 🗝")

if __name__ == "__main__":
    unittest.main()
