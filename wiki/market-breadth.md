# market_breadth_sync.py — Market breadth

```bash
cd src
python market_breadth_sync.py
```

**This script takes no parameters.**

For each trading day since `meta.json → market_breadth_last_update`, it downloads NSE's PR zip and takes the universe of stocks from the market-cap (mcap) file inside it. It keeps only listed or permitted equity series and skips rights entitlements (`-RE`). It then calculates the following and appends them to `src/eod2_data/market_tracker.csv`:

| Column | Description |
|--------|-------------|
| `PCT_50` | % of stocks above their 50-day MA |
| `PCT_200` | % of stocks above their 200-day MA |
| `NET_NEW_HIGHS` | Cumulative (new 52-week highs − new 52-week lows) |
| `AD_LINE` | Advance-decline line, normalized by the number of stocks |
| `NET_ADV_RATIO`, `FAST_EMA`, `SLOW_EMA` | Parts of the McClellan oscillator |
| `MCCLELLAN_OSC` | McClellan ratio-adjusted oscillator |

`chart.py -b` checks and plots the result.

Run `init.py` first so the daily data is up to date.

```bash
python init.py && python market_breadth_sync.py && python chart.py -b
```
