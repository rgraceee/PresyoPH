"""Shared front-end helpers for PresyoPH: one place for all UI markup and the Plotly theme."""

from contextlib import contextmanager

import plotly.graph_objects as go
import streamlit as st

from app import theme
from app.ui import design

# ── SVG stroke icons (1.8px stroke, no emoji) ──────────────────────────────
_SVG = ('<svg class="pp-ico" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{}</svg>')

ICONS = {
    "chart": _SVG.format('<path d="M3 3v18h18"/><path d="M8 17v-5"/><path d="M13 17V7"/><path d="M18 17v-8"/>'),
    "trend": _SVG.format('<polyline points="22 7 13.5 15.5 8.5 10.5 2 17"/><polyline points="16 7 22 7 22 13"/>'),
    "pin": _SVG.format('<path d="M20 10c0 6-8 12-8 12s-8-6-8-12a8 8 0 0 1 16 0Z"/><circle cx="12" cy="10" r="3"/>'),
    "wallet": _SVG.format('<path d="M21 12V7H5a2 2 0 0 1 0-4h14v4"/><path d="M3 5v14a2 2 0 0 0 2 2h16v-5"/>'
                          '<path d="M18 12a2 2 0 0 0 0 4h4v-4Z"/>'),
    "house": _SVG.format('<path d="M15 21v-8a1 1 0 0 0-1-1h-4a1 1 0 0 0-1 1v8"/>'
                         '<path d="M3 10a2 2 0 0 1 .709-1.528l7-5.999a2 2 0 0 1 2.582 0l7 5.999A2 2 0 0 1 21 10v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>'),
    "bulb": _SVG.format('<path d="M15 14c.2-1 .7-1.7 1.5-2.5 1-.9 1.5-2.2 1.5-3.5A6 6 0 0 0 6 8c0 1 .2 2.2 1.5 3.5.7.7 1.3 1.5 1.5 2.5"/>'
                        '<path d="M9 18h6"/><path d="M10 22h4"/>'),
    "file": _SVG.format('<path d="M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7Z"/><path d="M14 2v4a2 2 0 0 0 2 2h4"/>'
                        '<path d="M10 9H8"/><path d="M16 13H8"/><path d="M16 17H8"/>'),
    "calendar": _SVG.format('<rect x="3" y="4" width="18" height="18" rx="2"/><path d="M16 2v4"/><path d="M8 2v4"/><path d="M3 10h18"/>'),
    "users": _SVG.format('<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/>'),
    "info": _SVG.format('<circle cx="12" cy="12" r="10"/><path d="M12 16v-4"/><path d="M12 8h.01"/>'),
    "edit": _SVG.format('<path d="M3 17.29V21h3.71L17.8 5.99A8.53 8.53 0 0 1 19 4c0-2.61-3.1-4.96-6.39-5.48l-1.66-.15A7.3 7.3 0 0 0 11 1c-3.11 0-5.83 2.04-6.83 5l-1.16 2.86a8.53 8.53 0 0 1 2.12 6.11L4 17.29Z"/><path d="M13 2L15 4l3 3-2 2-1.5-1.5L13 5.5l-1.5 1.5L11 8l2 2Z"/>'),
}


def md(markup):
    st.markdown(markup, unsafe_allow_html=True)


def inject_css():
    st.markdown(f"<style>{design.CSS}</style>", unsafe_allow_html=True)


def esc(text):
    import html
    return html.escape(str(text), quote=True)


def page_header(title, subtitle, right_html=""):
    md(f'<div class="pp-hero">'
       f'<div style="display:flex;justify-content:space-between;align-items:flex-start;gap:1rem;flex-wrap:wrap">'
       f'<div><div class="pp-h1">{esc(title)}</div><div class="pp-sub">{esc(subtitle)}</div></div>'
       f'<div style="padding-top:0.5rem">{right_html}</div></div>'
       f'</div>')


def section_head(title, subtitle=None, icon="chart", right_html=""):
    """Card heading: icon and title on one row, subtitle below."""
    sub_html = f'<p>{esc(subtitle)}</p>' if subtitle else ""
    # Icon and title sit on one baseline-aligned row (pp-head-row).
    # The subtitle stays below, left-aligned with the title text.
    md(f'<div class="pp-section-head">'
       f'<div class="pp-head-row">{ICONS.get(icon, icon)}<h3>{esc(title)}</h3>{right_html}</div>'
       f'{sub_html}'
       f'</div>')


