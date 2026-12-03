"""Builds the Tech Layoffs Explorer (CS7DS4 Assignment 3).

Run:  python build.py   ->  writes docs/index.html (open in any browser)
Data: data/layoffs.csv  (Kaggle: swaptr/layoffs-2022)
"""
import pandas as pd
import altair as alt

TOP_N = 12  # industries shown individually; the rest are grouped as "Other"

# ---------- 1. Pre-processing ----------
d = pd.read_csv("data/layoffs.csv")
d["date"] = pd.to_datetime(d["date"], errors="coerce")
d = d.dropna(subset=["date"])

# Quarter start/end (derived, ordered) for the overview and heatmap
q = d["date"].dt.to_period("Q")
d["qstart"] = q.dt.start_time
d["qend"] = (q + 1).dt.start_time
d["quarter"] = q.astype(str)

# Keep the largest industries, group the rest to reduce clutter
top = (d.groupby("industry")["total_laid_off"].sum()
         .drop("Other", errors="ignore").nlargest(TOP_N).index)
d["industry_grp"] = d["industry"].where(d["industry"].isin(top), "Other")

# Group funding stages into an ordered set of categories
def stage_group(s):
    if s in ("Seed", "Series A", "Series B"):
        return "1 Early (Seed–B)"
    if isinstance(s, str) and s.startswith("Series"):
        return "2 Late (C+)"
    if s == "Post-IPO":
        return "3 Public (Post-IPO)"
    return "4 Other / Unknown"
d["stage_grp"] = d["stage"].map(stage_group)

d["missing_n"] = d["total_laid_off"].isna()
d["pct"] = d["percentage_laid_off"] * 100
d["laid_off_label"] = d["total_laid_off"].map(
    lambda v: "not reported" if pd.isna(v) else f"{int(v):,}")
d["pct_label"] = d["pct"].map(
    lambda v: "not reported" if pd.isna(v) else f"{v:.0f}%")

cols = ["company", "country", "industry", "industry_grp", "stage", "stage_grp",
        "date", "qstart", "qend", "quarter", "total_laid_off", "pct",
        "missing_n", "laid_off_label", "pct_label", "funds_raised"]
data = d[cols].copy()
data["date"] = data["date"].dt.strftime("%Y-%m-%d")
data["qstart"] = data["qstart"].dt.strftime("%Y-%m-%d")
data["qend"] = data["qend"].dt.strftime("%Y-%m-%d")

order = (d.groupby("industry_grp")["total_laid_off"].sum()
           .sort_values(ascending=False).index.tolist())
order = [i for i in order if i != "Other"] + ["Other"]
n_events, n_missing = len(d), int(d["missing_n"].sum())

# ---------- 2. Shared selections ----------
brush = alt.selection_interval(encodings=["x"], name="period",
                               mark=alt.BrushConfig(fill="#38bdf8", fillOpacity=0.15, stroke="#38bdf8"))
pick = alt.selection_point(fields=["industry_grp"], name="industry",
                           on="click", clear="dblclick")

base = alt.Chart(data)
W_LEFT, W_RIGHT = 640, 360
INK, MUTED, PANEL = "#e5e7eb", "#94a3b8", "#1e293b"
qx = alt.X("qstart:T", title=None, axis=alt.Axis(format="%Y", tickCount="year"))

# ---------- 3. Views ----------
# (A) Context strip: quarterly totals, drag to choose a period
strip = base.mark_bar(color="#38bdf8", opacity=0.85).encode(
    x=qx, x2="qend:T",
    y=alt.Y("sum(total_laid_off):Q", title="Laid off", axis=alt.Axis(format="~s", tickCount=3)),
    tooltip=[alt.Tooltip("quarter:N", title="Quarter"),
             alt.Tooltip("sum(total_laid_off):Q", title="Reported laid off", format=","),
             alt.Tooltip("count():Q", title="Events")],
).add_params(brush).properties(width=W_LEFT, height=58,
    title=alt.Title("A · Layoffs per quarter", subtitle="Drag to select a period · click outside to reset",
                    anchor="start"))

# (B) Heatmap: quarter × industry, brightness = total laid off (log-spaced bins)
heat_bg = base.mark_rect(color="#334155", stroke="#0b1220", strokeWidth=1).encode(
    x=qx, x2="qend:T", y=alt.Y("industry_grp:N", sort=order, title=None))
