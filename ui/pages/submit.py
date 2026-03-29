"""
ui/pages/submit.py
Streamlit page: Resume + JD upload and submission.
"""
import time
import streamlit as st
import httpx

API_BASE = "http://localhost:8000"


def render():
    st.title("🚀 Submit Application")
    st.markdown("Upload your resume and paste a job description to get your full AI co-pilot report.")

    with st.form("submit_form"):
        col1, col2 = st.columns(2)

        with col1:
            st.subheader("📄 Your Resume")
            resume_file = st.file_uploader("Upload PDF or TXT", type=["pdf", "txt"])
            resume_text_input = st.text_area(
                "Or paste resume text here",
                height=300,
                placeholder="Full resume text...",
            )

        with col2:
            st.subheader("📋 Job Description")
            jd_text = st.text_area(
                "Paste the full job description",
                height=300,
                placeholder="Copy & paste the complete JD...",
            )
            company_name = st.text_input("Company Name (optional)")
            job_title    = st.text_input("Job Title (optional)")

        submitted = st.form_submit_button("✨ Analyze My Application", use_container_width=True)

    if submitted:
        # ── Extract resume text ─────────────────────────────────────────
        resume_text = ""
        if resume_file is not None:
            if resume_file.type == "application/pdf":
                with st.spinner("Extracting text from PDF..."):
                    resume_text = _extract_pdf(resume_file.read())
            else:
                resume_text = resume_file.read().decode("utf-8", errors="ignore")
        elif resume_text_input.strip():
            resume_text = resume_text_input.strip()

        if not resume_text:
            st.error("⚠️ Please provide your resume (upload a file or paste text).")
            return
        if not jd_text.strip():
            st.error("⚠️ Please paste the job description.")
            return

        # ── Submit to API ───────────────────────────────────────────────
        with st.spinner("Submitting to the AI agents..."):
            try:
                resp = httpx.post(
                    f"{API_BASE}/applications/submit",
                    json={
                        "resume_text":  resume_text,
                        "jd_text":      jd_text.strip(),
                        "company_name": company_name,
                        "job_title":    job_title,
                    },
                    timeout=30,
                )
                resp.raise_for_status()
                data = resp.json()
            except Exception as exc:
                st.error(f"❌ Submission failed: {exc}")
                return

        app_id    = data["application_id"]
        thread_id = data["thread_id"]

        st.success(f"✅ Application submitted! ID: `{app_id}`")
        st.session_state["app_id"]    = app_id
        st.session_state["thread_id"] = thread_id

        # ── Poll status until awaiting_review ────────────────────────────
        progress_bar  = st.progress(0, text="Starting agents...")
        status_map = {
            "submitted":     (10,  "🔍 Ingesting resume..."),
            "analyzing":     (30,  "📊 Computing similarity scores..."),
            "gap_analyzed":  (55,  "🧩 Running parallel agents (Tailor + Interview Prep)..."),
            "awaiting_review": (85, "✋ Awaiting your review..."),
        }

        for attempt in range(60):          # poll up to 5 minutes
            time.sleep(5)
            try:
                status_resp = httpx.get(f"{API_BASE}/applications/{app_id}/status", timeout=10)
                status_data = status_resp.json()
                current_status = status_data.get("status", "submitted")
            except Exception:
                continue

            pct, label = status_map.get(current_status, (50, f"Processing: {current_status}..."))
            progress_bar.progress(pct, text=label)

            if current_status == "awaiting_review":
                progress_bar.progress(100, text="✅ Ready for your review!")
                st.info("👇 Navigate to **Review & Approve** to see your tailored resume.")
                break
            elif current_status == "complete":
                progress_bar.progress(100, text="🎉 Complete!")
                st.success("Your report is ready! Go to **Results**.")
                break
        else:
            st.warning("⏳ Still processing. Check the **Results** page in a few minutes.")


def _extract_pdf(file_bytes: bytes) -> str:
    """Extract text from PDF bytes via MCP server."""
    import base64
    try:
        resp = httpx.post(
            "http://localhost:8001/mcp/call",
            json={
                "jsonrpc": "2.0",
                "method":  "read_pdf",
                "params":  {"file_b64": base64.b64encode(file_bytes).decode()},
                "id":      1,
            },
            timeout=30,
        )
        return resp.json().get("result", {}).get("text", "")
    except Exception:
        # Fallback: try PyPDF2 directly in UI process
        import io, PyPDF2
        reader = PyPDF2.PdfReader(io.BytesIO(file_bytes))
        return "\n".join(p.extract_text() or "" for p in reader.pages)
