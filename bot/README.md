# Insomniac results bot

Telegram bot that verifies Insomniac result files (`*.insomniac.json`) and,
if the sender agrees, publishes them to the
results folder of this repository,
which builds the results website.

What it checks is described in [RESULT_FORMAT.md](https://github.com/JeyKul/insomniac/blob/main/docs/RESULT_FORMAT.md):
scores recomputed from the raw throughputs, the engine proof recomputed with
the Insomniac CLI, and on Android the hardware key attestation (official
release key, chain to Google's attestation root; no Play Integrity, works
with unlocked bootloaders). Duplicates (same file or same run) are refused.

## Run

```sh
cd bot
uv venv && uv pip install -r requirements.txt     # or python -m venv + pip
cp config.example.json config.json                 # adjust paths
.venv/bin/python insomniac_bot.py
```

- The bot token is read from `token_file` (default
  `~/.config/insomniac-bot/token`, mode 600). Never commit it.
- `cli` must be an Insomniac CLI with the `proof` command (app repo, `result-files` branch or newer);
  build it in a clone of [insomniac](https://github.com/JeyKul/insomniac): `cmake -S . -B build && cmake --build build --target insomniac`.
- `results_repo` is this repository (a clone with push access); each
  published result is one commit, and the push rebuilds the site.
- `allow_debug: true` accepts debug-signed Android builds for testing.

Check a file without Telegram: `.venv/bin/python verify.py file.insomniac.json --cli <insomniac>`.
