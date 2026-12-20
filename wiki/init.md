# init.py — Sync EOD data

```bash
cd src
python init.py [-v | -c]
```

With no arguments, it syncs data one trading day at a time from `meta.json → lastUpdate` up to today. For each day it:

1. Skips weekends and NSE holidays.
2. Downloads the equity bhavcopy, index and delivery reports from NSE.
3. Appends one row to each symbol's CSV in `src/eod2_data/daily/`.
4. Applies split and bonus adjustments from NSE corporate actions.
5. Writes `meta.json` and `isin_symbol_map.json`.

If a day fails, every CSV is rolled back to the previous day and `lastUpdate` is restored. Missing delivery reports are queued in `DLV_PENDING_DATES` and filled in on later runs. Errors are logged to `src/error.log`.

## Parameters

`-v` and `-c` cannot be used together.

| Flag | Description |
|------|-------------|
| `-v`, `--version` | Prints the EOD2 version and the `eod2_data` data version, then exits. |
| `-c`, `--config` | Prints the current config (defaults merged with `user.json`), then exits. |
| `-h`, `--help` | Shows help. |

## Examples

```bash
python init.py          # sync to today
python init.py -v       # EOD2 init.py: v9.6.4 | eod2_data: v3.7
python init.py -c       # print the config
```

## Related config

`AMIBROKER`, `AMI_UPDATE_DAYS` (also writes AmiBroker-format files) and `INIT_HOOK` (deprecated). See [Configuration](Configuration.md).
