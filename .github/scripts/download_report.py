"""Post a daily snapshot of GitHub release asset downloads to Discord."""
import json
import os
import urllib.request

API = "https://api.github.com/repos/AInsiders/stillseal/releases?per_page=100"


def get_releases():
    url = API
    releases = []
    while url:
        request = urllib.request.Request(url, headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}",
            "User-Agent": "stillseal-download-report",
            "X-GitHub-Api-Version": "2022-11-28",
        })
        with urllib.request.urlopen(request, timeout=30) as response:
            releases.extend(json.load(response))
            links = response.headers.get("Link", "").split(",")
            url = next((part.split(";", 1)[0].strip()[1:-1]
                        for part in links if 'rel="next"' in part), None)
    return releases


def report(releases):
    counts = {"Windows": 0, "Android": 0, "Linux files": 0, "SDK": 0, "Other": 0}
    for release in releases:
        if release.get("draft"):
            continue
        for asset in release.get("assets", []):
            name = asset["name"].lower()
            if name.endswith((".sha256", ".sha256sum", ".sig", ".asc")):
                continue
            if "sdk" in name:
                group = "SDK"
            elif name.endswith(".apk"):
                group = "Android"
            elif name.endswith(".exe"):
                group = "Windows"
            elif "linux" in name or name == "stillseal-setup":
                group = "Linux files"
            else:
                group = "Other"
            counts[group] += asset["download_count"]
    lines = ["**StillSeal • GitHub release downloads**", "All published releases · file downloads, not unique users"]
    lines.extend(f"{name}: **{count:,}**" for name, count in counts.items() if count or name != "Other")
    lines.append(f"**Total file downloads: {sum(counts.values()):,}**")
    lines.append("Linux installer and archive downloads are counted separately. Checksums are excluded. Counts may include automated downloads.")
    lines.append("https://github.com/AInsiders/stillseal/releases")
    return "\n".join(lines)


def main():
    payload = json.dumps({"content": report(get_releases()), "allowed_mentions": {"parse": []}}).encode()
    request = urllib.request.Request(os.environ["DISCORD_WEBHOOK_URL"], data=payload,
                                     headers={"Content-Type": "application/json", "User-Agent": "DiscordBot (https://github.com/AInsiders/stillseal, 1.0)"}, method="POST")
    with urllib.request.urlopen(request, timeout=30) as response:
        if response.status not in (200, 204):
            raise RuntimeError(f"Discord returned HTTP {response.status}")


if __name__ == "__main__":
    main()