@contextmanager
def section_card(title=None, subtitle=None, icon="chart", key=None, right=None, right_html=None):
    container = st.container(key=key or f"section_{title or 'card'}")
    with container:
        if title:
            if right_html is not None:
                right_html = f'<div class="pp-right">{right_html}</div>'
            elif right is not None:
                right_html = f'<div class="pp-right">{esc(right)}</div>'
            else:
                right_html = ""
            section_head(title, subtitle, icon, right_html)
        yield


def kpi_card(label, value, badge, delta=None, bad=None, tone="green", foot="vs. last month", help=None, flat=False, spark=None):
    cls = {True: "bad", False: "good", None: "flat"}[bad]
    delta_html = f'<span class="pp-d {cls}">{esc(delta)}</span>' if delta else ""
    info = f'<span class="pp-info" title="{esc(help)}">i</span>' if help else ""
    border = "none" if flat else "1px solid var(--card-border)"
    bg = "var(--bg-soft)" if flat else "#fff"
    spark_html = f'<div style="margin-top:2px">{spark}</div>' if spark else ""
    badge_html = f'<div class="pp-badge">{esc(badge)}</div>' if not flat else ""
    md(f'<div class="pp-kpi {tone}" style="border:{border};background:{bg}">'
       f'{badge_html}'
       f'<div class="pp-lab">{esc(label)}{info}</div>'
       f'<div class="pp-val">{esc(value)}{delta_html}</div>{spark_html}'
       f'<div class="pp-foot">{esc(foot)}</div></div>')


def stat_card(label, value, sub, mark, tone="green"):
    dot_color = {"green": "#1F6B4A", "red": "#E4572E", "amber": "#F0A92E"}.get(tone, "#1F6B4A")
    md(f'<div class="pp-stat">'
       f'<div class="pp-stat-head"><span class="pp-stat-dot" style="background:{dot_color}"></span>'
       f'<span class="pp-stat-label">{esc(label)}</span></div>'
       f'<div class="pp-stat-value">{esc(value)}</div>'
       f'<div class="pp-stat-sub">{esc(sub)}</div></div>')


def chip(text, icon=None, boxed=False, sub=None):
    glyph = ICONS[icon] if icon else '<i class="pp-dot"></i>'
    body = f'<span>{esc(text)}</span>' if not sub else f'<span><b>{esc(text)}</b><br>{esc(sub)}</span>'
    return f'<span class="pp-chip{" pp-chip-box" if boxed else ""}">{glyph}{body}</span>'


def pill(text, tone="", dot=False):
    return f'<span class="pp-pill {tone}">{"<i class=pp-dot></i>" if dot else ""}{esc(text)}</span>'


def panel_header(title, subtitle=None, right=None, icon="chart"):
    icon_html = ICONS.get(icon, icon)
    right_html = f'<div class="pp-right">{esc(right)}</div>' if right else ""
    sub_html = f'<p>{esc(subtitle)}</p>' if subtitle else ""
    md(f'<div class="pp-section-head">{icon_html}<div><h3>{esc(title)}</h3>{sub_html}</div>{right_html}</div>')


def mini_card(label, value, top_right="", bottom_right="", tone="green"):
    md(f'<div class="pp-kpi {tone}"><div class="pp-lab">{esc(label)}</div>'
       f'<div style="display:flex;justify-content:space-between;align-items:flex-end">'
       f'<div class="pp-val">{esc(value)}</div>'
       f'<div style="text-align:right"><div class="pp-foot" style="font-weight:700">{esc(top_right)}</div>'
       f'<div class="pp-foot">{esc(bottom_right)}</div></div>'
       f'</div></div>')


def insight_card(title, items, icon="bulb"):
    icon_html = ICONS.get(icon, esc(icon))
    rows = "".join(f"<li>{f'<b>{esc(h)}</b>' if h else ''}{esc(b)}</li>" for h, b in items)
    md(f'<div class="pp-insight"><h4><span class="pp-ih">{icon_html}</span>{esc(title)}</h4><ul>{rows}</ul></div>')


def ranked_list(rows):
    items = []
    for r in rows:
        neg = " neg" if r["change"] < 0 else ""
        items.append(f'<div class="pp-li"><span class="pp-rk">{r["rank"]}</span>'
                     f'<span class="pp-circ">{esc(r["name"][:1])}</span>'
                     f'<span class="pp-nm">{esc(r["name"])}<small>{esc(r.get("sub", ""))}</small></span>'
                     f'<span class="pp-ch{neg}">{r["change"]:+.1f}%</span></div>')
    md(f'<div class="pp-list">{"".join(items)}</div>')


def rank_color(i, n, higher_is_better):
    from app.ui import tokens as _tokens
    palette = _tokens.RANK_COLORS if higher_is_better else _tokens.RANK_COLORS[::-1]
    return palette[min(len(palette) - 1, int(i * len(palette) / max(n, 1)))]


