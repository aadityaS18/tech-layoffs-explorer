"""Builds the Tech Layoffs Explorer (CS7DS4 Assignment 3).

Run:   python build.py      ->  writes docs/index.html (open it in any browser)
Data:  data/layoffs.csv     (Kaggle: swaptr/layoffs-2022, compiled from Layoffs.fyi)

Design: four coordinated views (A overview, B heatmap, C scatterplot, D event timeline),
each in its own panel, plus a filter panel. Charts are specified in Altair (Vega-Lite);
a small amount of JavaScript links the views and updates the key figures.
"""
import io
import json

import numpy as np
import pandas as pd
import altair as alt

TOP_N = 12          # industries shown individually; the rest are grouped as "Other"
TOP_COUNTRIES = 12  # countries offered in the country filter

# =====================================================================
# 1. Pre-processing
# =====================================================================
d = pd.read_csv("data/layoffs.csv")
d["date"] = pd.to_datetime(d["date"], errors="coerce")
d = d.dropna(subset=["date"]).sort_values("date")

# Quarter (derived, ordered) for the overview and heatmap
q = d["date"].dt.to_period("Q")
d["qstart"] = q.dt.start_time.dt.strftime("%Y-%m-%d")
d["qend"] = (q + 1).dt.start_time.dt.strftime("%Y-%m-%d")
d["quarter"] = q.astype(str)

# Keep the largest industries and group the rest, to reduce clutter
top = (d.groupby("industry")["total_laid_off"].sum()
         .drop("Other", errors="ignore").nlargest(TOP_N).index)
d["industry_grp"] = d["industry"].where(d["industry"].isin(top), "Other")
order = (d.groupby("industry_grp")["total_laid_off"].sum()
           .sort_values(ascending=False).index.tolist())
order = [i for i in order if i != "Other"] + ["Other"]

# Group the 16 funding stages into four ordered categories
STAGES = ["Early (Seed–B)", "Late (C+)", "Public (Post-IPO)", "Other / Unknown"]
STAGE_COLORS = ["#2dd4bf", "#a78bfa", "#fb923c", "#64748b"]
def stage_group(s):
    if s in ("Seed", "Series A", "Series B"):
        return STAGES[0]
    if isinstance(s, str) and s.startswith("Series"):
        return STAGES[1]
    if s == "Post-IPO":
        return STAGES[2]
    return STAGES[3]
d["stage_grp"] = d["stage"].map(stage_group)

d["pct"] = (d["percentage_laid_off"] * 100).round(1)
d["laid_off_label"] = d["total_laid_off"].map(lambda v: "not reported" if pd.isna(v) else f"{int(v):,}")
d["pct_label"] = d["pct"].map(lambda v: "not reported" if pd.isna(v) else f"{v:.0f}%")
d["date"] = d["date"].dt.strftime("%Y-%m-%d")
# Fixed vertical jitter for the timeline, so points do not jump when filtering
d["jit"] = np.clip(np.random.default_rng(7).normal(0, 0.33, len(d)), -0.95, 0.95).round(3)

cols = ["company", "country", "industry", "industry_grp", "stage", "stage_grp", "date",
        "qstart", "qend", "quarter", "total_laid_off", "pct", "laid_off_label", "pct_label", "jit"]
records = json.loads(d[cols].to_json(orient="records"))
countries = d["country"].value_counts().head(TOP_COUNTRIES).index.tolist()

# =====================================================================
# 2. Shared parameters and filters (values are set by the page's JavaScript)
# =====================================================================
P = [alt.param(name=n) for n in ("selInd", "selCountry", "selStage", "t0", "t1")]
F_COUNTRY = "!selCountry || datum.country == selCountry"
F_STAGE = "!selStage || datum.stage_grp == selStage"
F_IND = "!selInd || datum.industry_grp == selInd"
F_TIME = "!t0 || (toDate(datum.date) >= t0 && toDate(datum.date) <= t1)"

def events():
    return alt.Chart(alt.NamedData("events"))

qx = alt.X("qstart:T", title=None, axis=alt.Axis(format="%Y", tickCount="year"),
           scale=alt.Scale(domain=["2020-01-01", "2027-01-01"]))  # fixed, so filters do not move the axis

