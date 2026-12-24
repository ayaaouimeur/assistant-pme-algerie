"""Point d'entrée de l'application : streamlit run streamlit_app.py"""
import streamlit as st
from dotenv import load_dotenv

from vues.commun import footer, style

load_dotenv()
st.set_page_config(page_title="Assistant PME Algérie", page_icon=":material/storefront:", layout="centered")
chat = st.Page("vues/assistant.py", title="Assistant", icon=":material/forum:", default=True)
page = st.navigation(
    {
        "Assistant PME Algérie": [
            chat,
            st.Page("vues/simulateurs.py", title="Simulateurs", icon=":material/calculate:"),
            st.Page("vues/sources.py", title="Sources et limites", icon=":material/fact_check:"),
        ]
    }
)
style()
page.run()
if page != chat:
    footer()
