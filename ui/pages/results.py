"""
ui/pages/results.py
Streamlit page: Score cards, HITL resume editor, interview questions,
cold email, and 30/60/90-day roadmap.
"""
import streamlit as st
import httpx

API_BASE = "http://localhost:8000"


def render():
    st.title("📊 Results & Review")

    app_id = st.session_state.get("app_id")
    if not app_id:
        app_id = st.text_input("Enter Application ID to look up results:")

    if not app_id:
        st.info("Submit an application first, or enter an Application ID above.")
        return

    # ── Fetch results ─────────────────────────────────────────────────────────
    try:
        resp = httpx.get(f"{API_BASE}/applications/{app_id}/results", timeout=15)
        resp.raise_for_status()
        data = resp.json()
    except Exception as exc:
        st.error(f"Could not fetch results: {exc}")
        return

    status = data.get("status", "")
    scoring = data.get("scoring")

    # ── Status banner ─────────────────────────────────────────────────────────
    status_colors = {
        "complete": "🟢", "awaiting_review": "🟡",
        "analyzing": "🔵", "submitted": "🔵",
        "interview": "🟣", "offer": "🏆", "rejected": "🔴",
    }
    st.markdown(f"**Status:** {status_colors.get(status, '⚪')} `{status.upper()}`")

    # ── Score cards ───────────────────────────────────────────────────────────
    if scoring:
        st.markdown("---")
        st.subheader("🎯 Match Scores")
        c1, c2, c3, c4, c5 = st.columns(5)
        composite = scoring["composite_score"]
        color = "🟢" if composite >= 0.7 else ("🟡" if composite >= 0.5 else "🔴")

        c1.metric("🔗 Match",      f"{scoring['match_score']*100:.1f}%",     "40% weight")
        c2.metric("✍️ Quality",    f"{scoring['quality_score']*100:.1f}%",   "25% weight")
        c3.metric("🎓 Readiness",  f"{scoring['readiness_score']*100:.1f}%", "20% weight")
        c4.metric("💪 Strength",   f"{scoring['strength_score']*100:.1f}%",  "15% weight")
        c5.metric(f"{color} Composite", f"{composite*100:.1f}%", "Overall fit")

    # ── Gap Report ────────────────────────────────────────────────────────────
    gap = data.get("gap_report")
    if gap:
        st.markdown("---")
        st.subheader("🧩 Skill Gap Analysis")
        missing = gap.get("missing_skills", [])
        present = gap.get("present_skills", [])
        cov     = gap.get("coverage_pct", 0)

        col1, col2 = st.columns(2)
        with col1:
            st.markdown(f"**✅ Present Skills** ({len(present)} found)")
            for s in present[:10]:
                st.success(f"✓ {s.get('skill', s) if isinstance(s, dict) else s}")
        with col2:
            st.markdown(f"**❌ Missing Skills** ({len(missing)} gaps)")
            for s in missing[:10]:
                skill = s.get("skill", s) if isinstance(s, dict) else s
                imp   = s.get("importance", "") if isinstance(s, dict) else ""
                badge = "🔴" if imp == "high" else ("🟡" if imp == "medium" else "⚪")
                st.error(f"{badge} {skill}")

        st.progress(min(int(cov), 100), text=f"Coverage: {cov:.1f}%")

    # ── HITL: Resume Editor & Approval ────────────────────────────────────────
    draft = data.get("draft_tailored_resume") or data.get("tailored_resume")
    if draft and status == "awaiting_review":
        st.markdown("---")
        st.subheader("✍️ Review & Approve Tailored Resume")
        st.info("🤖 The AI has tailored your resume. Review, edit if needed, then approve.")

        edited = st.text_area("Edit the tailored resume:", value=draft, height=500)
        col_approve, col_reject = st.columns(2)

        with col_approve:
            if st.button("✅ Approve & Continue", use_container_width=True):
                _approve(app_id, approved=True, edited=edited)

        with col_reject:
            if st.button("🔄 Re-tailor (not satisfied)", use_container_width=True):
                _approve(app_id, approved=False, edited=edited)

    elif data.get("tailored_resume"):
        st.markdown("---")
        st.subheader("📄 Approved Tailored Resume")
        st.text_area("", value=data["tailored_resume"], height=400, disabled=True)
        st.download_button("⬇️ Download Resume", data["tailored_resume"], "tailored_resume.txt")

    # ── Interview Questions ────────────────────────────────────────────────────
    questions = data.get("interview_questions") or []
    if questions:
        st.markdown("---")
        st.subheader("🎤 Interview Preparation")
        for q in questions:
            if not isinstance(q, dict):
                continue
            label = f"Q{q.get('id', '')} [{q.get('type','').upper()}] — {q.get('difficulty','').upper()}"
            with st.expander(label):
                st.markdown(f"**Question:** {q.get('question', '')}")
                st.markdown(f"**Why asked:** {q.get('why_asked', '')}")
                st.markdown(f"**Framework:** `{q.get('answer_framework', 'STAR')}`")
                st.info(f"💡 {q.get('sample_structure', '')}")

    # ── Cold Email ─────────────────────────────────────────────────────────────
    email = data.get("cold_email")
    if email:
        st.markdown("---")
        st.subheader("📧 Cold Email")
        st.text_area("", value=email, height=250, disabled=True)
        st.download_button("⬇️ Copy Email", email, "cold_email.txt")

    # ── Roadmap ────────────────────────────────────────────────────────────────
    roadmap = data.get("roadmap")
    if roadmap:
        st.markdown("---")
        st.subheader("🗺️ 30/60/90-Day Learning Roadmap")
        goal = roadmap.get("goal", "")
        if goal:
            st.info(f"🎯 **Goal:** {goal}")

        tabs = st.tabs(["📅 Day 1-30", "📅 Day 31-60", "📅 Day 61-90", "🏆 Success Metrics"])
        for tab, key, emoji in zip(tabs[:3], ["day_30","day_60","day_90"], ["🌱","🌿","🌳"]):
            with tab:
                for item in roadmap.get(key, []):
                    if isinstance(item, dict):
                        st.markdown(f"{emoji} **{item.get('action','')}**")
                        st.markdown(f"   - 📚 Resource: {item.get('resource','')}")
                        st.markdown(f"   - 🎯 Outcome: {item.get('outcome','')}")
                        st.markdown(f"   - ⏱️ Est. hours: {item.get('hours','')}")
                        st.divider()

        with tabs[3]:
            for metric in roadmap.get("success_metrics", []):
                st.markdown(f"✅ {metric}")

    # ── Outcome tracking ────────────────────────────────────────────────────────
    if status in ("complete", "approved"):
        st.markdown("---")
        st.subheader("📈 Record Outcome")
        outcome = st.selectbox("What happened?", ["", "interview", "offer", "rejected"])
        if outcome and st.button("Save Outcome"):
            try:
                httpx.patch(f"{API_BASE}/applications/{app_id}/outcome",
                            json={"status": outcome}, timeout=10)
                st.success(f"Outcome '{outcome}' saved! Skill weights updated.")
            except Exception as exc:
                st.error(str(exc))


def _approve(app_id: str, approved: bool, edited: str):
    try:
        resp = httpx.post(
            f"{API_BASE}/applications/{app_id}/approve",
            json={"approved": approved, "edited_resume": edited},
            timeout=15,
        )
        resp.raise_for_status()
        if approved:
            st.success("✅ Approved! Generating cold email & roadmap...")
        else:
            st.info("🔄 Re-tailoring resume... refresh in ~30 seconds.")
        st.rerun()
    except Exception as exc:
        st.error(f"Error: {exc}")
