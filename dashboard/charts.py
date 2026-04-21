"""
Dashboard Charts — Plotly visualizations for the Streamlit frontend.
All charts use a consistent dark/premium color palette.
"""

from typing import Any, Dict, List, Optional

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from utils.helpers import series_or_default

# ── Design Tokens ─────────────────────────────────────────────────────────────

PALETTE = {
    "bg": "#0F172A",
    "surface": "#1E293B",
    "border": "#334155",
    "text": "#F1F5F9",
    "text_muted": "#94A3B8",
    "critical": "#EF4444",
    "high": "#F97316",
    "medium": "#EAB308",
    "low": "#22C55E",
    "accent": "#6366F1",
    "blue": "#3B82F6",
}

RISK_COLOR_MAP = {
    "CRITICAL": PALETTE["critical"],
    "HIGH": PALETTE["high"],
    "MEDIUM": PALETTE["medium"],
    "LOW": PALETTE["low"],
}

PLOTLY_LAYOUT = dict(
    paper_bgcolor="rgba(0,0,0,0)",
    plot_bgcolor="rgba(0,0,0,0)",
    font=dict(family="Inter, sans-serif", color=PALETTE["text"]),
    margin=dict(l=20, r=20, t=40, b=20),
    legend=dict(
        bgcolor="rgba(30,41,59,0.8)",
        bordercolor=PALETTE["border"],
        borderwidth=1,
    ),
)


def _apply_layout(fig, title: str = "") -> go.Figure:
    """Apply consistent dark theme layout to any figure."""
    layout_update = {**PLOTLY_LAYOUT}
    if title:
        layout_update["title"] = dict(text=title, font=dict(size=14, color=PALETTE["text"]))
    fig.update_layout(**layout_update)
    fig.update_xaxes(
        showgrid=True,
        gridcolor=PALETTE["border"],
        zeroline=False,
        tickfont=dict(color=PALETTE["text_muted"]),
    )
    fig.update_yaxes(
        showgrid=True,
        gridcolor=PALETTE["border"],
        zeroline=False,
        tickfont=dict(color=PALETTE["text_muted"]),
    )
    return fig


# ── KPI Cards ─────────────────────────────────────────────────────────────────

def kpi_metrics(df: pd.DataFrame) -> Dict[str, Any]:
    """Compute all KPI values from the predictions DataFrame."""
    risk_col = "predicted_risk_level" if "predicted_risk_level" in df.columns else "risk_level"

    total = len(df)
    critical = int((df.get(risk_col, pd.Series(["LOW"] * total)) == "CRITICAL").sum())
    high = int((df.get(risk_col, pd.Series(["LOW"] * total)) == "HIGH").sum())
    overdue = int(df.get("overdue_service", pd.Series([0] * total)).sum())
    replace = int(df.get("replacement_recommended", pd.Series([False] * total)).sum())
    avg_health = float(df.get("health_score", pd.Series([50.0] * total)).mean())
    avg_risk = float(df.get("predicted_failure_risk", pd.Series([0.5] * total)).mean())
    warranty_active = int(df.get("warranty_active", pd.Series([0] * total)).sum())

    return {
        "total_assets": total,
        "critical_count": critical,
        "high_risk_count": high,
        "at_risk_count": critical + high,
        "overdue_services": overdue,
        "replacement_needed": replace,
        "avg_health_score": round(avg_health, 1),
        "avg_failure_risk": round(avg_risk * 100, 1),
        "warranty_active": warranty_active,
        "fleet_risk_pct": round((critical + high) / max(total, 1) * 100, 1),
    }


# ── Risk Distribution ─────────────────────────────────────────────────────────

