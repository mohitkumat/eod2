# dget.py — Delivery analysis

```bash
cd src
python dget.py (--sym SYM [SYM ...] | --watch NAME | --watch-add NAME FILE | --watch-rm NAME | --ls | -l SYM)
```

Prints delivery and volume statistics in the terminal, in color, compared with recent averages.

## Parameters

You must give exactly one of these.

| Flag | Argument | Description |
|------|----------|-------------|
| `--sym` | `SYM [SYM ...]` | Summary for a list of symbols. |
| `--watch` | `NAME` | Summary for every symbol in a saved watchlist. |
| `--watch-add` | `NAME FILE` | Saves a watchlist (writes `WATCH` in `user.json`). |
| `--watch-rm` | `NAME` | Removes a watchlist. |
| `--ls` | — | Lists the watchlists. |
| `-l`, `--lookup` | `SYM` | Day-by-day table for one symbol over the last `DGET_DAYS` days. |

`dget.py` and `chart.py` share the same watchlists, because both read `WATCH` in `user.json`.

## Output columns (`--lookup`)

Each value is a multiple of its `DGET_AVG_DAYS` average, so 1x is average and below 1 is below average.

| Column | Meaning |
|--------|---------|
| `DQ` | Delivery quantity ÷ its average |
| `TQ` | Quantity per trade ÷ its average |
| `VOL` | Volume ÷ its average |
| `IM` | `$$` when both DQ and TQ are above average ("institutional money") |

Colors: cyan is at or below `DLV_L1`, red is above `DLV_L1`, orange is at or above `DLV_L2`, white is at or above `DLV_L3`.

## Related config

`DGET_AVG_DAYS` (30), `DGET_DAYS` (30), `DLV_L1` (1), `DLV_L2` (1.5), `DLV_L3` (2).

## Examples

```bash
python dget.py -l tcs
python dget.py --sym tcs infy hdfcbank
python dget.py --watch sectors
```
