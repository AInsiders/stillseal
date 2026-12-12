# StillSeal site

Public homepage for StillSeal. It is a static folder: HTML, CSS, and a short script for the menu. It does not replace the app UI.

## Preview locally

From this folder:

```sh
python -m http.server 8765
```

Open http://127.0.0.1:8765/

On Windows, `py -m http.server 8765` works the same way if `python` is not the launcher you use.

## Publish on Cloudflare

The live site is [https://stillseal.aiinsidersnetwork.workers.dev](https://stillseal.aiinsidersnetwork.workers.dev), on the AIInsiders Network Cloudflare account. Cloudflare serves it over HTTPS and applies the security headers in `_headers`.

From this folder, after `npm install`:

```sh
npx wrangler deploy
```

Wrangler must be logged in to the Cloudflare account (`npx wrangler login`). `node_modules` and `.wrangler` stay off the site.

## Type

Fraunces and Source Sans 3, SIL Open Font License, in `assets/fonts/`.