def risk_donut_chart(df: pd.DataFrame) -> go.Figure:
    """Donut chart showing risk level distribution."""
    risk_col = "predicted_risk_level" if "predicted_risk_level" in df.columns else "risk_level"
    counts = series_or_default(df, risk_col, "LOW").value_counts().reset_index()
    counts.columns = ["risk_level", "count"]

    colors = [RISK_COLOR_MAP.get(r, "#94A3B8") for r in counts["risk_level"]]

    fig = go.Figure(go.Pie(
        labels=counts["risk_level"],
        values=counts["count"],
        hole=0.6,
        marker=dict(colors=colors, line=dict(color=PALETTE["surface"], width=2)),
        textinfo="label+percent",
        textfont=dict(size=12, color=PALETTE["text"]),
        hovertemplate="<b>%{label}</b><br>Assets: %{value}<br>Share: %{percent}<extra></extra>",
    ))

    fig.add_annotation(
        text=f"<b>{len(df)}</b><br>Assets",
        x=0.5, y=0.5,
        font=dict(size=14, color=PALETTE["text"]),
        showarrow=False,
    )

    return _apply_layout(fig, "Risk Distribution")


# ── Health Score Distribution ─────────────────────────────────────────────────

def health_histogram(df: pd.DataFrame) -> go.Figure:
    """Histogram of asset health scores."""
    health = df.get("health_score", pd.Series([50.0] * len(df))).dropna()

    fig = go.Figure(go.Histogram(
        x=health,
        nbinsx=20,
        marker=dict(
            color=health,
            colorscale=[[0, PALETTE["critical"]], [0.5, PALETTE["medium"]], [1, PALETTE["low"]]],
            line=dict(color=PALETTE["surface"], width=1),
        ),
        hovertemplate="Health: %{x:.0f}<br>Count: %{y}<extra></extra>",
    ))

    fig.add_vline(x=60, line_dash="dash", line_color=PALETTE["medium"],
                  annotation_text="Warning (60)", annotation_position="top right",
                  annotation_font_color=PALETTE["medium"])
    fig.add_vline(x=30, line_dash="dash", line_color=PALETTE["critical"],
                  annotation_text="Critical (30)", annotation_position="top right",
                  annotation_font_color=PALETTE["critical"])

    return _apply_layout(fig, "Fleet Health Score Distribution")


# ── Brand Comparison ──────────────────────────────────────────────────────────

def brand_comparison_chart(df: pd.DataFrame) -> go.Figure:
    """Grouped bar chart comparing brands by health score and failure risk."""
    if "brand" not in df.columns:
        return go.Figure()

    risk_series = series_or_default(df, "predicted_failure_risk" if "predicted_failure_risk" in df.columns else "risk_score_raw", 0.5)
    chart_df = df.copy()
    chart_df["_risk_value"] = risk_series
    chart_df["_health_score"] = series_or_default(df, "health_score", 50.0)

    brand_stats = chart_df.groupby("brand").agg(
        avg_health=("_health_score", "mean"),
        avg_risk=("_risk_value", "mean"),
        count=("brand", "size"),
    ).reset_index().sort_values("avg_health")

    brand_stats["avg_risk_pct"] = (brand_stats["avg_risk"] * 100).round(1)

    fig = make_subplots(specs=[[{"secondary_y": True}]])

    fig.add_trace(go.Bar(
        x=brand_stats["brand"],
        y=brand_stats["avg_health"],
        name="Avg Health Score",
        marker_color=PALETTE["blue"],
        opacity=0.85,
        hovertemplate="<b>%{x}</b><br>Avg Health: %{y:.1f}<extra></extra>",
    ), secondary_y=False)

    fig.add_trace(go.Scatter(
        x=brand_stats["brand"],
        y=brand_stats["avg_risk_pct"],
        name="Avg Failure Risk %",
        mode="lines+markers",
        line=dict(color=PALETTE["critical"], width=2),
        marker=dict(size=8),
        hovertemplate="<b>%{x}</b><br>Failure Risk: %{y:.1f}%<extra></extra>",
    ), secondary_y=True)

    fig.update_yaxes(title_text="Health Score", secondary_y=False, range=[0, 100])
    fig.update_yaxes(title_text="Failure Risk %", secondary_y=True, range=[0, 100])

    return _apply_layout(fig, "Brand Comparison: Health vs Failure Risk")


# ── Location Heat Map ─────────────────────────────────────────────────────────

