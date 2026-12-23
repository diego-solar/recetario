# Publish the sites

## Publish the demo

1. Build it with `python -m recetario.build demo`.
2. Publish it with `npx wrangler deploy -c wrangler.demo.jsonc`.

## Publish a private site

The Wrangler configuration of the private site is not in the repository. Yours needs `run_worker_first`, or Cloudflare serves the files before `worker/private.js` checks the login. It also needs the `ASSETS` binding and the variables `TEAM_DOMAIN` and `POLICY_AUD` of your Cloudflare Access application.

1. Put the site behind Cloudflare Access.
2. Publish it with the demo data.
3. Run `python tools/check_refusal.py <url>`. It exits with 1 if any request without a login gets through.
4. Upload the real recipes only if nothing got through.
5. Run `python tools/check_refusal.py <url>` again.

## Check the history before a push

Run `python tools/scan_history.py`. It looks for keys and private text in every commit.

## Record the README images again

1. Install the `dev` and `pipeline` extras.
2. Run `python tools/showcase.py`. It builds the demo in a temporary folder, takes the four screenshots, and records the tour in `docs/media/`.

`docs/media/layouts.png` is a picture of the early mockups. The script does not make it.
