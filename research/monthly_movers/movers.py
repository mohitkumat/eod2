"""
Monthly movers: predict which stocks are likely to gain 10%+ over the next month.

Subcommands (run with the project venv from the repo root):

    venv/bin/python research/monthly_movers/movers.py build      # features + labels -> cache
    venv/bin/python research/monthly_movers/movers.py backtest   # walk-forward evaluation
    venv/bin/python research/monthly_movers/movers.py predict    # score latest date per index

Design
------
* Period: --period auto (default) uses calendar months when the data ends on a
          month-end, otherwise rolling 30-day periods anchored on the last data
          date (D, D-30, D-60, ... each snapped to the last trading day on or
          before it), so a mid-month run predicts the next 30 days with a model
          trained on the same kind of samples. --period calendar / rolling
          force one or the other.
* Sample: every stock at every period end.
* Label (--target touch, default): next period's highest high >= this
          period-end close * 1.10, i.e. +10% touched at any point in the period.
          The paired risk label is the lowest low <= -10%; up_first records
          whether +10% was touched before -10%.
          --target close: next period-end close vs this period-end close.
* Ranking score = P(up10) + --w-high if the close is >= 80% of the 52-week high
          + --w-industry if the stock's industry is trending (top third of
          industries by momentum and most of its stocks above their 50 DMA).
          Industries come from the Industry column of the constituents files.
* Features use only data up to the sample date (trailing windows).
* Model:  gradient boosted trees, trained on every liquid stock; the index
          is applied as a filter on the scored universe.
* Backtest: expanding-window walk-forward, retrained each January on labels
          that were fully known by then. Historical index membership is not
          available, so the backtest uses liquidity-rank proxies:
          top 50 ~ Nifty 50, top 500 ~ Nifty 500, rank 501-750 ~ Microcap 250.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "src" / "eod2_data"
DAILY = DATA / "daily"
HERE = Path(__file__).resolve().parent
CACHE = HERE / "cache"
OUT = HERE / "output"
CONSTITUENTS = HERE / "constituents"

THRESH = 0.10
MIN_HISTORY = 260  # trading days needed before a stock is sampled
MIN_TV = 1e7  # min median daily traded value (Rs) to be eligible
START = "2008-01-01"
MARKET_INDEX = "nifty 500.csv"
PERIOD_DAYS = 30  # length of a rolling period, in calendar days
PERIODS = ("auto", "calendar", "rolling")
CACHE_VERSION = 2

# Ranking tilts on top of the model's P(up10)
NEAR_HIGH = -0.20  # close >= 80% of the 52-week high
IND_TOP = 2 / 3  # industry momentum percentile needed to count as trending
IND_MIN_ABOVE50 = 0.5  # and at least half its stocks above their 50 DMA
MIN_IND_STOCKS = 5  # industries with fewer liquid stocks on a date get no score
W_HIGH = 0.05
W_IND = 0.05

INDEX_FILES = {
    "nifty50": "ind_nifty50list.csv",
    "nifty500": "ind_nifty500list.csv",
    "midcap150": "ind_niftymidcap150list.csv",
    "smallcap250": "ind_niftysmallcap250list.csv",
    "microcap250": "ind_niftymicrocap250_list.csv",
}

PROXY_UNIVERSES = {
    "N50~ (liq rank 1-50)": (1, 50),
    "N500~ (liq rank 1-500)": (1, 500),
    "Micro250~ (liq rank 501-750)": (501, 750),
}

FEATURES = [
    "ret_5d", "ret_1m", "ret_3m", "ret_6m", "ret_12m", "mom_12_1",
    "dist_52wh", "dist_52wl", "px_sma20", "px_sma50", "px_sma200",
    "sma50_sma200", "sma50_slope",
    "vol_20", "vol_60", "vol_ratio", "atr_pct", "range_20", "range_60",
    "maxret_21", "minret_21", "updays_21", "bigdays_60",
    "log_tv", "tv_surge", "vol_surge_5", "dlv_20", "dlv_ratio",
    "log_price", "age_days",
    # cross-sectional ranks (percentile within the month)
    "r_ret_1m", "r_ret_3m", "r_ret_6m", "r_vol_20", "r_log_tv", "r_dist_52wh",
    # market regime
    "mkt_ret_1m", "mkt_ret_3m", "mkt_px_sma200", "breadth_200", "breadth_50",
    "xs_disp_1m", "month",
]


# --------------------------------------------------------------------------- #
# Loading
# --------------------------------------------------------------------------- #
def etf_symbols() -> set[str]:
    """Mutual fund / ETF units have ISINs starting with INF."""
    m = json.loads((DATA / "isin_symbol_map.json").read_text())["sym2isin"]
    return {s.lower() for s, isin in m.items() if isin.startswith("INF")}


def market_calendar() -> pd.DataFrame:
    mkt = pd.read_csv(DAILY / MARKET_INDEX, index_col="Date", parse_dates=True)
    mkt = mkt[["Close"]].astype(float).sort_index()
    return mkt


def month_ends(dates: pd.DatetimeIndex) -> pd.DatetimeIndex:
    s = pd.Series(dates, index=dates)
    return pd.DatetimeIndex(s.groupby(dates.to_period("M")).max().values)


def at_month_end(cal: pd.DatetimeIndex) -> bool:
    last = cal[-1]
    return (last + pd.offsets.BDay(1)).month != last.month


def rolling_ends(cal: pd.DatetimeIndex, days: int = PERIOD_DAYS) -> pd.DatetimeIndex:
    """Last date, last - 30d, last - 60d, ..., each snapped to the last trading
    day on or before it."""
    last = cal[-1]
    n = (last - cal[0]).days // days + 1
    targets = last - pd.to_timedelta(np.arange(n) * days, unit="D")
    idx = cal.searchsorted(targets, side="right") - 1
    return cal[np.unique(idx[idx >= 0])]


def period_ends(cal: pd.DatetimeIndex, period: str = "auto") -> tuple[pd.DatetimeIndex, str]:
    """Sample dates and the mode actually used ('calendar' or 'rolling')."""
    if period == "calendar" or (period == "auto" and at_month_end(cal)):
        return month_ends(cal), "calendar"
    return rolling_ends(cal), "rolling"


def stock_features(df: pd.DataFrame) -> pd.DataFrame:
    c, h, lo, v = df["Close"], df["High"], df["Low"], df["Volume"]
    r = c.pct_change()
    lr = np.log(c).diff()
    tv = c * v
    f = pd.DataFrame(index=df.index)
    f["close"] = c
    f["ret_5d"] = c / c.shift(5) - 1
    f["ret_1m"] = c / c.shift(21) - 1
    f["ret_3m"] = c / c.shift(63) - 1
    f["ret_6m"] = c / c.shift(126) - 1
    f["ret_12m"] = c / c.shift(252) - 1
    f["mom_12_1"] = c.shift(21) / c.shift(252) - 1
    f["dist_52wh"] = c / h.rolling(252, min_periods=120).max() - 1
    f["dist_52wl"] = c / lo.rolling(252, min_periods=120).min() - 1
    sma20, sma50, sma200 = (c.rolling(n).mean() for n in (20, 50, 200))
    f["px_sma20"] = c / sma20 - 1
    f["px_sma50"] = c / sma50 - 1
    f["px_sma200"] = c / sma200 - 1
    f["sma50_sma200"] = sma50 / sma200 - 1
    f["sma50_slope"] = sma50 / sma50.shift(21) - 1
    f["vol_20"] = lr.rolling(20).std()
    f["vol_60"] = lr.rolling(60).std()
    f["vol_ratio"] = f["vol_20"] / f["vol_60"]
    tr = pd.concat([h - lo, (h - c.shift()).abs(), (lo - c.shift()).abs()], axis=1).max(axis=1)
    f["atr_pct"] = tr.rolling(14).mean() / c
    f["range_20"] = h.rolling(20).max() / lo.rolling(20).min() - 1
    f["range_60"] = h.rolling(60).max() / lo.rolling(60).min() - 1
    f["maxret_21"] = r.rolling(21).max()
    f["minret_21"] = r.rolling(21).min()
    f["updays_21"] = (r > 0).astype(float).rolling(21).mean()
    f["bigdays_60"] = (r.abs() >= 0.049).astype(float).rolling(60).sum()
    tv_med = tv.rolling(120, min_periods=60).median()
    f["tv_med"] = tv_med
    f["log_tv"] = np.log1p(tv_med)
    f["tv_surge"] = tv.rolling(20).mean() / tv.rolling(120, min_periods=60).mean()
    f["vol_surge_5"] = v.rolling(5).mean() / v.rolling(60).mean()
    if "DLV_QTY" in df:
        dlv = (df["DLV_QTY"] / v.replace(0, np.nan)).clip(0, 1)
        f["dlv_20"] = dlv.rolling(20, min_periods=10).mean()
        f["dlv_ratio"] = f["dlv_20"] / dlv.rolling(120, min_periods=40).mean()
    else:
        f["dlv_20"] = np.nan
        f["dlv_ratio"] = np.nan
    f["log_price"] = np.log(c)
    f["age_days"] = np.arange(len(c), dtype=float)
    return f.replace([np.inf, -np.inf], np.nan)


def touch_labels(df: pd.DataFrame, me: pd.DatetimeIndex) -> pd.DataFrame:
    """Path over the next period, relative to this period-end close.

    For a sample at period end me[k], the window is the trading days in
    (me[k], me[k+1]]. Returns, indexed by period-end date:
      fwd_max / fwd_min  highest high / lowest low vs the base close
      t_up / t_dn        trading-day offset of the first +THRESH / -THRESH touch
    """
    k = np.searchsorted(me.values, df.index.values, side="left") - 1
    ok = k >= 0
    kk = k[ok]
    base = df["Close"].reindex(me[kk]).to_numpy()
    win = pd.DataFrame(
        {
            "k": kk,
            "h": df["High"].to_numpy()[ok] / base - 1,
            "l": df["Low"].to_numpy()[ok] / base - 1,
        }
    )
    win["pos"] = win.groupby("k").cumcount()
    g = win.groupby("k")
    agg = pd.DataFrame(
        {
            "fwd_max": g["h"].max(),
            "fwd_min": g["l"].min(),
            "t_up": win["pos"].where(win["h"] >= THRESH).groupby(win["k"]).min(),
            "t_dn": win["pos"].where(win["l"] <= -THRESH).groupby(win["k"]).min(),
        }
    )
    agg.index = me[agg.index.to_numpy()]
    return agg


def load_universe(cal: pd.DatetimeIndex, me: pd.DatetimeIndex) -> pd.DataFrame:
    etfs = etf_symbols()
    me_set = set(me)
    frames = []
    files = sorted(p for p in DAILY.glob("*.csv"))
    for i, p in enumerate(files, 1):
        sym = p.stem
        if sym in etfs:
            continue
        with p.open() as fh:
            if "P/E" in fh.readline():  # index file
                continue
        df = pd.read_csv(p, index_col="Date", parse_dates=True)
        if len(df) < MIN_HISTORY or df["Series"].iloc[-1] in ("SM", "ST", "SZ"):
            continue
        df = df[~df.index.duplicated(keep="last")].sort_index()
        f = stock_features(df)
        # forward label: next period-end close / this period-end close
        m = f[f.index.isin(me_set)]
        if m.empty:
            continue
        m = m[m.index >= START]
        nxt_close = m["close"].shift(-1)
        nxt_date = pd.Series(m.index, index=m.index).shift(-1)
        m = m.assign(symbol=sym, fwd_ret=nxt_close / m["close"] - 1, fwd_date=nxt_date)
        # forward return is only valid if next sample is the *next* period end
        me_pos = {d: k for k, d in enumerate(me)}
        cur = m.index.map(lambda d: me_pos.get(d, -10))
        nxt = m["fwd_date"].map(lambda d: me_pos.get(d, -100) if pd.notna(d) else -100)
        m.loc[np.asarray(nxt) != np.asarray(cur) + 1, ["fwd_ret", "fwd_date"]] = np.nan
        m = m.join(touch_labels(df, me))
        m = m[m["age_days"] >= MIN_HISTORY]
        frames.append(m)
        if i % 500 == 0:
            print(f"  {i}/{len(files)} files", file=sys.stderr)
    out = pd.concat(frames)
    out.index.name = "date"
    return out.reset_index()


def add_cross_section(d: pd.DataFrame, mkt: pd.DataFrame) -> pd.DataFrame:
    d = d[d["tv_med"] >= MIN_TV].copy()
    g = d.groupby("date")
    for col in ("ret_1m", "ret_3m", "ret_6m", "vol_20", "log_tv", "dist_52wh"):
        d["r_" + col] = g[col].rank(pct=True)
    d["liq_rank"] = g["tv_med"].rank(ascending=False, method="first")
    d["breadth_200"] = g["px_sma200"].transform(lambda s: (s > 0).mean())
    d["breadth_50"] = g["px_sma50"].transform(lambda s: (s > 0).mean())
    d["xs_disp_1m"] = g["ret_1m"].transform("std")
    mc = mkt["Close"]
    mf = pd.DataFrame(
        {
            "mkt_ret_1m": mc / mc.shift(21) - 1,
            "mkt_ret_3m": mc / mc.shift(63) - 1,
            "mkt_px_sma200": mc / mc.rolling(200).mean() - 1,
        }
    )
    d = d.merge(mf, left_on="date", right_index=True, how="left")
    d["month"] = d["date"].dt.month
    d["near_high"] = (d["dist_52wh"] >= NEAR_HIGH).astype(float).where(d["dist_52wh"].notna())
    d = add_industry(d)
    valid = d["fwd_ret"].notna()
    d.loc[~valid, ["fwd_max", "fwd_min", "t_up", "t_dn"]] = np.nan

    def lab(cond):
        return cond.astype(float).where(valid)

    d["y_up_close"] = lab(d["fwd_ret"] >= THRESH)
    d["y_dn_close"] = lab(d["fwd_ret"] <= -THRESH)
    d["y_up_touch"] = lab(d["fwd_max"] >= THRESH)
    d["y_dn_touch"] = lab(d["fwd_min"] <= -THRESH)
    # +10% touched strictly before any -10% touch (same day = ambiguous -> no)
    d["up_first"] = lab(d["t_up"].notna() & (d["t_dn"].isna() | (d["t_up"] < d["t_dn"])))
    return d


def industry_map() -> dict[str, str]:
    """Symbol -> industry from the Industry column of the constituents files."""
    m: dict[str, str] = {}
    for f in INDEX_FILES.values():
        p = CONSTITUENTS / f
        if p.exists():
            c = pd.read_csv(p)
            for sym, ind in zip(c["Symbol"].str.strip().str.lower(), c["Industry"].str.strip()):
                m.setdefault(sym, ind)
    if not m:
        print("No constituents files: industry scores will be empty", file=sys.stderr)
    return m


IND_COLS = ["ind_ret_1m", "ind_ret_3m", "ind_ret_6m", "ind_above50"]


def add_industry(d: pd.DataFrame) -> pd.DataFrame:
    """Per date and industry: median 1/3/6m return and share of stocks above
    their 50 DMA. ind_mom is the industry's percentile among industries on that
    date (average rank of those four); ind_trending flags the top third that
    also has most stocks above the 50 DMA."""
    d = d.assign(industry=d["symbol"].map(industry_map()))
    k = d[d["industry"].notna()].assign(above50=lambda x: (x["px_sma50"] > 0).astype(float))
    g = k.groupby(["date", "industry"])
    ind = pd.DataFrame(
        {
            "ind_ret_1m": g["ret_1m"].median(),
            "ind_ret_3m": g["ret_3m"].median(),
            "ind_ret_6m": g["ret_6m"].median(),
            "ind_above50": g["above50"].mean(),
            "ind_n": g.size(),
        }
    )
    ind = ind[ind["ind_n"] >= MIN_IND_STOCKS]
    comp = ind.groupby(level="date")[IND_COLS].rank(pct=True).mean(axis=1)
    ind["ind_mom"] = comp.groupby(level="date").rank(pct=True)
    ind["ind_trending"] = ((ind["ind_mom"] >= IND_TOP) & (ind["ind_above50"] >= IND_MIN_ABOVE50)).astype(float)
    return d.merge(ind.reset_index(), on=["date", "industry"], how="left")


def add_score(p: pd.DataFrame, w_high: float, w_ind: float) -> pd.DataFrame:
    """Ranking score: model P(up10) plus the near-52w-high and trending-industry tilts."""
    return p.assign(
        score=p["p_up"] + w_high * p["near_high"].fillna(0) + w_ind * p["ind_trending"].fillna(0)
    )


TARGETS = ("touch", "close")


def set_target(d: pd.DataFrame, target: str) -> pd.DataFrame:
    """touch: high touches +10% / low touches -10% at any point next month.
    close: next period-end close is >= +10% / <= -10%."""
    return d.assign(y_up=d[f"y_up_{target}"], y_dn=d[f"y_dn_{target}"])


def cache_meta(cal: pd.DatetimeIndex, period: str) -> dict:
    return {"version": CACHE_VERSION, "asof": str(cal[-1].date()), "period": period}


def build(period: str = "auto") -> pd.DataFrame:
    mkt = market_calendar()
    cal = mkt.index
    me, mode = period_ends(cal, period)
    print(f"Market calendar {cal[0].date()} .. {cal[-1].date()}, {len(me)} {mode} periods "
          f"(last {me[-1].date()})", file=sys.stderr)
    d = load_universe(cal, me)
    # Calendar mode only: the last date is a partial month unless the next
    # business day is in a new month, so a return ending there is not a
    # full-month label. Rolling periods end on the last date by construction.
    last = cal[-1]
    if mode == "calendar" and not at_month_end(cal):
        d.loc[d["fwd_date"] == last, ["fwd_ret", "fwd_date"]] = np.nan
    d = add_cross_section(d, mkt)
    d["period_mode"] = mode
    CACHE.mkdir(exist_ok=True)
    d.to_pickle(CACHE / "dataset.pkl")
    (CACHE / "dataset_meta.json").write_text(json.dumps(cache_meta(cal, period)))
    print(f"Dataset: {len(d):,} rows, {d['symbol'].nunique()} symbols, "
          f"{d['date'].nunique()} dates, labelled {d['y_up_touch'].notna().sum():,}", file=sys.stderr)
    return d


def load_dataset(period: str = "auto") -> pd.DataFrame:
    """Cached dataset, rebuilt when the data has a newer date, the period mode
    differs, or the cache is from an older version: rolling periods move with
    the last date."""
    p, mp = CACHE / "dataset.pkl", CACHE / "dataset_meta.json"
    want = cache_meta(market_calendar().index, period)
    if p.exists() and mp.exists() and json.loads(mp.read_text()) == want:
        return pd.read_pickle(p)
    print(f"Cache missing or stale (want {want}): rebuilding", file=sys.stderr)
    return build(period)


# --------------------------------------------------------------------------- #
# Model
# --------------------------------------------------------------------------- #
def make_model():
    from sklearn.ensemble import HistGradientBoostingClassifier

    return HistGradientBoostingClassifier(
        max_iter=400,
        learning_rate=0.04,
        max_leaf_nodes=31,
        min_samples_leaf=400,
        l2_regularization=1.0,
        max_features=0.7,
        random_state=7,
    )


def fit(train: pd.DataFrame, target: str):
    t = train[train[target].notna()]
    model = make_model()
    model.fit(t[FEATURES], t[target].astype(int))
    return model


def walk_forward(d: pd.DataFrame, first_year: int = 2013) -> pd.DataFrame:
    labelled = d[d["fwd_ret"].notna()]
    years = sorted(y for y in labelled["date"].dt.year.unique() if y >= first_year)
    preds = []
    for y in years:
        test = labelled[labelled["date"].dt.year == y]
        start = test["date"].min()
        train = labelled[labelled["fwd_date"] <= start]  # labels known at retrain time
        mu = fit(train, "y_up")
        md = fit(train, "y_dn")
        t = test.copy()
        t["p_up"] = mu.predict_proba(t[FEATURES])[:, 1]
        t["p_dn"] = md.predict_proba(t[FEATURES])[:, 1]
        preds.append(t)
        print(f"  {y}: train {len(train):,} rows, test {len(t):,}", file=sys.stderr)
    return pd.concat(preds)


def evaluate(p: pd.DataFrame, target: str, w_high: float = W_HIGH, w_ind: float = W_IND) -> str:
    from sklearn.metrics import roc_auc_score

    mode = p["period_mode"].iloc[0] if "period_mode" in p else "calendar"
    lines = [f"# Target: {target} (+/-{THRESH:.0%}), {mode} periods. up1st = touched +{THRESH:.0%} "
             f"before -{THRESH:.0%}; maxup = mean best gain within the period; close = mean period-end return",
             f"# score = P(up10) + {w_high:g} if close >= {1 + NEAR_HIGH:.0%} of 52w high "
             f"+ {w_ind:g} if industry trending.",
             "# Caveat: industries are known only for today's index members, so the industry tilt "
             "can only lift stocks that survived into today's indices (survivorship bias)."]
    scorers = {
        "score (P(up10) + tilts)": "score",
        "P(up10) + near-high tilt": "score_high",
        "P(up10) + industry tilt": "score_ind",
        "model P(up10)": "p_up",
        "model P(up10)-P(dn10)": "edge",
        "baseline: 20d volatility": "vol_20",
        "baseline: 3m momentum": "ret_3m",
    }
    p = add_score(p, w_high, w_ind).assign(
        edge=p["p_up"] - p["p_dn"],
        score_high=add_score(p, w_high, 0)["score"],
        score_ind=add_score(p, 0, w_ind)["score"],
    )
    for uname, (lo, hi) in PROXY_UNIVERSES.items():
        u = p[(p["liq_rank"] >= lo) & (p["liq_rank"] <= hi)]
        k = 5 if hi <= 50 else 25
        base_up, base_dn = u["y_up"].mean(), u["y_dn"].mean()
        lines.append(f"\n## {uname}  — {u['date'].nunique()} periods, {len(u):,} stock-periods")
        lines.append(f"Base rate: +10% = {base_up:.1%}, -10% = {base_dn:.1%}, "
                     f"up1st = {u['up_first'].mean():.1%}, maxup {u['fwd_max'].mean():+.2%}, "
                     f"close {u['fwd_ret'].mean():+.2%}")
        lines.append(f"Top {k} picks each period:")
        lines.append(f"{'scorer':28s} {'AUC':>6s} {'hit+10':>7s} {'lift':>5s} {'hit-10':>7s} "
                     f"{'up1st':>6s} {'maxup':>7s} {'close':>7s} {'pers>base':>11s}")
        for sname, col in scorers.items():
            try:
                auc = roc_auc_score(u["y_up"], u[col].fillna(u[col].median()))
            except ValueError:
                auc = float("nan")
            top = u.sort_values(col, ascending=False).groupby("date").head(k)
            mon = top.groupby("date")["y_up"].mean()
            mon_base = u.groupby("date")["y_up"].mean().reindex(mon.index)
            lines.append(
                f"{sname:28s} {auc:6.3f} {top['y_up'].mean():7.1%} "
                f"{top['y_up'].mean() / base_up:5.2f} {top['y_dn'].mean():7.1%} "
                f"{top['up_first'].mean():6.1%} {top['fwd_max'].mean():+7.2%} {top['fwd_ret'].mean():+7.2%} "
                f"{(mon > mon_base).mean():11.0%}"
            )
        # calibration / decile table for the model
        u = u.assign(dec=u.groupby("date")["p_up"].rank(pct=True).mul(10).clip(upper=9.999).astype(int) + 1)
        tab = u.groupby("dec").agg(p_up=("p_up", "mean"), hit_up=("y_up", "mean"),
                                   hit_dn=("y_dn", "mean"), fwd=("fwd_ret", "mean"))
        lines.append("Model decile (10 = highest P(up10)): predicted vs realised")
        lines.append(tab.to_string(float_format=lambda x: f"{x:.3f}"))
    # by year, N500 proxy
    u = p[p["liq_rank"] <= 500]
    top = u.sort_values("p_up", ascending=False).groupby("date").head(25)
    tops = u.sort_values("score", ascending=False).groupby("date").head(25)
    yr = pd.DataFrame({
        "base_up": u.groupby(u["date"].dt.year)["y_up"].mean(),
        "top25_up": top.groupby(top["date"].dt.year)["y_up"].mean(),
        "top25s_up": tops.groupby(tops["date"].dt.year)["y_up"].mean(),
        "top25_dn": top.groupby(top["date"].dt.year)["y_dn"].mean(),
        "top25_up1st": top.groupby(top["date"].dt.year)["up_first"].mean(),
        "top25_ret": top.groupby(top["date"].dt.year)["fwd_ret"].mean(),
        "univ_ret": u.groupby(u["date"].dt.year)["fwd_ret"].mean(),
    })
    lines.append("\n## By year — N500~ proxy, top 25 by P(up10) (top25s_* = top 25 by score)")
    lines.append(yr.to_string(float_format=lambda x: f"{x:.3f}"))
    return "\n".join(lines)


def feature_importance(d: pd.DataFrame, target: str = "y_up", n: int = 15) -> str:
    from sklearn.inspection import permutation_importance

    lab = d[d["fwd_ret"].notna()]
    cut = lab["date"].max() - pd.DateOffset(years=3)
    tr, te = lab[lab["fwd_date"] <= cut], lab[lab["date"] > cut]
    m = fit(tr, target)
    te = te.sample(min(len(te), 40000), random_state=1)
    r = permutation_importance(m, te[FEATURES], te[target].astype(int), scoring="roc_auc",
                               n_repeats=3, random_state=1)
    s = pd.Series(r.importances_mean, index=FEATURES).sort_values(ascending=False)
    return "\n".join(f"  {k:16s} {v:+.4f}" for k, v in s.head(n).items())


# --------------------------------------------------------------------------- #
# Prediction
# --------------------------------------------------------------------------- #
def load_constituents(name: str) -> set[str]:
    p = CONSTITUENTS / INDEX_FILES[name]
    if not p.exists():
        raise SystemExit(f"Missing {p}. Download it from https://www.niftyindices.com/IndexConstituent/{INDEX_FILES[name]}")
    return set(pd.read_csv(p)["Symbol"].str.strip().str.lower())


def print_industries(live: pd.DataFrame) -> None:
    ind = (live.dropna(subset=["ind_mom"]).groupby("industry")
           [["ind_mom", "ind_trending", "ind_ret_1m", "ind_ret_3m", "ind_ret_6m", "ind_above50", "ind_n"]]
           .first().sort_values("ind_mom", ascending=False))
    print(f"\nIndustry momentum (trending = top {1 - IND_TOP:.0%} and >= {IND_MIN_ABOVE50:.0%} above 50 DMA):")
    print(ind.to_string(float_format=lambda x: f"{x:.3f}"))


def predict(d: pd.DataFrame, indices: list[str], top: int, target: str,
            w_high: float = W_HIGH, w_ind: float = W_IND) -> None:
    asof = d["date"].max()
    labelled = d[d["fwd_ret"].notna()]
    mu, md = fit(labelled, "y_up"), fit(labelled, "y_dn")
    live = d[d["date"] == asof].copy()
    live["p_up"] = mu.predict_proba(live[FEATURES])[:, 1]
    live["p_dn"] = md.predict_proba(live[FEATURES])[:, 1]
    live["edge"] = live["p_up"] - live["p_dn"]
    live = add_score(live, w_high, w_ind)
    OUT.mkdir(exist_ok=True)
    cols = ["symbol", "score", "p_up", "p_dn", "edge", "near_high", "industry", "ind_trending",
            "close", "ret_1m", "ret_3m", "dist_52wh", "vol_20", "px_sma200", "dlv_20"]
    mode = d["period_mode"].iloc[0]
    print(f"Target: {target}, {mode} periods.  As-of {asof.date()}  "
          f"(labels used up to {labelled['fwd_date'].max().date()})")
    print(f"score = P(up10) + {w_high:g} if close >= {1 + NEAR_HIGH:.0%} of 52w high "
          f"+ {w_ind:g} if industry trending")
    print_industries(live)
    for name in indices:
        members = load_constituents(name)
        s = live[live["symbol"].isin(members)].sort_values("score", ascending=False)
        missing = len(members) - len(s)
        path = OUT / f"{name}_{target}_{asof.date()}.csv"
        s[cols].to_csv(path, index=False, float_format="%.4f")
        print(f"\n== {name}: {len(s)} scored ({missing} not scored: too new / illiquid) -> {path}")
        print(s[cols].head(top).to_string(index=False, float_format=lambda x: f"{x:.3f}"))


FEATURE_GROUPS = {
    "volatility": ["vol_20", "vol_60", "vol_ratio", "atr_pct", "range_20", "range_60",
                   "maxret_21", "minret_21", "bigdays_60", "r_vol_20"],
    "drawdown/52w": ["dist_52wh", "dist_52wl", "r_dist_52wh"],
    "short-term move": ["ret_5d", "ret_1m", "r_ret_1m", "updays_21", "px_sma20"],
    "trend (DMA)": ["px_sma50", "px_sma200", "sma50_sma200", "sma50_slope"],
    "momentum 3-12m": ["ret_3m", "ret_6m", "ret_12m", "mom_12_1", "r_ret_3m", "r_ret_6m"],
    "volume/liquidity": ["log_tv", "r_log_tv", "tv_surge", "vol_surge_5"],
    "delivery": ["dlv_20", "dlv_ratio"],
    "price/age": ["log_price", "age_days"],
}
MARKET_FEATURES = ["mkt_ret_1m", "mkt_ret_3m", "mkt_px_sma200", "breadth_200", "breadth_50",
                   "xs_disp_1m", "month"]


def explain(d: pd.DataFrame, index: str, top: int, target: str,
            w_high: float = W_HIGH, w_ind: float = W_IND) -> None:
    """Why does each top stock score high? Occlusion attribution: set one feature
    group to the index median (same date) and measure the drop in P(up).
    Market features are identical for all stocks, so they set the baseline.
    The near-high and industry tilts are added on top of P(up)."""
    asof = d["date"].max()
    labelled = d[d["fwd_ret"].notna()]
    mu = fit(labelled, "y_up")
    live = d[d["date"] == asof]
    live = live[live["symbol"].isin(load_constituents(index))].copy()
    live["p_up"] = mu.predict_proba(live[FEATURES])[:, 1]
    live = add_score(live, w_high, w_ind)
    med = live[FEATURES].median()

    # Baseline: a "median stock" today vs a median stock in past months
    def median_stock_p(frame: pd.DataFrame) -> float:
        return float(mu.predict_proba(frame[FEATURES].median().to_frame().T)[:, 1][0])

    hist = labelled[labelled["liq_rank"] <= 500]
    past = [median_stock_p(g) for _, g in hist.groupby("date")]
    base_now = median_stock_p(live)
    print(f"Target: {target}.  As-of {asof.date()}, index {index}")
    print(f"\nMarket baseline: a median {index} stock scores {base_now:.1%} today vs "
          f"{np.median(past):.1%} in a typical past month "
          f"(percentile {np.mean(np.array(past) < base_now):.0%} of {len(past)} months).")
    mk = live[MARKET_FEATURES].iloc[0]
    hm = labelled.groupby("date")[MARKET_FEATURES].first()
    for c in MARKET_FEATURES[:-1]:
        print(f"  {c:14s} {mk[c]:+8.3f}  (history pct {np.mean(hm[c] < mk[c]):.0%})")

    pct = live[FEATURES].rank(pct=True)
    s = live.sort_values("score", ascending=False).head(top)
    rows = []
    for idx, r in s.iterrows():
        x = r[FEATURES].to_frame().T.astype(float)
        contrib = {}
        for gname, cols in FEATURE_GROUPS.items():
            xx = x.copy()
            xx[cols] = med[cols].values
            contrib[gname] = r["p_up"] - mu.predict_proba(xx)[:, 1][0]
        xall = x.copy()
        stock_cols = [c for cols in FEATURE_GROUPS.values() for c in cols]
        xall[stock_cols] = med[stock_cols].values
        stock_total = r["p_up"] - mu.predict_proba(xall)[:, 1][0]
        t_high = w_high * (0 if pd.isna(r["near_high"]) else r["near_high"])
        t_ind = w_ind * (0 if pd.isna(r["ind_trending"]) else r["ind_trending"])
        rows.append({"symbol": r["symbol"], "score": r["score"], "p_up": r["p_up"],
                     "tilt_near_high": t_high, "tilt_industry": t_ind, "industry": r["industry"],
                     "stock_specific": stock_total, **contrib})
        drivers = sorted(contrib.items(), key=lambda kv: -kv[1])
        print(f"\n== {r['symbol'].upper()}  score={r['score']:.1%} = P(up) {r['p_up']:.1%} "
              f"+ near-high {t_high:+.1%} + industry {t_ind:+.1%} ({r['industry']})"
              f"\n   P(up): median-stock {base_now:.1%}, stock-specific {stock_total:+.1%}")
        print("   drivers: " + ", ".join(f"{k} {v:+.1%}" for k, v in drivers if abs(v) >= 0.005))
        keys = ["vol_20", "atr_pct", "bigdays_60", "dist_52wh", "dist_52wl", "ret_1m", "ret_3m",
                "px_sma200", "tv_surge", "dlv_20", "log_price"]
        print("   values (index pct): " + ", ".join(f"{k}={r[k]:.3g} ({pct.loc[idx, k]:.0%})" for k in keys))
    OUT.mkdir(exist_ok=True)
    path = OUT / f"explain_{index}_{target}_{asof.date()}.csv"
    pd.DataFrame(rows).to_csv(path, index=False, float_format="%.4f")
    print(f"\n-> {path}")


# --------------------------------------------------------------------------- #
def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    per = argparse.ArgumentParser(add_help=False)
    per.add_argument("--period", choices=PERIODS, default="auto",
                     help="auto: calendar months at a month-end, else rolling 30-day periods")
    tilt = argparse.ArgumentParser(add_help=False)
    tilt.add_argument("--w-high", type=float, default=W_HIGH,
                      help=f"score bonus when close >= {round((1 + NEAR_HIGH) * 100)}%% of the 52w high")
    tilt.add_argument("--w-industry", type=float, default=W_IND,
                      help="score bonus when the stock's industry is trending")
    sub.add_parser("build", parents=[per])
    b = sub.add_parser("backtest", parents=[per, tilt])
    b.add_argument("--first-year", type=int, default=2013)
    b.add_argument("--target", choices=TARGETS, default="touch")
    pr = sub.add_parser("predict", parents=[per, tilt])
    pr.add_argument("--index", nargs="+", default=["nifty50", "nifty500", "microcap250"],
                    choices=list(INDEX_FILES))
    pr.add_argument("--top", type=int, default=20)
    pr.add_argument("--target", choices=TARGETS, default="touch")
    ex = sub.add_parser("explain", parents=[per, tilt])
    ex.add_argument("--index", default="nifty500", choices=list(INDEX_FILES))
    ex.add_argument("--top", type=int, default=10)
    ex.add_argument("--target", choices=TARGETS, default="touch")
    a = ap.parse_args()

    if a.cmd == "build":
        build(a.period)
    elif a.cmd == "backtest":
        d = set_target(load_dataset(a.period), a.target)
        p = walk_forward(d, a.first_year)
        OUT.mkdir(exist_ok=True)
        p.to_pickle(CACHE / f"walkforward_{a.target}.pkl")
        rep = evaluate(p, a.target, a.w_high, a.w_industry)
        rep += "\n\n## Permutation importance (AUC drop, last 3 years held out)\n" + feature_importance(d)
        (OUT / f"backtest_report_{a.target}.txt").write_text(rep)
        print(rep)
    elif a.cmd == "predict":
        predict(set_target(load_dataset(a.period), a.target), a.index, a.top, a.target,
                a.w_high, a.w_industry)
    elif a.cmd == "explain":
        explain(set_target(load_dataset(a.period), a.target), a.index, a.top, a.target,
                a.w_high, a.w_industry)


if __name__ == "__main__":
    main()