def location_health_chart(df: pd.DataFrame) -> go.Figure:
    """Horizontal bar chart of average health score by location."""
    if "location" not in df.columns:
        return go.Figure()

    risk_series = series_or_default(df, "predicted_risk_level" if "predicted_risk_level" in df.columns else "risk_level", "LOW")
    chart_df = df.copy()
    chart_df["_risk_level"] = risk_series
    chart_df["_health_score"] = series_or_default(df, "health_score", 50.0)

    loc_stats = chart_df.groupby("location").agg(
        avg_health=("_health_score", "mean"),
        critical_count=("_risk_level", lambda x: (x == "CRITICAL").sum()),
        total=("location", "size"),
    ).reset_index().sort_values("avg_health")

    colors = [
        PALETTE["critical"] if h < 30 else PALETTE["medium"] if h < 60 else PALETTE["low"]
        for h in loc_stats["avg_health"]
    ]

    fig = go.Figure(go.Bar(
        x=loc_stats["avg_health"].round(1),
        y=loc_stats["location"],
        orientation="h",
        marker=dict(color=colors, line=dict(color=PALETTE["surface"], width=1)),
        text=loc_stats["avg_health"].round(1),
        textposition="outside",
        hovertemplate="<b>%{y}</b><br>Avg Health: %{x:.1f}<br>Critical: %{customdata}<extra></extra>",
        customdata=loc_stats["critical_count"],
    ))

    fig.add_vline(x=60, line_dash="dash", line_color=PALETTE["medium"])
    fig.add_vline(x=30, line_dash="dash", line_color=PALETTE["critical"])

    return _apply_layout(fig, "Location-wise Fleet Health")


# ── Service Overdue Trend ─────────────────────────────────────────────────────

def service_overdue_chart(df: pd.DataFrame) -> go.Figure:
    """Scatter: days since last service vs recommended interval, colored by risk."""
    if "days_since_last_service" not in df.columns:
        return go.Figure()

    risk_col = "predicted_risk_level" if "predicted_risk_level" in df.columns else "risk_level"

    plot_df = df[[
        c for c in ["asset_id", "asset_name", "brand", "category",
                     "days_since_last_service", "recommended_service_interval_days",
                     risk_col, "health_score"] if c in df.columns
    ]].copy().dropna(subset=["days_since_last_service"])

    if "recommended_service_interval_days" not in plot_df.columns:
        plot_df["recommended_service_interval_days"] = 180

    colors = [RISK_COLOR_MAP.get(r, "#94A3B8") for r in plot_df.get(risk_col, pd.Series(["LOW"] * len(plot_df)))]

    fig = go.Figure()

    # Overdue boundary line
    max_days = float(plot_df["days_since_last_service"].max())
    fig.add_shape(
        type="line",
        x0=0, y0=0, x1=max_days, y1=max_days,
        line=dict(color=PALETTE["critical"], dash="dash", width=1),
    )

    fig.add_trace(go.Scatter(
        x=plot_df["days_since_last_service"],
        y=plot_df.get("recommended_service_interval_days", pd.Series([180] * len(plot_df))),
        mode="markers",
        marker=dict(
            color=colors,
            size=8,
            line=dict(color=PALETTE["surface"], width=1),
        ),
        text=plot_df.get("asset_name", plot_df.get("asset_id", pd.Series([""] * len(plot_df)))),
        hovertemplate="<b>%{text}</b><br>Days since service: %{x}<br>Recommended interval: %{y}<extra></extra>",
    ))

    fig.update_xaxes(title_text="Days Since Last Service")
    fig.update_yaxes(title_text="Recommended Service Interval (days)")

    return _apply_layout(fig, "Service Interval Analysis (above diagonal = overdue)")


# ── Replacement Timeline ──────────────────────────────────────────────────────