BANDS = ["< 250", "250–1k", "1k–2.5k", "2.5k–5k", "5k–10k", "10k +"]
heat = base.transform_filter("datum.total_laid_off > 0").transform_aggregate(
    total="sum(total_laid_off)", events="count()",
    groupby=["industry_grp", "qstart", "qend", "quarter"]
).transform_calculate(
    band="datum.total < 250 ? '< 250' : datum.total < 1000 ? '250–1k' : datum.total < 2500 ? '1k–2.5k'"
         " : datum.total < 5000 ? '2.5k–5k' : datum.total < 10000 ? '5k–10k' : '10k +'"
).mark_rect(stroke="#0b1220", strokeWidth=1).encode(
    x=qx, x2="qend:T",
    y=alt.Y("industry_grp:N", sort=order, title=None),
    color=alt.Color("band:O", title="Laid off (quarter)",
                    scale=alt.Scale(domain=BANDS, range=["#fde68a", "#fdba74", "#fb923c", "#f97316", "#ea580c", "#dc2626"]),
                    legend=alt.Legend(orient="right", symbolType="square")),
    opacity=alt.condition(pick, alt.value(1), alt.value(0.18)),
    tooltip=[alt.Tooltip("industry_grp:N", title="Industry"),
             alt.Tooltip("quarter:N", title="Quarter"),
             alt.Tooltip("total:Q", title="Reported laid off", format=","),
             alt.Tooltip("events:Q", title="Events with a number")],
)
heatmap = (heat_bg + heat).add_params(pick).properties(
    width=W_LEFT, height=250,
    title=alt.Title("B · When each industry was hit",
                    subtitle="Click a row to select an industry · double-click to clear · grey = events but no number reported",
                    anchor="start"))

# Filters shared by the detail views
detail = base.transform_filter(brush).transform_filter(pick)

# (C) Scatterplot: size of cut vs share of company
scatter = detail.transform_filter(
    "isValid(datum.total_laid_off) && isValid(datum.pct)"
).mark_circle(size=34, opacity=0.75, stroke="#0b1220", strokeWidth=0.5).encode(
    x=alt.X("total_laid_off:Q", title="Number laid off (log scale)",
            scale=alt.Scale(type="log"), axis=alt.Axis(format="~s")),
    y=alt.Y("pct:Q", title="% of company laid off", scale=alt.Scale(domain=[0, 100])),
    color=alt.Color("stage_grp:N", title="Funding stage",
                    scale=alt.Scale(domain=["1 Early (Seed–B)", "2 Late (C+)", "3 Public (Post-IPO)", "4 Other / Unknown"],
                                    range=["#2dd4bf", "#a78bfa", "#fb923c", "#64748b"]),
                    legend=alt.Legend(orient="bottom", columns=2, labelExpr="slice(datum.label, 2)")),
    tooltip=["company:N", "country:N", "industry:N", "stage:N",
             alt.Tooltip("date:T", format="%d %b %Y"),
             alt.Tooltip("total_laid_off:Q", title="Laid off", format=","),
             alt.Tooltip("pct:Q", title="% of company", format=".0f")],
).properties(width=W_RIGHT, height=282,
    title=alt.Title("C · Big cuts vs. near-closures",
                    subtitle="Only events reporting both values", anchor="start"))

# (D) Event timeline: one circle per layoff event
tl_y = alt.Y("industry_grp:N", sort=order, title=None)
tl_x = alt.X("date:T", title=None, axis=alt.Axis(format="%b %Y", tickCount=8, labelOverlap=True))
tl_tip = ["company:N", "country:N", "industry:N", "stage:N",
          alt.Tooltip("date:T", format="%d %b %Y"),
          alt.Tooltip("laid_off_label:N", title="Laid off"),
          alt.Tooltip("pct_label:N", title="% of company")]
jitter = alt.YOffset("jit:Q", scale=alt.Scale(domain=[-1, 1]))
known = detail.transform_filter("isValid(datum.total_laid_off)").transform_calculate(
    jit="sqrt(-2*log(random()))*cos(2*PI*random())/3"
).mark_circle(opacity=0.6, color="#fb923c", stroke="#fed7aa", strokeWidth=0.4).encode(
    x=tl_x, y=tl_y, yOffset=jitter,
    size=alt.Size("total_laid_off:Q", title="Laid off (event)",
                  scale=alt.Scale(type="sqrt", range=[8, 900]),
                  legend=alt.Legend(values=[100, 1000, 5000, 20000], labelExpr="format(datum.value, ',')", orient="right")),
    tooltip=tl_tip)
unknown = detail.transform_filter("!isValid(datum.total_laid_off)").transform_calculate(
    jit="sqrt(-2*log(random()))*cos(2*PI*random())/3"
).mark_point(size=14, filled=False, color="#94a3b8", opacity=0.7, strokeWidth=0.8).encode(
    x=tl_x, y=tl_y, yOffset=jitter, tooltip=tl_tip)
timeline = (unknown + known).properties(
    width=W_LEFT + W_RIGHT + 120, height=200,
    title=alt.Title("D · Individual layoff events",
                    subtitle="Circle area = people laid off · small hollow circles = number not reported",
                    anchor="start"))

