# StillSeal

StillSeal is an offline vault for Windows, Linux, and Android. You can encrypt a message or a file on your device and share it with a recipient. You keep your keys.

[Visit StillSeal](https://stillseal.aiinsidersnetwork.workers.dev/#download) for download availability, pricing and system requirements. The application, SDK and encryption implementation are private.

## Try a sample message

1. Save [sample-note.txt](examples/sample-note.txt) to your device.
2. Open StillSeal, choose **Encrypt** and select the sample file.
3. Choose your own identity as the recipient so you can try opening the result yourself.
4. Save the encrypted file, then open it in **Decrypt** and compare the result with the sample.

Use sample data for this exercise. The app still needs an independent security audit before production use.

## Verify a download

Save an installer and its matching checksum in the same folder. Run the [verification example](examples/verify_download.py) with Python 3.9 or later. For example, on Windows run

```powershell
python examples/verify_download.py stillseal_windows.exe stillseal_windows.sha256
```

The example only reads local files. A match means the file agrees with the supplied checksum. Obtain both files from the official download page. If the check fails, do not install the file.

## Support

Discord is optional. [Join the StillSeal server](https://discord.com/invite/6QqkA9xBYG) or, if you’re already a member, [open Community Support](https://discord.com/channels/1581052190515138691/1581151510132428984).

Read the [privacy policy](https://stillseal.aiinsidersnetwork.workers.dev/privacy) and [terms](https://stillseal.aiinsidersnetwork.workers.dev/terms). Keep private keys, download keys, vault backups and personal files out of public issues.

Copyright © 2026 A.Insiders Network. All rights reserved.
