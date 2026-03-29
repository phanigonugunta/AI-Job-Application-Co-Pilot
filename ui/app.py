"""
ui/app.py
Main Streamlit application — multi-page dashboard with sidebar navigation.
"""
import streamlit as st

# ── Page config ───────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="AI Job Co-pilot",
    page_icon="🚀",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── Custom CSS ─────────────────────────────────────────────────────────────────
st.markdown("""
<style>
  @import url('https://fonts.googleapis.com/css2?family=Outfit:wght@300;400;500;600;700&display=swap');

  /* Global typography */
  html, body, [class*="css"] {
    font-family: 'Outfit', sans-serif !important;
  }

  /* Polished Metric cards */
  [data-testid="stMetric"] {
    border: 1px solid #334155;
    border-radius: 12px;
    padding: 16px;
    box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.1);
  }

  /* Buttons - Enhance the native button */
  .stButton > button {
    border-radius: 8px;
    font-weight: 500;
    transition: all 0.2s ease;
  }
  .stButton > button:hover {
    transform: translateY(-2px);
    box-shadow: 0 4px 12px rgba(99, 102, 241, 0.4);
  }

  /* Headings */
  h1 { 
    font-weight: 700; 
    letter-spacing: -0.5px;
  }
</style>
""", unsafe_allow_html=True)

# ── Sidebar navigation ─────────────────────────────────────────────────────────
with st.sidebar:
    st.image("https://via.placeholder.com/200x60/7c3aed/ffffff?text=Job+Co-pilot", width=200)
    st.markdown("### 🤖 AI Job Application Co-pilot")
    st.markdown("*Multi-agent orchestration for your dream job*")
    st.markdown("---")

    page = st.radio(
        "Navigate",
        ["🚀 Submit Application", "📊 Results & Review", "📈 Analytics"],
        label_visibility="collapsed",
    )

    st.markdown("---")
    st.markdown("**Agent Stack**")
    st.markdown("- 🔗 LangGraph orchestration")
    st.markdown("- 🤖 5 CrewAI specialists")
    st.markdown("- 🌐 Google A2A protocol")
    st.markdown("- 🧠 pgvector semantic search")
    st.markdown("---")
    st.caption("v1.0.0 · FastAPI + Streamlit")

# ── Route to pages ─────────────────────────────────────────────────────────────
if page == "🚀 Submit Application":
    from ui.pages.submit import render
    render()

elif page == "📊 Results & Review":
    from ui.pages.results import render
    render()

elif page == "📈 Analytics":
    from ui.pages.analytics import render
    render()