def replacement_timeline_chart(df: pd.DataFrame) -> go.Figure:
    """Horizontal bar timeline of predicted remaining useful life."""
    if "predicted_rul_days" not in df.columns:
        return go.Figure()

    replace_df = df[series_or_default(df, "predicted_rul_days", 999) <= 730].copy()
    replace_df = replace_df.nsmallest(20, "predicted_rul_days")

    if replace_df.empty:
        fig = go.Figure()
        fig.add_annotation(text="No assets predicted for replacement within 2 years",
                           x=0.5, y=0.5, xref="paper", yref="paper",
                           font=dict(size=14, color=PALETTE["text_muted"]),
                           showarrow=False)
        return _apply_layout(fig, "Replacement Timeline")

    label_col = "asset_name" if "asset_name" in replace_df.columns else "asset_id"
    risk_col = "predicted_risk_level" if "predicted_risk_level" in replace_df.columns else "risk_level"

    colors = [RISK_COLOR_MAP.get(r, "#94A3B8") for r in replace_df.get(risk_col, pd.Series(["HIGH"] * len(replace_df)))]

    fig = go.Figure(go.Bar(
        x=replace_df["predicted_rul_days"],
        y=replace_df[label_col],
        orientation="h",
        marker=dict(color=colors),
        text=replace_df["predicted_rul_days"].astype(str) + " days",
        textposition="outside",
        hovertemplate="<b>%{y}</b><br>Estimated RUL: %{x} days<extra></extra>",
    ))

    fig.add_vline(x=90, line_dash="dash", line_color=PALETTE["critical"],
                  annotation_text="90 days", annotation_position="top right")
    fig.add_vline(x=365, line_dash="dash", line_color=PALETTE["medium"],
                  annotation_text="1 year", annotation_position="top right")

    return _apply_layout(fig, "Predicted Replacement Timeline (days remaining)")


# ── Category Risk Matrix ──────────────────────────────────────────────────────

def category_risk_matrix(df: pd.DataFrame) -> go.Figure:
    """Bubble chart: category by average age vs average health score."""
    if "category" not in df.columns:
        return go.Figure()

    risk_series = series_or_default(df, "predicted_failure_risk" if "predicted_failure_risk" in df.columns else "risk_score_raw", 0.5)
    chart_df = df.copy()
    chart_df["_risk_value"] = risk_series
    chart_df["_health_score"] = series_or_default(df, "health_score", 50.0)
    chart_df["_asset_age_years"] = series_or_default(df, "asset_age_years", 0.0)

    cat_stats = chart_df.groupby("category").agg(
        avg_health=("_health_score", "mean"),
        avg_age=("_asset_age_years", "mean"),
        count=("category", "size"),
        avg_risk=("_risk_value", "mean"),
    ).reset_index()

    colors = [
        PALETTE["critical"] if h < 30 else PALETTE["medium"] if h < 60 else PALETTE["low"]
        for h in cat_stats["avg_health"]
    ]

    fig = go.Figure(go.Scatter(
        x=cat_stats["avg_age"].round(1),
        y=cat_stats["avg_health"].round(1),
        mode="markers+text",
        text=cat_stats["category"],
        textposition="top center",
        marker=dict(
            size=cat_stats["count"] * 8 + 20,
            color=colors,
            opacity=0.75,
            line=dict(color=PALETTE["surface"], width=2),
        ),
        hovertemplate="<b>%{text}</b><br>Avg Age: %{x:.1f} yr<br>Avg Health: %{y:.1f}<br>Count: %{marker.size}<extra></extra>",
        customdata=cat_stats["count"],
    ))

    fig.add_hline(y=60, line_dash="dash", line_color=PALETTE["medium"])
    fig.add_hline(y=30, line_dash="dash", line_color=PALETTE["critical"])

    fig.update_xaxes(title_text="Average Asset Age (years)")
    fig.update_yaxes(title_text="Average Health Score", range=[0, 105])

    return _apply_layout(fig, "Category Risk Matrix (bubble size = count)")


# ── Feature Importance ────────────────────────────────────────────────────────

def feature_importance_chart(importance: Dict[str, float]) -> go.Figure:
    """Horizontal bar chart of XGBoost feature importances."""
    if not importance:
        return go.Figure()

    items = sorted(importance.items(), key=lambda x: x[1])
    features, scores = zip(*items)

    fig = go.Figure(go.Bar(
        x=list(scores),
        y=list(features),
        orientation="h",
        marker=dict(
            color=list(scores),
            colorscale=[[0, PALETTE["blue"]], [1, PALETTE["accent"]]],
            line=dict(color=PALETTE["surface"], width=1),
        ),
        hovertemplate="<b>%{y}</b><br>Importance: %{x:.4f}<extra></extra>",
    ))

    return _apply_layout(fig, "ML Model Feature Importance")
