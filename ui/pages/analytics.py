"""
ui/pages/analytics.py
Streamlit page: Application outcomes, score trends, and skill gap charts.
"""
import streamlit as st
import httpx
import plotly.graph_objects as go
import plotly.express as px
import pandas as pd

API_BASE = "http://localhost:8000"


def render():
    st.title("📈 Analytics Dashboard")

    user_id = st.text_input("Enter your User ID:", placeholder="e.g. a1b2c3d4-...")
    if not user_id:
        st.info("Enter your User ID to see your application analytics.")
        _show_placeholder()
        return

    try:
        resp = httpx.get(f"{API_BASE}/analytics/outcomes/{user_id}", timeout=15)
        resp.raise_for_status()
        data = resp.json()
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 404:
            st.error("User not found. Check your User ID.")
        else:
            st.error(f"API error: {exc}")
        return
    except Exception as exc:
        st.error(f"Could not fetch analytics: {exc}")
        return

    # ── Summary KPIs ──────────────────────────────────────────────────────────
    st.markdown("---")
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("📨 Total Applied",  data["total"])
    c2.metric("🎤 Interviews",     data["interviews"])
    c3.metric("🏆 Offers",         data["offers"])
    c4.metric("❌ Rejections",     data["rejections"])
    avg = data.get("avg_composite")
    c5.metric("📊 Avg Score", f"{avg*100:.1f}%" if avg else "—")

    # ── Outcomes Pie ──────────────────────────────────────────────────────────
    st.markdown("---")
    col1, col2 = st.columns(2)

    with col1:
        st.subheader("Application Outcomes")
        labels = ["Interviews", "Offers", "Rejections", "Pending"]
        values = [data["interviews"], data["offers"], data["rejections"], data["pending"]]
        if sum(values) > 0:
            fig_pie = go.Figure(go.Pie(
                labels=labels, values=values,
                hole=0.4,
                marker_colors=["#7c3aed", "#10b981", "#ef4444", "#94a3b8"],
            ))
            fig_pie.update_layout(
                margin=dict(t=0, b=0, l=0, r=0),
                legend=dict(orientation="h", yanchor="bottom", y=-0.2),
                paper_bgcolor="rgba(0,0,0,0)",
                font=dict(color="#e2e8f0"),
            )
            st.plotly_chart(fig_pie, use_container_width=True)
        else:
            st.info("No outcome data yet.")

    # ── Score History Line ─────────────────────────────────────────────────────
    with col2:
        st.subheader("Composite Score Over Time")
        history = data.get("score_history", [])
        scored = [h for h in history if h.get("composite_score") is not None]
        if scored:
            df = pd.DataFrame(scored)
            df["composite_score"] = df["composite_score"] * 100
            df["label"] = df.apply(
                lambda r: f"{r.get('company_name','?')} – {r.get('job_title','?')}", axis=1
            )
            fig_line = px.line(
                df, x="created_at", y="composite_score",
                hover_name="label",
                markers=True,
                labels={"composite_score": "Score (%)", "created_at": "Date"},
            )
            fig_line.update_layout(
                paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(0,0,0,0)",
                font=dict(color="#e2e8f0"),
                yaxis=dict(range=[0, 100], gridcolor="#334155"),
                xaxis=dict(gridcolor="#334155"),
            )
            fig_line.update_traces(line_color="#7c3aed", marker_color="#10b981")
            st.plotly_chart(fig_line, use_container_width=True)
        else:
            st.info("No scored applications yet.")

    # ── Applications Table ─────────────────────────────────────────────────────
    if history:
        st.markdown("---")
        st.subheader("📋 Application History")
        df_hist = pd.DataFrame(history)
        if "composite_score" in df_hist.columns:
            df_hist["composite_score"] = df_hist["composite_score"].apply(
                lambda x: f"{x*100:.1f}%" if x else "—"
            )
        display_cols = [c for c in ["company_name","job_title","status","composite_score","created_at"] if c in df_hist.columns]
        st.dataframe(df_hist[display_cols], use_container_width=True, hide_index=True)


def _show_placeholder():
    """Show placeholder charts when no user ID is entered."""
    st.markdown("---")
    st.markdown("#### 👆 Enter your User ID above to see your real analytics")
    col1, col2 = st.columns(2)
    with col1:
        st.subheader("Application Outcomes")
        fig = go.Figure(go.Pie(
            labels=["Interviews", "Offers", "Rejections", "Pending"],
            values=[3, 1, 5, 8],
            hole=0.4,
            marker_colors=["#7c3aed","#10b981","#ef4444","#94a3b8"],
        ))
        fig.update_layout(paper_bgcolor="rgba(0,0,0,0)", font_color="#94a3b8")
        st.plotly_chart(fig, use_container_width=True)
    with col2:
        st.subheader("Score Trend (Sample)")
        fig2 = px.line(
            x=["Jan","Feb","Mar","Apr","May"],
            y=[48, 55, 62, 70, 75],
            markers=True, labels={"x":"Month","y":"Score (%)"},
        )
        fig2.update_layout(paper_bgcolor="rgba(0,0,0,0)", font_color="#94a3b8",
                           plot_bgcolor="rgba(0,0,0,0)")
        fig2.update_traces(line_color="#7c3aed")
        st.plotly_chart(fig2, use_container_width=True)
