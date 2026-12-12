import io
import os
import sys
import types
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

try:
    import download_report  # noqa: F401
except ModuleNotFoundError:
    sys.modules["download_report"] = types.SimpleNamespace(get_releases=lambda: [])
import update_discord_counters as counters


class CounterTests(unittest.TestCase):
    def setUp(self):
        self.identity_patch = patch.object(counters, "verify_bot_identity")
        self.identity_patch.start()
        self.addCleanup(self.identity_patch.stop)
        self.env = {
            "DISCORD_COUNTER_BOT_TOKEN": "test-token",
            "DISCORD_DOWNLOADS_CHANNEL_ID": "111111111111111111",
            "DISCORD_STARS_CHANNEL_ID": "222222222222222222",
            "DISCORD_RELEASE_CHANNEL_ID": "333333333333333333",
            "DISCORD_ANDROID_CHANNEL_ID": "444444444444444444",
            "DISCORD_WINDOWS_CHANNEL_ID": "555555555555555555",
            "DISCORD_LINUX_CHANNEL_ID": "666666666666666666",
        }
        self.releases = [
            {"assets": [{"name": "app.exe", "download_count": 4},
                        {"name": "app.exe.sha256", "download_count": 8}]},
            {"draft": True, "assets": [{"name": "draft.apk", "download_count": 9}]},
        ]

    def test_counts_match_download_report_rules(self):
        self.assertEqual(counters.total_downloads(self.releases), 4)

    def test_platform_counts_exclude_checksums_sdk_and_drafts(self):
        releases = [
            {"assets": [
                {"name": "StillSeal.apk", "download_count": 2},
                {"name": "stillseal_windows.exe", "download_count": 3},
                {"name": "Stillseal-Setup", "download_count": 4},
                {"name": "stillseal_linux.tar.xz", "download_count": 5},
                {"name": "stillseal_linux.sha256", "download_count": 50},
                {"name": "linux_sdk.zip", "download_count": 60},
            ]},
            {"draft": True, "assets": [{"name": "test.apk", "download_count": 90}]},
        ]
        self.assertEqual(counters.platform_downloads(releases),
                         {"Android": 2, "Windows": 3, "Linux": 9})

    def test_updates_requested_voice_channels(self):
        calls = []
        def discord(channel_id, token, name=None):
            calls.append((channel_id, name))
            return {"guild_id": counters.GUILD_ID, "type": 2, "name": "old"}
        with patch.dict(os.environ, self.env), patch.object(counters, "get_releases", return_value=self.releases), \
             patch.object(counters, "github_json", side_effect=[{"stargazers_count": 3}, {"tag_name": "v1"}]), \
             patch.object(counters, "discord_request", side_effect=discord):
            counters.main()
        self.assertEqual([name for _, name in calls if name is not None], [
            "📦 ┃ ᴅᴏᴡɴʟᴏᴀᴅꜱ: 4", "⭐ ┃ ꜱᴛᴀʀꜱ: 3", "🚀 ┃ ʟᴀᴛᴇꜱᴛ: v1",
            "🤖 ┃ ᴀɴᴅʀᴏɪᴅ: 0", "🪟 ┃ ᴡɪɴᴅᴏᴡꜱ: 4", "🐧 ┃ ʟɪɴᴜx: 0"])

    def test_invalid_target_aborts_before_any_update(self):
        calls = []
        def discord(channel_id, token, name=None):
            calls.append(name)
            return {"guild_id": "wrong", "type": 2, "name": "old"}
        with patch.dict(os.environ, self.env), patch.object(counters, "get_releases", return_value=self.releases), \
             patch.object(counters, "github_json", side_effect=[{"stargazers_count": 3}, {"tag_name": "v1"}]), \
             patch.object(counters, "discord_request", side_effect=discord):
            with self.assertRaises(ValueError):
                counters.main()
        self.assertEqual(calls, [None] * 6)

    def test_unchanged_channels_are_not_renamed(self):
        names = iter(["📦 ┃ ᴅᴏᴡɴʟᴏᴀᴅꜱ: 4", "⭐ ┃ ꜱᴛᴀʀꜱ: 3", "🚀 ┃ ʟᴀᴛᴇꜱᴛ: v1",
                      "🤖 ┃ ᴀɴᴅʀᴏɪᴅ: 0", "🪟 ┃ ᴡɪɴᴅᴏᴡꜱ: 4", "🐧 ┃ ʟɪɴᴜx: 0"])
        calls = []
        def discord(channel_id, token, name=None):
            calls.append(name)
            return {"guild_id": counters.GUILD_ID, "type": 2, "name": next(names)}
        with patch.dict(os.environ, self.env), patch.object(counters, "get_releases", return_value=self.releases), \
             patch.object(counters, "github_json", side_effect=[{"stargazers_count": 3}, {"tag_name": "v1"}]), \
             patch.object(counters, "discord_request", side_effect=discord):
            counters.main()
        self.assertEqual(calls, [None] * 6)

    def test_discord_error_reports_code_without_token_or_response_body(self):
        error = HTTPError("https://discord.com/api/v10/channels/111111111111111111", 403,
                          "Forbidden", {"Content-Type": "application/json"},
                          io.BytesIO(b'{"code": 50001, "message": "sensitive detail"}'))
        with patch("urllib.request.urlopen", side_effect=error):
            with self.assertRaises(RuntimeError) as raised:
                counters.discord_request("111111111111111111", "secret-token")
        self.assertIn("Discord error code 50001", str(raised.exception))
        self.assertNotIn("secret-token", str(raised.exception))
        self.assertNotIn("sensitive detail", str(raised.exception))

    def test_identity_rejects_wrong_bot_without_exposing_secret(self):
        self.identity_patch.stop()
        response = io.BytesIO(b'{"id":"123456789012345678","bot":true}')
        with patch("urllib.request.urlopen", return_value=response):
            with self.assertRaises(ValueError) as raised:
                counters.verify_bot_identity("secret-token")
        self.assertNotIn("secret-token", str(raised.exception))


if __name__ == "__main__":
    unittest.main()

