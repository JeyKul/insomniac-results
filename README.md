# Insomniac results

Benchmark results submitted through the Insomniac Telegram bot, published at
https://jeykul.github.io/insomniac-results/.

- `results/cpu/`, `results/gpu/`: one `<id>.insomniac.json` per result (the
  file exactly as the app or CLI wrote it; its payload hash, engine proof and
  Android attestation stay checkable) and `<id>.meta.json` written by the bot
  (status, tags, submitter).
- `site/build.py` turns them into the website (no dependencies); every push to
  `main` rebuilds it (`.github/workflows/pages.yml`).

How results are verified: [RESULT_FORMAT.md](https://github.com/JeyKul/insomniac/blob/main/docs/RESULT_FORMAT.md).
Results are added by the bot only; files are never edited by hand.

## Layout

| Path | What |
|---|---|
| `results/` | published results (added by the bot only) |
| `site/` | website generator, styles, list script |
| `bot/` | the Telegram bot that verifies and publishes results ([bot/README.md](bot/README.md)) |
