# chart.py — Charts

```bash
cd src
python chart.py <SOURCE> [indicators] [options]
python chart.py <MANAGEMENT COMMAND>
```

`chart.py` has two modes:

- **Stock mode** draws candlestick charts for symbols (`--sym`, `-f`, `--watch`).
- **Breadth mode** draws market breadth indicators (`-b`). It needs the breadth file from [market_breadth_sync.py](market-breadth.md).

The chart is interactive by default. Add `-s` to save PNGs instead.

## Source (pick exactly one)

| Flag | Argument | Description |
|------|----------|-------------|
| `--sym` | `SYM [SYM ...]` | Space-separated symbols. Case doesn't matter. Index aliases work here (see below). Quote index names that have spaces: `--sym "nifty bank"`. |
| `-f`, `--file` | `PATH` | A file with one symbol per line. |
| `-b`, `--breadth` | `[IND ...]` | Breadth indicators. Choices: `50`, `200`, `sma`, `nethighs`, `adline`, `osc`. With no values it uses `sma nethighs adline osc`. |
| `--watch` | `NAME` | Loads a saved watchlist by name. `SECTORS` is built in. |

Breadth choices:

| Value | Indicator |
|-------|-----------|
| `50` | % of stocks above their 50-day MA |
| `200` | % of stocks above their 200-day MA |
| `sma` | % above the 50 MA and % above the 200 MA, in one panel |
| `nethighs` | Cumulative net new 52-week highs |
| `adline` | Advance-decline line |
| `osc` | McClellan ratio-adjusted oscillator |

## Indicators

| Flag | Argument | Description |
|------|----------|-------------|
| `-v`, `--volume` | — | Adds a volume panel. |
| `--rs` | — | Dorsey relative strength against `PLOT_RS_INDEX` (default `nifty 50`). |
| `--m-rs` | — | Mansfield relative strength. Its length depends on the timeframe (`PLOT_M_RS_LEN_D/W/M/Q`). |
| `--sma` | `int [int ...]` | Simple moving averages, e.g. `--sma 20 50 200`. |
| `--ema` | `int [int ...]` | Exponential moving averages. |
| `--vol-sma` | `int [int ...]` | Moving averages on volume. |
| `--snr` | `[v1\|v2]` | Support and resistance levels. `v1` is the default. `v2` uses multiple touch points. Sensitivity comes from `PLOT_SNR_SENSITIVITY`. |
| `--dlv` | — | Delivery mode. Colors volume bars by delivery level (`DLV_L1/L2/L3`). |

### Plugin indicators

Each entry in `CHART_PLUGINS` in `user.json` adds a flag. The flag name comes from the plugin's `option`, `name` or key, lowercased with `_` changed to `-`. The bundled plugins in `src/renderer/plugins/` are:

| Plugin module | Options (in `user.json`) and defaults |
|---------------|------------------------|
| `rsi` | `period` 14, `overbought` 70, `oversold` 30, `line_color`, `overbought_color`, `oversold_color`, `plot_panel` `"lower"`, `secondary_y` |
| `macd` | `fastlen` 12, `slowlen` 26, `siglen` 9, `source` `"Close"`, `line_color`, `signal_color`, `hist_positive_color`, `hist_negative_color`, `line_width`, `signal_width`, `plot_panel`, `ylabel` |
| `atr` | `period` 14, `line_color`, `width`, `plot_panel` `"lower"`, `secondary_y`, `label`, `ylabel` |
| `bollinger_bands` | `length` 20, `mult` 2.0, `source` `"Close"`, `basis_color`, `upper_color`, `lower_color`, `basis_width`, `band_width`, `plot_panel` 0 |
| `supertrend` | `factor` 3, `atr_length` 10, `up_color`, `down_color`, `width` |

Common keys: `name` (the module to load), `help` (the `--help` text), `option` (the flag name) and `lookback` (extra candles to load so the indicator can warm up).

```json
{
  "CHART_PLUGINS": {
    "RSI":  { "name": "rsi", "period": 14, "lookback": 14 },
    "BB":   { "name": "bollinger_bands", "option": "bb", "lookback": 20 }
  }
}
```

```bash
python chart.py --sym tcs --rsi --bb
```

To write your own plugin, see `src/renderer/plugins/plugin-ai-prompt.md`.

## Display options

