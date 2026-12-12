# StillSeal Discord GitHub counters

The counter workflow updates three display-only voice channels with GitHub release-asset downloads, repository stars, and the latest stable release tag. It runs hourly, on a published release, or when manually dispatched. GitHub Actions schedules can be delayed.

The download total matches the daily download report: it includes published release assets (including prereleases), excludes checksum and signature files, and counts files downloaded rather than unique people. The latest-release tag follows GitHub's latest-release endpoint, which excludes prereleases.

## Setup

1. Create a dedicated Discord bot and add it to the StillSeal server with no server-wide management permissions.
2. On each of the three counter channels named in `.github/workflows/discord-counters.yml`, grant that bot's role **View Channel** and **Manage Channels**. Managing a channel permits editing or deleting it, so do not grant the role access to other channels.
3. Store the bot token in the GitHub Actions repository secret `DISCORD_COUNTER_BOT_TOKEN`. Treat the token as a password and do not place it in source control, a message, or a workflow variable.
4. Merge this workflow into the default branch, manually run **Update Discord GitHub counters**, and verify the three channel names. The job validates the server ID and channel types before changing names and avoids renaming unchanged channels.

Rotate the token and update the secret if it is exposed. To disable the updater, disable the workflow and remove the bot's channel permissions or remove the bot from the server.
