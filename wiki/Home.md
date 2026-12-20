# EOD2 Command Wiki

A reference for every command in this repo, with its parameters and what it does.

Run all `src/` scripts from inside `src/`. Imports are relative to that folder.

| Page | Covers |
|------|--------|
| [Setup](Setup.md) | Installing, getting the data submodule, `setup_data.py` |
| [init.py](init.md) | Syncing daily NSE stock, index and delivery data |
| [chart.py](chart.md) | Charts: options, presets, watchlists, plugins, keyboard and mouse controls |
| [dget.py](dget.md) | Delivery and volume analysis in the terminal |
| [market_breadth_sync.py](market-breadth.md) | Building the market breadth data used by `chart.py -b` |
| [Utilities](Utilities.md) | `migrate_drawings.py`, the research `movers.py` script |
| [Configuration](Configuration.md) | `src/defs/user.json` keys |
| [Development](Development.md) | Tests, linting, formatting |

## Quick reference

```bash
# one-time setup (repo root)
pip install -r requirements.txt
git submodule update --init          # or: python setup_data.py

cd src
python init.py                       # sync data up to today
python market_breadth_sync.py        # update breadth indicators
python chart.py --sym tcs infy --rs -v --sma 20 50
python chart.py -b                   # market breadth chart
python dget.py -l tcs                # delivery analysis for one symbol
```

The upstream user docs are at https://github.com/BennyThadikaran/eod2/wiki.
