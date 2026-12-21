# Device photos for the results site: server setup

Handoff for whoever sets this up on the server that already runs the
Samsung device image bot behind a VPN.

## Goal

The results website shows the official Samsung product photo for Samsung
phones and tablets (top-5 podium: 330 px; list thumbnails: 120 px). Other
devices get a placeholder icon. The photos are fetched **by the results bot,
once per model and colour, when it publishes a result**, and committed into
this repository under `devices/`. The site build never touches the network.

## What the results bot needs

A reachable instance of [Samsung_Device_Image](https://github.com/JeyKul/Samsung_Device_Image)
(`server.py` or the Worker) **that can actually reach Samsung**, set in
`bot/config.json`:

```json
"device_image_api": "http://<host>:<port>"
```

The bot (`insomniac_bot.py`, `ResultsRepo.fetch_device_images`) then calls:

| Request | Used for |
|---|---|
| `GET {device_image_api}/api/product?model=SM-S928B&color=ZV` | `marketingName`, `color`, `images[]` (`type` 1 = 330×330, 3 = 120×120, `url` relative to the API) |
| `GET {device_image_api}/{images[].url}` | the PNGs |

`color` comes from the result file (`device.color`, read on the phone from
`ril.product_code`, e.g. `SM-S928BZVHEUX` → `ZV`); it is omitted when unknown,
and the API then picks black or the first colour.

It writes, and commits together with the result:

```
devices/SM-S928B_ZV.png         330×330
devices/SM-S928B_ZV_small.png   120×120
devices/SM-S928B_ZV.json        {"model", "color", "marketingName", "source"}
```

(`_default` instead of the colour when the file had none.) Existing files are
never downloaded again. On any failure the result is still published without
a photo; the next result from that model tries again.

## Current problem

As of 2026-12-22 Samsung answers **403** to the device registration request
(`AbstractRegisterApi` step) both from the Cloudflare Worker and from a
residential connection without VPN:

```
$ curl 'https://samsung-device-image.amsung--evice--mage.workers.dev/api/product?model=SM-S928B'
{"error":"product lookup failed (403: server cloudflare: 403 Forbidden ...)"}
$ python3 server.py 8099 && curl 'http://localhost:8099/api/product?model=SM-S928B'
device registration failed (403)
```

The server's VPN route gets through, so the image API has to run there.

## Option A (simplest): run the results bot on the server

1. Clone both repositories on the server:
   - `https://github.com/JeyKul/insomniac-results` (push access; the bot commits results here)
   - `https://github.com/JeyKul/insomniac`, branch `result-files` or newer, and build the CLI
     (`cmake -S . -B build && cmake --build build --target insomniac`): the bot runs
     `insomniac proof <seed>` to verify result files.
2. Run `Samsung_Device_Image/server.py` on the server, routed through the VPN
   like the existing image bot (e.g. `python3 server.py 8099`, bound to localhost).
3. In `bot/config.json`:
   ```json
   {
     "token_file": "~/.config/insomniac-bot/token",
     "cli": "<path to insomniac/build/cli/insomniac>",
     "results_repo": "<path to the insomniac-results clone>",
     "site_url": "https://jeykul.github.io/insomniac-results",
     "push": true,
     "allow_debug": false,
     "device_image_api": "http://127.0.0.1:8099"
   }
   ```
4. Put the Telegram bot token in the token file (mode 600, never in a
   repository), set up the venv (`uv venv && uv pip install -r requirements.txt`)
   and run it as a service, e.g. a systemd user unit:
   ```ini
   [Unit]
   Description=Insomniac results bot
   After=network-online.target

   [Service]
   WorkingDirectory=%h/insomniac-results/bot
   ExecStart=%h/insomniac-results/bot/.venv/bin/python insomniac_bot.py
   Restart=on-failure

   [Install]
   WantedBy=default.target
   ```
5. Stop the bot instance on the PC: only **one** process may poll the
   Telegram bot token at a time.

## Option B: keep the bot on the PC, expose the image API

Run `server.py` on the server through the VPN and make it reachable from the
PC (WireGuard/Tailscale address, or an SSH tunnel such as
`ssh -N -L 8099:127.0.0.1:8099 server`), then set
`"device_image_api": "http://<that address>:8099"` in the PC's
`bot/config.json`. Do not expose it publicly without access control.

## Check it

```sh
# the image API answers through the VPN:
curl -s 'http://127.0.0.1:8099/api/product?model=SM-S928B&color=ZV' | head -c 300
# a published Samsung result now adds devices/<MODEL>_<COLOR>*.png in its commit;
# the bot logs "product images for SM-S928B ZV" (or a warning with the reason).
```

Backfill photos for results published before this was set up: send any new
result from that model, or run once from `bot/`:

```sh
.venv/bin/python -c "
import json, insomniac_bot as b, verify
cfg = b.load_config(b.HERE / 'config.json'); repo = b.ResultsRepo(cfg)
for meta in repo.root.glob('results/*/*.meta.json'):
    p = json.loads(meta.with_name(meta.name.replace('.meta.json', '.insomniac.json')).read_text())['payload']
    r = verify.Report(status='', kind=p['kind'], mode=p.get('mode', 'standard'), run_id='', seed='',
                      platform=p['app']['platform'], device=p['device'], scores={}, score_version='')
    print(repo.fetch_device_images(r))
"
# then commit devices/ and push
```

The photos belong to Samsung; the site credits them in its footer.
