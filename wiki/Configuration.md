# Configuration (`src/defs/user.json`)

Defaults are in `src/defs/config.py`. To override them, create `src/defs/user.json` (it's gitignored). Your `WATCH` entries are added to the defaults; every other key replaces its default. To see the config in effect, run `python init.py -c`.

| Key | Default | Description |
|-----|---------|-------------|
| `AMIBROKER` | `false` | Also writes AmiBroker-format data. |
| `AMI_UPDATE_DAYS` | `365` | How many days of AmiBroker data to write. |
| `DLV_L1` / `DLV_L2` / `DLV_L3` | `1` / `1.5` / `2` | Thresholds for the delivery color levels (multiples of the average). |
| `DLV_AVG_LEN` | `30` | Averaging length for delivery mode (`--dlv`). |
| `VOL_AVG_LEN` | `30` | Volume averaging length. |
| `DGET_AVG_DAYS` | `30` | Averaging length in `dget.py`. |
| `DGET_DAYS` | `30` | Rows shown by `dget.py -l`. |
| `PLOT_DAYS` / `PLOT_WEEKS` / `PLOT_MONTHS` / `PLOT_QUARTERS` | `180` / `180` / `140` / `60` | Default candles for each timeframe. |
| `PLOT_M_RS_LEN_D` / `_W` / `_M` / `_Q` | `22` / `52` / `24` / `8` | Mansfield RS length for each timeframe. |
| `PLOT_RS_INDEX` | `"nifty 50"` | Benchmark for RS. |
| `PLOT_SNR_SENSITIVITY` | `"strict"` | `strict`, `balanced` or `relaxed`. |
| `PLOT_CHART_STYLE` | `"tradingview"` | An mplfinance style (binance, charles, yahoo, nightclouds and others). |
| `PLOT_CHART_TYPE` | `"candle"` | `candle`, `ohlc` or `line`. |
| `PLOT_SIZE` | `null` | `[width, height]` in inches. |
| `MAGNET_MODE` | `true` | Snaps drawings to OHLC prices. |
| `PLOT_RS_COLOR`, `PLOT_M_RS_COLOR` | darkblue, darkgreen | Colors of the RS lines. |
| `PLOT_DLV_DEFAULT_COLOR`, `PLOT_DLV_L1/L2/L3_COLOR` | darkgrey, red, darkorange, royalblue | Colors of the delivery bars. |
| `PLOT_AXHLINE_COLOR`, `PLOT_HLINE_COLOR`, `PLOT_TLINE_COLOR`, `PLOT_ALINE_COLOR` | crimson, royalblue, darkturquoise, mediumseagreen | Colors of the drawings. |
| `WATCH` | `{"SECTORS": "src/data/sectors.csv"}` | Watchlists (managed with `--watch-add` and `--watch-rm`). |
| `PRESET` | `{}` | Chart presets (managed with `--preset-save` and `--preset-rm`). |
| `CHART_RESUME` | `null` | Last chart viewed in each watchlist (used by `-r`). |
| `CHART_PLUGINS` | `{}` | Indicator plugins. See [chart.py](chart.md#plugin-indicators). |
| `PLOT_PLUGINS` | `{}` | Legacy plugin system. |
| `INIT_HOOK` | `null` | Deprecated hook that runs after `init.py`. |

Example:

```json
{
  "PLOT_CHART_STYLE": "nightclouds",
  "PLOT_SIZE": [16, 9],
  "DGET_DAYS": 15,
  "WATCH": { "MOMO": "/Users/me/lists/momentum.txt" }
}
```
