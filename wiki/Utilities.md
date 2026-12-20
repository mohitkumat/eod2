# Utilities

## renderer/migrate_drawings.py

```bash
cd src
python renderer/migrate_drawings.py
```

**This script takes no parameters.** It converts drawings in the old per-symbol pickle format (`src/data/lines/`) into `src/data/drawings.json`, the format `chart.py` uses now. It then prints the output path and the total number of drawings.

## research/monthly_movers/movers.py

An experimental model that predicts which stocks are likely to rise 10% or more over the next month. Run it from the repo root with the project venv:

```bash
venv/bin/python research/monthly_movers/movers.py <command> [options]
```

| Command | Options | Description |
|---------|---------|-------------|
| `build` | — | Builds features and labels for every month-end and stores them in `cache/`. |
| `backtest` | `--first-year INT` (2013), `--target {touch,close}` (touch) | Walk-forward evaluation, retrained each January. Writes `output/backtest_report_<target>.txt` and prints it. |
| `predict` | `--index IDX [IDX ...]` (`nifty50 nifty500 microcap250`), `--top INT` (20), `--target` | Scores the latest date for each index. |
| `explain` | `--index IDX` (nifty500), `--top INT` (10), `--target` | Explains the top picks for one index. |

`--target touch` means next month's high reaches the month-end close × 1.10 or more. `--target close` compares next month's close with this month's close.

```bash
venv/bin/python research/monthly_movers/movers.py build
venv/bin/python research/monthly_movers/movers.py backtest --first-year 2015
venv/bin/python research/monthly_movers/movers.py predict --index nifty500 --top 25
```