# ---------- 4. Layout: one screen, dark dashboard theme ----------
dash = alt.vconcat(
    alt.hconcat(alt.vconcat(strip, heatmap, spacing=6).resolve_scale(color="independent"),
                scatter, spacing=48).resolve_scale(color="independent"),
    timeline, spacing=16,
).resolve_scale(color="independent", size="independent").properties(
    background="transparent", padding={"left": 4, "right": 4, "top": 4, "bottom": 4}
).configure(font="Inter, system-ui, -apple-system, Segoe UI, sans-serif").configure_view(
    stroke=None
).configure_axis(
    labelFontSize=11, titleFontSize=11, grid=False, labelColor=MUTED, titleColor=MUTED,
    domainColor="#334155", tickColor="#334155", titleFontWeight=500
).configure_axisY(grid=False).configure_legend(
    labelColor=INK, titleColor=MUTED, labelFontSize=11, titleFontSize=11, titleFontWeight=500
).configure_title(color=INK, fontSize=14, fontWeight=600, subtitleColor=MUTED,
                  subtitleFontSize=11, anchor="start", offset=6)

# Key figures for the header (derived from the data)
q_tot = d.groupby("quarter")["total_laid_off"].sum()
kpis = [
    (f"{n_events:,}", "layoff events"),
    (f"{int(d['total_laid_off'].sum()/1000):,}k", "people laid off (reported)"),
    (f"{q_tot.idxmax()}", f"peak quarter · {int(q_tot.max()/1000)}k"),
    (f"{n_missing/n_events:.0%}", "events with no number"),
]
kpi_html = "".join(f'<div class="kpi"><b>{v}</b><span>{t}</span></div>' for v, t in kpis)

import io
buf = io.StringIO()
dash.save(buf, format="html", inline=True)
page = buf.getvalue()

STYLE = """
<style>
  :root { color-scheme: dark; }
  html, body { margin: 0; background: #0b1220; color: #e5e7eb;
    font-family: Inter, system-ui, -apple-system, 'Segoe UI', sans-serif; }
  .wrap { max-width: 1400px; margin: 0 auto; padding: 14px 20px 10px; }
  header { display: flex; align-items: flex-end; justify-content: space-between; gap: 24px;
    border-bottom: 1px solid #1e293b; padding-bottom: 10px; margin-bottom: 10px; }
  h1 { margin: 0; font-size: 22px; font-weight: 700; letter-spacing: -0.01em; }
  h1 em { font-style: normal; color: #fb923c; }
  .sub { margin: 3px 0 0; color: #94a3b8; font-size: 12.5px; }
  .kpis { display: flex; gap: 10px; }
  .kpi { background: #111a2e; border: 1px solid #1e293b; border-radius: 10px;
    padding: 7px 14px; min-width: 112px; }
  .kpi b { display: block; font-size: 18px; color: #f8fafc; }
  .kpi span { font-size: 11px; color: #94a3b8; }
  .vega-visualization { background: #0f172a; border: 1px solid #1e293b; border-radius: 12px;
    padding: 10px 14px; }
  .vega-embed .vega-actions { display: none; }
  #vg-tooltip-element { background: #0f172a !important; color: #e5e7eb !important;
    border: 1px solid #334155 !important; border-radius: 8px; font-family: inherit; }
  #vg-tooltip-element td.key { color: #94a3b8 !important; }
  footer { color: #64748b; font-size: 11px; margin-top: 6px; }
</style>
"""
HEADER = f"""<div class="wrap"><header>
  <div><h1>Tech Layoffs Explorer <em>2020–2026</em></h1>
  <p class="sub">When did layoff waves hit each industry, and were they driven by a few huge cuts or many small companies shrinking?
  &nbsp;·&nbsp; Drag on <b>A</b> to pick a period · click a row in <b>B</b> to pick an industry · hover for details</p></div>
  <div class="kpis">{kpi_html}</div></header>"""
FOOTER = """<footer>Data: Kaggle, swaptr/layoffs-2022 (compiled from Layoffs.fyi). Totals are lower bounds: grey cells and hollow
circles mark events with no reported number. Built with Python, pandas and Altair/Vega-Lite.</footer></div>"""

anchor = page.index('<div class="vega-visualization" id="vis"></div>')
head_end = page.rfind("</head>", 0, anchor)  # the real </head>, not one inside the inlined JS
page = page[:head_end] + STYLE + page[head_end:]
page = page.replace('<div class="vega-visualization" id="vis"></div>',
                    HEADER + '<div class="vega-visualization" id="vis"></div>' + FOOTER, 1)
page = page.replace('const embedOpt = {"mode": "vega-lite"};',
                    'const embedOpt = {"mode": "vega-lite", "actions": false, "tooltip": {"theme": "dark"}};', 1)
page = page.replace("<title>", "<title>Tech Layoffs Explorer", 1) if "<title></title>" in page else page
open("docs/index.html", "w", encoding="utf-8").write(page)
print("wrote docs/index.html:", n_events, "events,", n_missing, "missing")