# =====================================================================
# 3. Views
# =====================================================================
# (A) Overview: quarterly totals. Dragging selects a period (interval brush).
brush = alt.selection_interval(encodings=["x"], name="period",
                               mark=alt.BrushConfig(fill="#38bdf8", fillOpacity=0.14, stroke="#38bdf8"))
view_a = events().transform_filter(F_IND).transform_filter(F_COUNTRY).transform_filter(F_STAGE).mark_bar(
    color="#38bdf8", opacity=0.9, cornerRadiusTopLeft=2, cornerRadiusTopRight=2
).encode(
    x=qx, x2="qend:T",
    y=alt.Y("sum(total_laid_off):Q", title=None, axis=alt.Axis(format="~s", tickCount=3, grid=True)),
    tooltip=[alt.Tooltip("quarter:N", title="Quarter"),
             alt.Tooltip("sum(total_laid_off):Q", title="Reported laid off", format=","),
             alt.Tooltip("count():Q", title="Events")],
).add_params(brush, *P).properties(width="container", height=58)

# (B) Heatmap: quarter × industry, luminance = total laid off (log-spaced bins).
BANDS = ["< 250", "250–1k", "1k–2.5k", "2.5k–5k", "5k–10k", "10k +"]
BAND_COLORS = ["#4a1d0c", "#7c2d12", "#b8430f", "#ea580c", "#fb923c", "#fed7aa"]
hb = events().transform_filter(F_COUNTRY).transform_filter(F_STAGE)
hy = alt.Y("industry_grp:N", sort=order, title=None, axis=alt.Axis(labelPadding=6, ticks=False, domain=False))
highlight = alt.condition("!selInd || datum.industry_grp == selInd", alt.value(1), alt.value(0.18))
heat_bg = hb.mark_rect(color="#243044", stroke="#111a2e", strokeWidth=2, cornerRadius=2).encode(
    x=qx, x2="qend:T", y=hy, opacity=highlight)
heat = hb.transform_filter("datum.total_laid_off > 0").transform_aggregate(
    total="sum(total_laid_off)", n="count()", groupby=["industry_grp", "qstart", "qend", "quarter"]
).transform_calculate(
    band="datum.total < 250 ? '< 250' : datum.total < 1000 ? '250–1k' : datum.total < 2500 ? '1k–2.5k'"
         " : datum.total < 5000 ? '2.5k–5k' : datum.total < 10000 ? '5k–10k' : '10k +'"
).mark_rect(stroke="#111a2e", strokeWidth=2, cornerRadius=2, cursor="pointer").encode(
    x=qx, x2="qend:T", y=hy,
    color=alt.Color("band:O", scale=alt.Scale(domain=BANDS, range=BAND_COLORS),
                    legend=alt.Legend(orient="top", direction="horizontal", title="Laid off per quarter",
                                      symbolType="square", titleOrient="left", offset=4)),
    opacity=highlight,
    tooltip=[alt.Tooltip("industry_grp:N", title="Industry"), alt.Tooltip("quarter:N", title="Quarter"),
             alt.Tooltip("total:Q", title="Reported laid off", format=","),
             alt.Tooltip("n:Q", title="Events with a number")],
)
view_b = (heat_bg + heat).add_params(*P).properties(width="container", height=248)

# (C) Scatterplot: size of cut (log) vs share of company, hue = funding stage.
view_c = events().transform_filter(
    "isValid(datum.total_laid_off) && isValid(datum.pct)"
).transform_filter(F_IND).transform_filter(F_COUNTRY).transform_filter(F_STAGE).transform_filter(F_TIME).mark_circle(
    size=22, opacity=0.65
).encode(
    x=alt.X("total_laid_off:Q", title="Number laid off (log scale)",
            scale=alt.Scale(type="log", domain=[2, 30000], nice=False),
            axis=alt.Axis(format="~s", values=[3, 10, 30, 100, 300, 1000, 3000, 10000, 30000], grid=True)),
    y=alt.Y("pct:Q", title="% of company laid off", scale=alt.Scale(domain=[0, 100]),
            axis=alt.Axis(grid=True, values=[0, 25, 50, 75, 100])),
    color=alt.Color("stage_grp:N", scale=alt.Scale(domain=STAGES, range=STAGE_COLORS), legend=None),
    tooltip=["company:N", "country:N", "industry:N", "stage:N", alt.Tooltip("date:T", format="%d %b %Y"),
             alt.Tooltip("total_laid_off:Q", title="Laid off", format=","),
             alt.Tooltip("pct:Q", title="% of company", format=".0f")],
).add_params(*P).properties(width="container", height=270)

