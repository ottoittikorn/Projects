"""Shared scoring and charts for the model notebooks (05 onwards).

The same rules as 04_baselines.ipynb, in one place, so every forecast is judged the same way:
- labels: per UK day, the 12 lowest prices are cheap and the 12 highest expensive (Ravi's brief)
- periods: test = the most recent 12 months, validation = the 12 months before, train = everything earlier
- measures: MAE, cheap found (of 12), expensive found (of 12), cost of 10 kWh spread over the 8 half-hours
  a forecast ranks cheapest, paid at the actual price
"""
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

TZ = "Europe/London"
TOP_N = 12          # 12 cheapest = cheap, 12 most expensive = expensive
N_BUY, KWH = 8, 10  # buy 10 kWh spread over the 8 half-hours ranked cheapest
VAL_START, TEST_START = pd.Timestamp("2024-11-23"), pd.Timestamp("2025-11-23")
PERIOD_NAMES = {"validation": "Validation: 23 Nov 2024 – 22 Nov 2025", "test": "Test: 23 Nov 2025 – 22 Nov 2026"}


def period_of(uk_day):
    """'train', 'validation' or 'test' for each UK day."""
    return np.select([uk_day >= TEST_START, uk_day >= VAL_START], ["test", "validation"], "train")


def score_day(g, forecasts):
    """Scores for one UK day. `g` holds the actual price, the true labels and one column per forecast."""
    out = {}
    n = len(g)
    true_cheap, true_exp = g["cheap12"] == 1, g["expensive12"] == 1
    for f in forecasts:
        r = g[f].rank(method="first")              # ties go to the earlier half-hour, as in the labels
        out[(f, "MAE")] = (g[f] - g["actual"]).abs().mean()
        out[(f, "cheap found")] = ((r <= TOP_N) & true_cheap).sum()
        out[(f, "expensive found")] = ((r > n - TOP_N) & true_exp).sum()
        out[(f, "cost p")] = (KWH / N_BUY) * g.loc[r <= N_BUY, "actual"].sum() / 10   # kWh × £/MWh ÷ 10 = pence
    out[("perfect", "cost p")] = (KWH / N_BUY) * g["actual"].nsmallest(N_BUY).sum() / 10
    out[("random", "cost p")] = KWH * g["actual"].mean() / 10
    return pd.Series(out)


def score(df, forecasts):
    """Daily scores on the scored days (the same 1,981 days used for the baselines)."""
    daily = df[df["scored"]].groupby("uk_day").apply(score_day, forecasts=forecasts)
    daily.columns = pd.MultiIndex.from_tuples(daily.columns)
    daily["period"] = period_of(daily.index)
    return daily


def summary(daily, forecasts, names):
    """Average of the daily scores, one column per forecast, plus perfect foresight and random times."""
    s = daily.drop(columns="period", level=0).mean()
    perfect, rand = s[("perfect", "cost p")], s[("random", "cost p")]
    random_found = TOP_N * TOP_N / 48
    t = pd.DataFrame({names[f]: {
        "MAE £/MWh": s[(f, "MAE")],
        "Cheap found (of 12)": s[(f, "cheap found")],
        "Expensive found (of 12)": s[(f, "expensive found")],
        "Cost of 10 kWh (p)": s[(f, "cost p")],
        "Extra vs perfect (p)": s[(f, "cost p")] - perfect,
        "Saving captured %": 100 * (rand - s[(f, "cost p")]) / (rand - perfect),
    } for f in forecasts})
    t["Perfect foresight"] = [0, TOP_N, TOP_N, perfect, 0, 100]
    t["Random times"] = [np.nan, random_found, random_found, rand, rand - perfect, 0]
    return t.round(1)


def plot_week(df, start, end, title, forecasts, names, colours):
    """Price panel (actual + forecasts) and, underneath, the cheap (solid) and expensive (pale) half-hours each
    forecast would label. Returns the week's daily scores as a small table."""
    w = df.loc[pd.Timestamp(start, tz=TZ):pd.Timestamp(end, tz=TZ) + pd.Timedelta(hours=23, minutes=30)].copy()
    n = w.groupby("uk_day")["actual"].transform("size")
    w["actual_cheap"], w["actual_exp"] = w["cheap12"] == 1, w["expensive12"] == 1
    for f in forecasts:
        r = w.groupby("uk_day")[f].rank(method="first")
        w[f"{f}_cheap"], w[f"{f}_exp"] = r <= TOP_N, r > n - TOP_N

    fig, (ax, strip) = plt.subplots(2, 1, figsize=(13, 5.8), sharex=True,
                                    gridspec_kw={"height_ratios": [3.2, 0.37 * (len(forecasts) + 1)]})
    ax.plot(w.index, w["actual"], color="#222222", linewidth=1.8, label="Actual price")
    for f in forecasts:
        ax.plot(w.index, w[f], color=colours[f], linewidth=1.3, label=names[f])
    ax.set_ylabel("£/MWh")
    ax.set_title(title, loc="left")
    ax.legend(loc="upper left", fontsize=9, ncol=len(forecasts) + 1)

    rows = [("Actual", "actual", "#222222")] + [(names[f], f, colours[f]) for f in forecasts]
    width = 0.5 / 24  # half an hour, in days
    for i, (_, key, colour) in enumerate(rows):
        y = len(rows) - 1 - i + 0.15
        for cls, alpha in [("cheap", 1.0), ("exp", 0.3)]:
            starts = mdates.date2num(w.index[w[f"{key}_{cls}"].to_numpy()])
            strip.broken_barh([(s, width) for s in starts], (y, 0.7), color=colour, alpha=alpha, linewidth=0)
    strip.set_yticks([len(rows) - 1 - i + 0.5 for i in range(len(rows))], [r[0] for r in rows], fontsize=9)
    strip.set_ylim(0, len(rows))
    strip.set_title("Labelled from each line's own ranking: solid = cheap 12, pale = expensive 12", loc="left", fontsize=9)
    strip.grid(axis="y", visible=False)
    for day in pd.date_range(start, end, freq="D", tz=TZ):
        for a in (ax, strip):
            a.axvline(day, color="black", linewidth=0.5, alpha=0.3)
    strip.xaxis.set_major_formatter(mdates.DateFormatter("%a %d %b", tz=TZ))
    plt.tight_layout()
    plt.show()

    s = w.groupby("uk_day").apply(lambda g: pd.Series({
        **{f"MAE {names[f]}": (g[f] - g["actual"]).abs().mean() for f in forecasts},
        **{f"cheap found {names[f]}": (g[f"{f}_cheap"] & g["actual_cheap"]).sum() for f in forecasts},
    }))
    s.index = s.index.strftime("%a %d %b")
    return s.round(1)