def rank_legend(higher_is_better=True):
    from app.ui import tokens as _tokens
    top, mid, low = (_tokens.RANK_COLORS[0], _tokens.RANK_COLORS[2], _tokens.RANK_COLORS[4])
    if not higher_is_better:
        top, low = low, top
    names = ("Higher value", "Mid-range", "Lower value")
    md('<div class="pp-legend">' + "".join(f'<span><i style="background:{c}"></i>{n}</span>'
                                          for c, n in zip((top, mid, low), names)) + '</div>')


def quote_card(text="Informed households build a more resilient Philippine economy."):
    md(f'<div class="pp-quote">{esc(text)}<i></i></div>')


# ── Plotly theme ───────────────────────────────────────────────────────────
def themed_figure(fig, height=None):
    """Apply the PresyoPH Plotly theme to a figure. Keeps every trace/axis/tooltip."""
    fig.update_layout(
        template="plotly_white",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family=design.FONT, color=design.INK, size=12),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1, font=dict(size=11)),
        hovermode="x unified",
        margin=dict(l=10, r=10, t=40, b=10),
    )
    if height:
        fig.update_layout(height=height)
    fig.update_xaxes(showgrid=False, gridcolor="#eef4ef", zeroline=False, linecolor="#d9e2dc", tickfont=dict(size=11))
    fig.update_yaxes(showgrid=True, gridcolor="#eef4ef", zeroline=False, linecolor="#d9e2dc", tickfont=dict(size=11))
    return fig


# ── Data table (rounded container, sticky header feel) ─────────────────────
def data_table(df, height=None, key=None):
    st.dataframe(df, hide_index=True, height=height, use_container_width=True, key=key)


# ── Filter bar ─────────────────────────────────────────────────────────────
def filter_bar(title, subtitle, icon="trend"):
    md(f'<div class="pp-fhead"><span class="pp-fic">{ICONS[icon]}</span>'
       f'<div><b>{esc(title)}</b><span>{esc(subtitle)}</span></div></div>')


filter_title = filter_bar


def filter_stat(label, value, sub="", tone=""):
    md(
        f'<div class="pp-fstat">'
        f'<div class="pp-fl"><b>{esc(label)}</b><span class="pp-fsub">{esc(sub)}</span></div>'
        f'<div class="pp-fv {esc(tone)}">{esc(value)}</div>'
        f'</div>'
    )


def sparkline(values, color="#1F6B4A", height=14, width=56):
    """Tiny SVG sparkline for recent values. values: list of numbers."""
    vals = [float(v) for v in values if v is not None]
    if len(vals) < 2:
        return ""
    mn, mx = min(vals), max(vals)
    span = mx - mn if mx != mn else 1
    pts = []
    for i, v in enumerate(vals):
        x = (width - 4) * i / (len(vals) - 1) + 2
        y = height - 2 - (v - mn) / span * (height - 6)
        pts.append(f"{x:.1f},{y:.1f}")
    return (
        f'<svg width="{width}" height="{height}" style="display:block;margin-top:6px;" '
        f'fill="none" stroke="{color}" stroke-width="1.6" stroke-linecap="round">'
        f'<polyline points="{" ".join(pts)}" /></svg>'
    )


# ── Shared Period filter ────────────────────────────────────────────────────
PERIODS = {"3M": 3, "6M": 6, "12M": 12, "3Y": 36, "5Y": 60, "All": None}
PERIOD_LABELS = {
    "3M": "last 3 months",
    "6M": "last 6 months",
    "12M": "last 12 months",
    "3Y": "last 3 years",
    "5Y": "last 5 years",
    "All": "all available months",
}
PERIOD_DTICK = {
    "3M": "M1", "6M": "M1", "12M": "M1",
    "3Y": "M3", "5Y": "M3", "All": "M12",
}


def period_dropdown(key, options=None, default="12M", label_visibility="collapsed"):
    """Render a Period dropdown (Last 3 months ... All data); return the selected key.

    `options` can restrict the set (e.g. ["3Y", "5Y", "All"] for annual views).
    Initializes session state once before the widget is drawn.
    """
    opts = options or list(PERIODS)
    display = {p: f"{PERIOD_LABELS.get(p, p).title()}" for p in opts}
    if key not in st.session_state or st.session_state[key] not in PERIODS:
        st.session_state[key] = default if default in opts else opts[0]
    return st.selectbox("Period", opts,
                        format_func=lambda p: display[p],
                        index=opts.index(st.session_state[key]),
                        key=key, label_visibility=label_visibility)
