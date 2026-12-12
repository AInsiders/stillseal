"""Update Discord voice-channel names from public GitHub release data."""
import json
import os
import re
import time
import urllib.error
import urllib.request

from download_report import get_releases


GITHUB_API = "https://api.github.com/repos/AInsiders/stillseal"
DISCORD_API = "https://discord.com/api/v10"
GUILD_ID = "1581052190515138691"
BOT_ID = "1581190653117993094"


def github_json(path):
    request = urllib.request.Request(GITHUB_API + path, headers={
        "Accept": "application/vnd.github+json",
        "Authorization": "Bearer " + os.environ["GITHUB_TOKEN"],
        "User-Agent": "stillseal-voice-counters",
        "X-GitHub-Api-Version": "2022-11-28",
    })
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def total_downloads(releases):
    return sum(
        asset["download_count"]
        for release in releases if not release.get("draft")
        for asset in release.get("assets", [])
        if not asset["name"].lower().endswith((".sha256", ".sha256sum", ".sig", ".asc"))
    )


def platform_downloads(releases):
    counts = {"Android": 0, "Windows": 0, "Linux": 0}
    for release in releases:
        if release.get("draft"):
            continue
        for asset in release.get("assets", []):
            name = asset["name"].lower()
            if name.endswith((".sha256", ".sha256sum", ".sig", ".asc")) or "sdk" in name:
                continue
            if name.endswith(".apk"):
                platform = "Android"
            elif name.endswith(".exe"):
                platform = "Windows"
            elif "linux" in name or name == "stillseal-setup":
                platform = "Linux"
            else:
                continue
            counts[platform] += asset["download_count"]
    return counts


def verify_bot_identity(token):
    request = urllib.request.Request(DISCORD_API + "/users/@me", headers={
        "Authorization": "Bot " + token,
        "User-Agent": "DiscordBot (https://github.com/AInsiders/stillseal, 1.0)",
    })
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            user = json.load(response)
    except urllib.error.HTTPError as error:
        raise RuntimeError(f"Discord bot identity check failed with HTTP {error.code}") from None
    if str(user.get("id")) != BOT_ID or user.get("bot") is not True:
        raise ValueError("DISCORD_COUNTER_BOT_TOKEN does not belong to the configured StillSeal GitHub Counters bot")


def discord_request(channel_id, token, name=None):
    headers = {"Authorization": "Bot " + token,
               "User-Agent": "DiscordBot (https://github.com/AInsiders/stillseal, 1.0)"}
    data = None
    if name is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps({"name": name}).encode("utf-8")
    request = urllib.request.Request(
        f"{DISCORD_API}/channels/{channel_id}", headers=headers, data=data,
        method="PATCH" if name is not None else "GET",
    )
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            if error.code != 429 or attempt == 2:
                content_type = error.headers.get("Content-Type", "")
                detail = "non-JSON response"
                if "application/json" in content_type:
                    try:
                        code = json.load(error).get("code")
                        if isinstance(code, int):
                            detail = f"Discord error code {code}"
                    except (ValueError, AttributeError):
                        detail = "invalid JSON response"
                raise RuntimeError(f"Discord returned HTTP {error.code} ({detail}) for channel {channel_id}") from None
            retry_after = json.load(error).get("retry_after", 1)
            time.sleep(min(max(float(retry_after), 1), 30))
    raise RuntimeError("Discord counter update failed")


def main():
    token = os.environ["DISCORD_COUNTER_BOT_TOKEN"]
    channel_ids = [os.environ[key] for key in (
        "DISCORD_DOWNLOADS_CHANNEL_ID", "DISCORD_STARS_CHANNEL_ID", "DISCORD_RELEASE_CHANNEL_ID",
        "DISCORD_ANDROID_CHANNEL_ID", "DISCORD_WINDOWS_CHANNEL_ID", "DISCORD_LINUX_CHANNEL_ID",
    )]
    if not token or len(set(channel_ids)) != 6 or any(not re.fullmatch(r"\d{17,20}", x) for x in channel_ids):
        raise ValueError("Configure a bot token and six distinct Discord channel IDs")

    verify_bot_identity(token)
    repo, latest = github_json(""), github_json("/releases/latest")
    releases = get_releases()
    downloads = total_downloads(releases)
    platforms = platform_downloads(releases)
    tag = re.sub(r"[\r\n\t]", " ", latest["tag_name"])[:60]
    desired = [f"📦 ┃ ᴅᴏᴡɴʟᴏᴀᴅꜱ: {downloads:,}",
               f"⭐ ┃ ꜱᴛᴀʀꜱ: {repo['stargazers_count']:,}",
               f"🚀 ┃ ʟᴀᴛᴇꜱᴛ: {tag}",
               f"🤖 ┃ ᴀɴᴅʀᴏɪᴅ: {platforms['Android']:,}",
               f"🪟 ┃ ᴡɪɴᴅᴏᴡꜱ: {platforms['Windows']:,}",
               f"🐧 ┃ ʟɪɴᴜx: {platforms['Linux']:,}"]

    # Validate all targets before changing any. Channel type 2 is a voice channel.
    channels = [discord_request(channel_id, token) for channel_id in channel_ids]
    if any(str(channel.get("guild_id")) != GUILD_ID or channel.get("type") != 2 for channel in channels):
        raise ValueError("All counter targets must be voice channels in the StillSeal server")
    for channel_id, channel, name in zip(channel_ids, channels, desired):
        if channel.get("name") != name:
            discord_request(channel_id, token, name)
            print("Updated a counter channel.")
        else:
            print("Counter channel is already current.")


if __name__ == "__main__":
    main()

