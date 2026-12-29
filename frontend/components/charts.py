import plotly.graph_objects as go
import streamlit as st

from frontend.utils.formatters import feature, number

BLUE, TEAL, PURPLE = "#2262E7", "#0B9FA3", "#7956D9"


def show(fig, height=280):
    fig.update_layout(
        template="plotly_white",
        height=height,
        margin={"l": 8, "r": 16, "t": 12, "b": 8},
        font={"family": "Arial, sans-serif", "color": "#435d7d", "size": 12},
        separators=", ",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        dragmode=False,
    )
    st.plotly_chart(
        fig,
        theme=None,
        width="stretch",
        config={"displayModeBar": False, "scrollZoom": False},
    )


def activity(days):
    dates = [d["jour"] for d in days]
    counts = [d["alertes"] for d in days]
    if len(days) <= 10:
        trace = go.Bar(
            x=["/".join(day.split("-")[::-1]) for day in dates],
            y=counts,
            text=counts,
            textposition="outside",
            marker_color=BLUE,
            marker_cornerradius=6,
            width=0.28 if len(days) == 1 else 0.65,
            hovertemplate="%{x} · %{y} alerte(s)<extra></extra>",
        )
    else:
        trace = go.Scatter(
            x=dates,
            y=counts,
            mode="lines+markers",
            line={"width": 3, "color": BLUE},
            marker={"size": 6},
            fill="tozeroy",
            fillcolor="rgba(34,98,231,.10)",
            hovertemplate="%{x|%d/%m/%Y}<br>%{y} alerte(s)<extra></extra>",
        )
    fig = go.Figure(trace)
    fig.update_yaxes(
        range=[0, max(1, max(counts) * 1.2)],
        gridcolor="#e9eff8",
        dtick=1 if max(counts) < 5 else None,
        tickformat="d",
        nticks=6,
    )
    if len(days) <= 10:
        fig.update_xaxes(type="category", showgrid=False)
    else:
        fig.update_xaxes(showgrid=False, tickformat="%d/%m/%y", nticks=6)
    show(fig)


def distribution(data):
    fig = go.Figure(
        go.Pie(
            labels=[
                f"LSTM seul · {data['lstm_seul']}",
                f"Autoencodeur seul · {data['ae_seul']}",
                f"Les deux · {data['duo']}",
            ],
            values=[data["lstm_seul"], data["ae_seul"], data["duo"]],
            sort=False,
            hole=0.72,
            marker={"colors": [BLUE, TEAL, PURPLE]},
            textinfo="none",
            hovertemplate="%{label}<extra></extra>",
        )
    )
    fig.update_layout(
        legend={"orientation": "h", "xanchor": "center", "x": 0.5, "y": -0.03},
        annotations=[
            {
                "x": 0.5,
                "y": 0.50,
                "text": f"<b>{number(data['alertes'])}</b><br>Alertes",
                "showarrow": False,
                "font_size": 17,
            }
        ],
    )
    show(fig)


def attributions(rows, sequence=False):
    values, labels = [], []
    for row in reversed(rows):
        label = feature(row["variable"])
        if sequence:
            pos = row["position_relative"]
            label += " · cible" if pos == 0 else f" · {pos}"
        labels.append(label)
        values.append(row["contribution"])
    fig = go.Figure(
        go.Bar(
            y=labels,
            x=values,
            orientation="h",
            marker_color=[BLUE if v >= 0 else "#C14A40" for v in values],
            hovertemplate="%{y}<br>Contribution %{x:.6g}<extra></extra>",
        )
    )
    fig.update_yaxes(automargin=True)
    fig.update_xaxes(
        zerolinecolor="#8b9eb9",
        gridcolor="#eff3f9",
        title="Contribution au logit"
        if sequence
        else "Contribution à l’erreur moyenne",
    )
    show(fig, max(245, 35 * len(labels) + 62))
