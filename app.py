from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components

st.set_page_config(
    page_title="Nội khoa theo ca",
    page_icon="🩺",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# Ẩn thanh công cụ của Streamlit, cho app chiếm trọn màn hình
st.markdown(
    """
    <style>
      header[data-testid="stHeader"], footer, #MainMenu,
      [data-testid="stToolbar"], [data-testid="stDecoration"],
      [data-testid="stStatusWidget"] {display:none !important;}
      .block-container, [data-testid="stMainBlockContainer"] {
        padding:0 !important; max-width:100% !important;
      }
      html, body, [data-testid="stApp"], [data-testid="stAppViewContainer"],
      [data-testid="stMain"] {overflow:hidden !important;}
      [data-testid="stMain"], section.main {padding:0 !important;}
      [data-testid="stVerticalBlock"] {gap:0 !important;}
      [data-testid="stElementContainer"]:has(iframe), .element-container:has(iframe) {
        position:fixed !important; inset:0 !important; margin:0 !important; z-index:1;
      }
      iframe {display:block; border:0; width:100vw !important; height:100vh !important;}
    </style>
    """,
    unsafe_allow_html=True,
)


@st.cache_data
def load_html() -> str:
    return (Path(__file__).parent / "noikhoa.html").read_text(encoding="utf-8")


html = load_html()
if hasattr(st, "iframe"):
    st.iframe(html, height=900)
else:  # bản Streamlit cũ
    components.html(html, height=900, scrolling=True)
