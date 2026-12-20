# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Overview

EOD2 downloads and maintains end-of-day NSE (India) stock, index and delivery data as per-symbol CSV files, adjusted for splits and bonuses. It also ships CLI tools for charting (`chart.py`), delivery analysis (`dget.py`) and market breadth (`market_breadth_sync.py`). User docs live in the GitHub wiki (https://github.com/BennyThadikaran/eod2/wiki).

## Setup and commands

All entry-point scripts live in `src/` and are run from there; imports are relative to `src/` (e.g. `from defs import defs`, `import renderer.cli`).

```bash
pip install -r requirements.txt
git submodule update --init          # populates src/eod2_data (or run: python setup_data.py)

cd src
python init.py                        # sync data up to today (-v version, -c print config)
python chart.py --help                # interactive/saved charts
python dget.py                        # delivery analysis
python market_breadth_sync.py         # update breadth indicators
```

Tests use `unittest`. They import code through `tests/context.py`, which puts `src/` on `sys.path`, so run them from inside `tests/`:

```bash
cd tests
python -m unittest                                   # all tests
python -m unittest test_defs                         # one module
python -m unittest test_defs.SomeTestCase.test_name  # one test
```

Importing `defs.defs` reads `src/eod2_data/meta.json` at import time, so the `eod2_data` submodule must be present for most tests to import.

Lint/format with Ruff (config in `pyproject.toml`): `ruff check src tests` and `ruff format src tests`. The target is py38 except `chart.py` and `renderer/**`, which target py310 (they use `match` and `X | Y` types). Keep `defs/`, `init.py`, `dget.py` and `market_breadth_sync.py` compatible with Python 3.8.

## Architecture

### Data sync (`init.py` + `defs/`)

- `src/eod2_data` is a separate git submodule (BennyThadikaran/eod2_data) holding `daily/*.csv` (one file per symbol, lowercase), `meta.json` (`lastUpdate`, `data-version`, `DLV_PENDING_DATES`, holiday info), `isin_symbol_map.json` and optionally `amibroker/`.
- `defs/defs.py` is a module with heavy import-time side effects: it loads `meta.json`, sets up logging (`src/error.log` for WARNING+), loads the deprecated `INIT_HOOK`, and builds module-level singletons `dates` (`defs/dates.py`) and `tracker` (`defs/symbol_tracker.py`, which tracks ISIN→symbol renames). Code and tests use these globals directly (`defs.meta`, `defs.dates`, `defs.DAILY_FOLDER`).
- `init.py` is a top-level script, not a function. It checks the `nse` package version (`defs.is_version_compatible`) and that `meta["data-version"]` matches `config.EXPECTED_DATA_VERSION`, then loops `dates.next_date()` one trading day at a time: holiday check → download bhavcopy/index/delivery via the `nse` package → `update_nse_eod` + `update_index_eod` (append one row per symbol) → `adjust_nse_stocks` (splits/bonuses from NSE corporate actions) → write `meta.json` and the ISIN map.
- **Failure handling:** on any error during a day's sync or adjustment, `defs.rollback(DAILY_FOLDER)` truncates the last line of every CSV whose date matches the current date (`delete_last_line_by_date`), and `lastUpdate` is restored. Adjustments are staged in memory (`df_commits`) and only written once all of them succeed. Preserve this all-or-nothing behaviour when changing the sync path.
- Missing delivery reports are queued in `meta["DLV_PENDING_DATES"]` and backfilled on later runs (`update_pending_delivery_data`).
- CSV column layouts are fixed byte headers in `defs.py` (`header_text`, `index_header_text`); rows are appended directly to the files, so formats must stay byte-compatible with the existing data.

### Configuration

`defs/config.py` defines a `Config` dataclass with a shared `config` instance. Users override fields in `src/defs/user.json` (gitignored); `WATCH` dicts are merged rather than replaced. Bumping a release means updating `Config.VERSION`, and data format changes also mean updating `EXPECTED_DATA_VERSION` together with the submodule.

### Charting (`chart.py` + `renderer/`)

- `chart.py` parses the CLI with `renderer/cli.py` into a `CliAction`/`PlotCommand`, then builds a `RenderContext` (`renderer/dtypes.py`). There are two modes: stock (`CandlestickRenderer`) or breadth (`BreadthRenderer`).
- Pipeline: `EODFileLoader` (loads CSV, resamples to the w/m/q timeframe) → `IndicatorPipeline` (RS, Mansfield RS, delivery levels, support/resistance) → `panels.allocate_indicator_panels` (assigns mplfinance panels) → renderer → `PlotCoordinator` (`coordinator.py`, which owns the matplotlib event loop, keyboard navigation and drawing mode). `--save` goes through `renderer/batch.py` instead of the interactive loop.
- Drawings (lines, annotations) are managed by `annotations.py` and persisted per symbol/timeframe through `persistence.py` (`SessionStore`). `migrate_drawings.py` converts old drawing formats.
- **Indicator plugins** live in `src/renderer/plugins/<name>.py` and are enabled through `CHART_PLUGINS` in `user.json` (the key is the plugin id; the optional `name` option selects the module). `PluginRunner` imports `renderer.plugins.<name>` and calls `apply(df, plot_args, options, display_period)`. The plugin appends `mplfinance.make_addplot` objects to `plot_args["addplot"]`, and the runner injects `plot_panel`/`secondary_y`. Shared math is in `plugins/utils.py`. `plugins/plugin-ai-prompt.md` documents the plugin contract. `src/plugin/` and `PLOT_PLUGINS` are the legacy plugin system.

### Other tools

- `dget.py` reads daily CSVs and reports delivery/volume statistics using the `DGET_*` and `DLV_*` config values.
- `market_breadth_sync.py` computes advance-decline, % above 50/200 DMA, McClellan and 52-week highs/lows into a breadth file that `chart.py` validates and loads in breadth mode.