| Flag | Argument | Description |
|------|----------|-------------|
| `--tf` | `d\|w\|m\|q` | Timeframe: daily (default), weekly, monthly or quarterly. |
| `--period` | `int` | Number of candles to plot. Defaults: `PLOT_DAYS` 180, `PLOT_WEEKS` 180, `PLOT_MONTHS` 140, `PLOT_QUARTERS` 60. |
| `-d`, `--date` | `YYYY-MM-DD` | Plots data up to this date. |
| `-s`, `--save` | — | Saves PNGs to `src/SAVED_CHARTS/` (or `SAVED_CHARTS/<WATCH>/` for a watchlist) instead of opening a window. |
| `-r`, `--resume` | — | Resumes a watchlist from the last chart viewed. Only works with `--watch`. |
| `-i`, `--index` | `[NAME]` | The index plotted with breadth indicators. Default `nifty 500`. Only works with `-b`. Accepts aliases. |

## Presets

A preset saves display settings (indicators, timeframe, period and so on) under a name. Sources (`--sym`, `--watch`, `-f`, `-b`, `-i`, `-r`) are never stored.

| Flag | Argument | Description |
|------|----------|-------------|
| `--preset-save` | `NAME` | Saves the current display settings. Must be used with a source. |
| `--preset` | `NAME` | Loads a preset. Must be used with a source. Flags typed on the command line override the preset. |
| `--preset-rm` | `NAME` | Deletes a preset. |

```bash
python chart.py --sym tcs --rs -v --sma 20 50 --tf w --preset-save swing
python chart.py --watch sectors --preset swing
python chart.py --sym infy --preset swing --tf d     # override the timeframe
```

## Management commands

These run alone, with no source.

| Flag | Argument | Description |
|------|----------|-------------|
| `--watch-add` | `NAME FILE` | Saves a watchlist file (one symbol per line) as `NAME`. |
| `--watch-rm` | `NAME` | Removes a watchlist and its resume position. |
| `--ls` | — | Lists watchlists, presets and index aliases. |

Watchlist and preset names are stored in uppercase.

## Index aliases

You can use these with `--sym` and `-i`.

| Alias | Index |
|-------|-------|
| `n50` | nifty 50 |
| `n100` | nifty 100 |
| `n200` | nifty 200 |
| `n500` | nifty 500 |
| `next50` | nifty next 50 |
| `m50` | nifty midcap 50 |
| `m100` | nifty midcap 100 |
| `mselect` | nifty midcap select |
| `s50` | nifty smallcap 50 |
| `s100` | nifty smallcap 100 |
| `nbank` | nifty bank |
| `nfin` | nifty financial services |
| `ttlmkt` | nifty total market |

## Keyboard and mouse controls (interactive)

Press `H` on the chart to show or hide this list.

**Navigation and general**

| Key | Action |
|-----|--------|
| `n` / `p` | Next / previous chart |
| `<number>` then `j` | Jump to chart number |
| `a` | Add the current symbol to the selections. They are saved to `src/selections.csv` when you quit. |
| `d` | Turn draw mode on or off |
| `H` | Show or hide help |
| `q` | Quit. Saves drawings and selections. |
| `f` | Full screen (matplotlib) |
| `r` | Reset the view (matplotlib) |
| `g` | Turn the major grid on or off (matplotlib) |
| `o` | Zoom to a rectangle (matplotlib) |

**Draw mode**

| Input | Draws or does |
|-------|-------|
| Left click | Horizontal line |
| `Shift` + left click | Trend line (two points) |
| `Ctrl` + left click | Continuous segments |
| `Ctrl` + `Shift` + left click | Horizontal segment (two points) |
| Release the modifier key | Cancels the drawing in progress |
| Right click on a line | Deletes that line |
| `Shift` + right click | Deletes all lines on the symbol |

With `MAGNET_MODE` on (the default), clicks snap to the nearest OHLC price. Drawings are saved per symbol and timeframe in `src/data/drawings.json`.

## Examples

```bash
python chart.py --sym tcs infy reliance --rs --m-rs -v --sma 20 50 200
python chart.py --sym n50 nbank --tf w
python chart.py --sym hdfcbank --dlv --vol-sma 30 --snr v2
python chart.py --sym tcs -d 2024-03-28 --period 250
python chart.py -f ~/lists/momentum.txt -s --tf w
python chart.py --watch-add MOMO ~/lists/momentum.txt
python chart.py --watch momo -r
python chart.py -b                                   # default breadth set
python chart.py -b 50 200 adline -i n50
python chart.py --ls
```
