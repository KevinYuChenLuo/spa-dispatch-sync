import streamlit as st
from tinydb import TinyDB
import theme

st.set_page_config(
    page_title="Break Room Monitor", 
    layout="wide",
    initial_sidebar_state="collapsed"
)

theme.apply_theme(compact_top=True)

st.title("Current Room Assignments")

db = TinyDB('spa_data.json')
assignments_table = db.table('assignments')
history_table = db.table('history')

# Initialize seen cards on first page load so it doesn't chime immediately on refresh
if "seen_card_ids" not in st.session_state:
    st.session_state.seen_card_ids = {a.doc_id for a in assignments_table.all()}

@st.fragment(run_every=2)
def live_staff_monitor():
    theme.cleanup_expired_assignments(assignments_table, history_table, timeout_minutes=theme.AUTO_CLEAR_MINUTES)
    
    active_assignments = assignments_table.all()
    current_ids = {a.doc_id for a in active_assignments}
    
    # Detect if any brand-new room card was added since the last 2-second check
    new_cards = current_ids - st.session_state.seen_card_ids
    st.session_state.seen_card_ids = current_ids

    if new_cards:
        chime_path = theme.resolve_asset_path("chime.mp3")
        if chime_path:
            st.audio(chime_path, format="audio/mp3", autoplay=True)

    if not active_assignments:
        st.info("No active room assignments. Standby.")
        return

    theme.render_breakroom_grid(active_assignments)

live_staff_monitor()