# (D) Event timeline: one mark per event, area = people laid off.
td = events().transform_filter(F_IND).transform_filter(F_COUNTRY).transform_filter(F_STAGE).transform_filter(F_TIME)
tx = alt.X("date:T", title=None, axis=alt.Axis(format="%b %Y", tickCount=8, labelOverlap=True))
ty = alt.Y("industry_grp:N", sort=order, title=None, axis=alt.Axis(ticks=False, domain=False, labelPadding=6))
toff = alt.YOffset("jit:Q", scale=alt.Scale(domain=[-1, 1]))
ttip = ["company:N", "country:N", "industry:N", "stage:N", alt.Tooltip("date:T", format="%d %b %Y"),
        alt.Tooltip("laid_off_label:N", title="Laid off"), alt.Tooltip("pct_label:N", title="% of company")]
known = td.transform_filter("isValid(datum.total_laid_off)").mark_circle(
    opacity=0.38, color="#fb923c", stroke="#fdba74", strokeWidth=0.3, strokeOpacity=0.6
).encode(x=tx, y=ty, yOffset=toff, tooltip=ttip,
         size=alt.Size("total_laid_off:Q", scale=alt.Scale(type="sqrt", range=[5, 480]),
                       legend=alt.Legend(values=[100, 1000, 5000, 20000], title="People laid off",
                                         labelExpr="format(datum.value, ',')", orient="right")))
unknown = td.transform_filter("!isValid(datum.total_laid_off)").mark_point(
    size=11, filled=False, color="#64748b", opacity=0.6, strokeWidth=0.7
).encode(x=tx, y=ty, yOffset=toff, tooltip=ttip)
view_d = (unknown + known).add_params(*P).properties(width="container", height=196)

# =====================================================================
# 4. Theme and export
# =====================================================================
MUTED, INK = "#94a3b8", "#e2e8f0"
CONFIG = {
    "background": "transparent",
    "font": "Inter, system-ui, -apple-system, Segoe UI, sans-serif",
    "view": {"stroke": None},
    "axis": {"labelColor": MUTED, "titleColor": MUTED, "labelFontSize": 11, "titleFontSize": 11,
             "titleFontWeight": 500, "domainColor": "#334155", "tickColor": "#334155",
             "gridColor": "#1e293b", "grid": False},
    "legend": {"labelColor": INK, "titleColor": MUTED, "labelFontSize": 11, "titleFontSize": 11,
               "titleFontWeight": 500},
    "autosize": {"type": "fit-x", "contains": "padding"},
}

def spec(chart):
    s = chart.to_dict()
    s["config"] = CONFIG
    return s

SPECS = {k: spec(v) for k, v in {"a": view_a, "b": view_b, "c": view_c, "d": view_d}.items()}

# Vega, Vega-Lite and Vega-Embed, inlined so the page works offline
buf = io.StringIO()
alt.Chart(pd.DataFrame({"x": [1]})).mark_point().encode(x="x").save(buf, format="html", inline=True)
tmp = buf.getvalue()
libs_end = tmp.rfind("</head>", 0, tmp.index('<div class="vega-visualization"'))
LIBS = tmp[tmp.index("<head>") + 6:libs_end]

stage_opts = "".join(
    f'<label class="pill"><input type="radio" name="stage" value="{s}"><i style="background:{c}"></i>{s}</label>'
    for s, c in zip(STAGES, STAGE_COLORS))
ind_opts = "".join(f'<option value="{i}">{i}</option>' for i in order)
cty_opts = "".join(f'<option value="{c}">{c}</option>' for c in countries)

html = open("template.html", encoding="utf-8").read()
for key, val in {
    "{{LIBS}}": LIBS, "{{DATA}}": json.dumps(records, ensure_ascii=False),
    "{{SPECS}}": json.dumps(SPECS, ensure_ascii=False), "{{IND_OPTS}}": ind_opts,
    "{{CTY_OPTS}}": cty_opts, "{{STAGE_OPTS}}": stage_opts,
}.items():
    html = html.replace(key, val)
open("docs/index.html", "w", encoding="utf-8").write(html)
print(f"wrote docs/index.html: {len(d)} events, {int(d['total_laid_off'].isna().sum())} missing")
