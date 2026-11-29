import html
import sys
import os
import base64
import streamlit as st
from datetime import datetime

AUTO_CLEAR_MINUTES = 30

@st.cache_data
def get_base64_media(file_path):
    """Finds the media file whether running via streamlit run or packaged PyInstaller."""
    if not os.path.exists(file_path) and hasattr(sys, "_MEIPASS"):
        file_path = os.path.join(sys._MEIPASS, file_path)
    if not os.path.exists(file_path):
        return None
    with open(file_path, "rb") as f:
        return base64.b64encode(f.read()).decode()

def resolve_asset_path(file_path):
    """Finds bundled assets whether running locally or via PyInstaller."""
    if not os.path.exists(file_path) and hasattr(sys, "_MEIPASS"):
        file_path = os.path.join(sys._MEIPASS, file_path)
    return file_path if os.path.exists(file_path) else None

def apply_background_and_wakelock(bg_file="background.jpg", enable_wakelock=False):
    """
    Sets a full-screen static image (.jpg/.png) or looping video (.mp4) background,
    and injects an on-screen 2x2 pixel moving canvas/video stream + CSS pixel shifter
    so the Smart TV never sleeps even when using a static .jpg background.
    """
    b64_data = get_base64_media(bg_file)
    
    if b64_data:
        ext = bg_file.split(".")[-1].lower()
        
        if ext == "mp4":
            st.markdown(f"""
                <style>
                    .stApp {{
                        background: transparent !important;
                    }}
                    #bg-video-wrap {{
                        position: fixed;
                        top: 0;
                        left: 0;
                        width: 100vw;
                        height: 100vh;
                        z-index: -1;
                        overflow: hidden;
                        pointer-events: none;
                    }}
                    #bg-video-wrap video {{
                        width: 100%;
                        height: 100%;
                        object-fit: cover;
                        filter: brightness(0.45);
                    }}
                </style>
                <div id="bg-video-wrap">
                    <video autoplay loop muted playsinline>
                        <source src="data:video/mp4;base64,{b64_data}" type="video/mp4">
                    </video>
                </div>
            """, unsafe_allow_html=True)
        else:
            mime = "image/png" if ext == "png" else "image/jpeg"
            st.markdown(f"""
                <style>
                    .stApp {{
                        background: linear-gradient(rgba(10, 14, 23, 0.55), rgba(10, 14, 23, 0.55)),
                                    url("data:{mime};base64,{b64_data}") !important;
                        background-size: cover !important;
                        background-position: center !important;
                        background-repeat: no-repeat !important;
                        background-attachment: fixed !important;
                    }}
                </style>
            """, unsafe_allow_html=True)

    # Frosted glass card styling + pure-CSS 2x2 moving pixel in the corner (zero JS needed)
    st.markdown("""
        <style>
            .spa-grid-card, .spa-card {
                background: rgba(15, 20, 30, 0.72) !important;
                backdrop-filter: blur(8px) !important;
                -webkit-backdrop-filter: blur(8px) !important;
            }
            @keyframes tvKeepAwakePixel {
                0%   { transform: translate(0px, 0px); background-color: rgba(255, 255, 255, 0.02); }
                50%  { transform: translate(2px, 2px); background-color: rgba(0, 255, 255, 0.03); }
                100% { transform: translate(0px, 0px); background-color: rgba(255, 255, 255, 0.02); }
            }
            #tv-awake-pixel {
                position: fixed;
                bottom: 2px;
                right: 2px;
                width: 2px;
                height: 2px;
                z-index: 99999;
                pointer-events: none;
                animation: tvKeepAwakePixel 3s infinite linear;
            }
        </style>
        <div id="tv-awake-pixel"></div>
    """, unsafe_allow_html=True)

    # Hardware Media Decoder + Navigator WakeLock for Amazon Fire TV
    if enable_wakelock:
        wakelock_html = """
        <!DOCTYPE html>
        <html>
        <body style="margin:0; padding:0; overflow:hidden; background:transparent;">
            <video id="keep-awake-video" width="2" height="2" muted loop playsinline autoplay
                   style="opacity: 0.02; position: fixed; bottom: 0; right: 0;"></video>
            <script>
                // 1. HTML5 Screen Wake Lock API
                let wakeLock = null;
                async function requestWakeLock() {
                    try {
                        if ('wakeLock' in navigator) {
                            wakeLock = await navigator.wakeLock.request('screen');
                        }
                    } catch (e) {}
                }
                requestWakeLock();
                document.addEventListener('visibilitychange', () => {
                    if (document.visibilityState === 'visible') requestWakeLock();
                });

                // 2. On-screen 2x2 Canvas-to-Video stream (engages hardware media decoder)
                const canvas = document.createElement('canvas');
                canvas.width = 4;
                canvas.height = 4;
                const ctx = canvas.getContext('2d');
                let step = 0;
                setInterval(() => {
                    step = (step + 1) % 255;
                    ctx.fillStyle = `rgb(${step}, ${255 - step}, 128)`;
                    ctx.fillRect(0, 0, 4, 4);
                }, 500);

                const video = document.getElementById('keep-awake-video');
                if (canvas.captureStream) {
                    video.srcObject = canvas.captureStream(2);
                    video.play().catch(() => {});
                }
            </script>
        </body>
        </html>
        """
        st.iframe(wakelock_html, height=2, width=2)

def cleanup_expired_assignments(assignments_table, history_table=None, timeout_minutes=AUTO_CLEAR_MINUTES):
    """
    Removes any room assignment older than timeout_minutes (default 60 mins).
    Returns True if any expired rooms were removed so the caller can trigger st.rerun() if needed.
    """
    now = datetime.now()
    removed_any = False

    for assignment in list(assignments_table.all()):
        assigned_str = assignment.get("assigned_at")
        if not assigned_str:
            # Backfill timestamp if an older card didn't have one
            assignments_table.update({"assigned_at": now.isoformat()}, doc_ids=[assignment.doc_id])
            continue

        assigned_dt = datetime.fromisoformat(assigned_str)
        elapsed_seconds = (now - assigned_dt).total_seconds()

        if elapsed_seconds >= timeout_minutes * 60:
            if history_table is not None:
                history_table.insert({
                    "date": now.strftime("%Y-%m-%d"),
                    "day_of_week": now.strftime("%A"),
                    "hour_assigned": assigned_dt.hour,
                    "room": assignment["room"],
                    "is_double_room": "(Double)" in assignment["room"],
                    "therapists": assignment.get("therapists", [assignment["therapist"]]),
                    "num_therapists": len(assignment.get("therapists", [assignment["therapist"]])),
                    "notes": assignment.get("notes", ""),
                    "assigned_at": assigned_str,
                    "cleared_at": now.isoformat(),
                    "turnaround_mins": float(timeout_minutes),
                    "auto_expired": True
                })
            assignments_table.remove(doc_ids=[assignment.doc_id])
            removed_any = True

    return removed_any

def render_sidebar():
    st.markdown("""
        <style>
            [data-testid="stSidebarNav"] {
                display: none !important;
            }
        </style>
    """, unsafe_allow_html=True)
    
    with st.sidebar:
        st.markdown("### Navigation")
        st.page_link("main.py", label="Front Desk Dispatch")
        st.page_link("pages/staff.py", label="Break Room Monitor")

def render_room_card(room, therapist, notes="", large=False, total_cards=1):
    """Renders the room card with Room, Therapist, and optional Notes."""
    if large:
        if total_cards > 6:
            # Compact TV sizing for 7-10+ cards (3 rows)
            title_size = "clamp(18px, 2.3vh, 24px)"
            sub_size = "clamp(16px, 2.0vh, 22px)"
            note_size = "clamp(14px, 1.7vh, 18px)"
            card_pad = "1.2vh 1.2vw"
            row_margin = "0.5vh"
        elif total_cards > 3:
            # Medium TV sizing for 4-6 cards (2 rows)
            title_size = "clamp(22px, 2.8vh, 30px)"
            sub_size = "clamp(18px, 2.4vh, 26px)"
            note_size = "clamp(16px, 2.0vh, 22px)"
            card_pad = "1.8vh 1.5vw"
            row_margin = "0.7vh"
        else:
            # Spacious TV sizing for 1-3 cards (1 row)
            title_size = "clamp(26px, 3.6vh, 38px)"
            sub_size = "clamp(20px, 2.8vh, 30px)"
            note_size = "clamp(18px, 2.3vh, 25px)"
            card_pad = "2.5vh 1.8vw"
            row_margin = "1.0vh"
    else:
        # Front Desk PC sizing
        title_size = "20px"
        sub_size = "17px"
        note_size = "15px"
        card_pad = "16px"
        row_margin = "6px"

    notes_clean = str(notes).strip()
    if notes_clean:
        notes_html = f'<div class="spa-card-notes" style="font-size: {note_size}; margin-top: {row_margin};"><strong>Notes:</strong> {notes_clean}</div>'
    else:
        notes_html = ""

    card_html = f"""
    <div class="spa-card" style="padding: {card_pad};">
        <div class="spa-card-title" style="font-size: {title_size}; margin-bottom: {row_margin};">{room}</div>
        <div class="spa-card-subtitle" style="font-size: {sub_size}; margin-bottom: 0;"><strong>Therapist:</strong> {therapist}</div>
        {notes_html}
    </div>
    """
    st.markdown(card_html, unsafe_allow_html=True)

def render_breakroom_grid(assignments):
    """
    80vh Break Room grid with extra-large dynamic fonts for no-notes cards
    and balanced header/notes sizing for cards with comments.
    """
    cards_html_list = []
    for a in assignments:
        room_str = html.escape(str(a.get("room", "")))
        therapist_str = html.escape(str(a.get("therapist", "")))
        notes_clean = html.escape(str(a.get("notes", "")).strip())
        
        has_notes_class = "has-notes" if notes_clean else "no-notes"
        notes_html = (
            f'<div class="spa-grid-notes"><strong>Notes:</strong> {notes_clean}</div>'
            if notes_clean else ""
        )

        card_html = (
            f'<div class="spa-grid-card {has_notes_class}">'
            f'<div class="spa-card-header">'
            f'<div class="spa-grid-title">{room_str}</div>'
            f'<div class="spa-grid-subtitle"><strong>Therapist:</strong> {therapist_str}</div>'
            f'</div>'
            f'{notes_html}'
            f'</div>'
        )
        cards_html_list.append(card_html)

    cards_html = "".join(cards_html_list)

    st.markdown(f"""
    <style>
        .spa-breakroom-grid {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(21%, 1fr));
            grid-auto-rows: 1fr;
            gap: 1.5vh 1.3vw;
            /* 80vh cuts the bottom empty gap in half while avoiding TV bezel cutoff */
            height: 80vh;
            width: 100%;
            max-width: 100% !important;
            box-sizing: border-box;
        }}
        .spa-grid-card {{
            container-type: size;
            border: 2px solid currentColor;
            border-radius: 1.4vh;
            padding: 2.5cqh 3cqi !important;
            display: flex;
            flex-direction: column;
            height: 100%;
            width: 100%;
            max-width: 100% !important;
            box-sizing: border-box;
            overflow: hidden;
        }}
        .spa-grid-card.no-notes {{
            justify-content: center;
            align-items: center;
        }}
        .spa-grid-card.has-notes {{
            justify-content: flex-start;
            align-items: stretch;
            padding: 2cqh 3cqi !important;
        }}
        .spa-grid-card > div {{
            width: 100% !important;
            max-width: 100% !important;
            margin-left: 0 !important;
            margin-right: 0 !important;
            box-sizing: border-box !important;
            word-break: normal !important;
            overflow-wrap: break-word !important;
        }}
        .spa-card-header {{
            display: flex;
            flex-direction: column;
            align-items: center;
            text-align: center !important;
            gap: 1.2cqh;
            flex-shrink: 0;
        }}
        /* Extra-large fonts when card has NO notes */
        .spa-grid-card.no-notes .spa-grid-title {{
            text-align: center !important;
            font-size: clamp(14px, min(13.5cqi, 30cqh), 5.5rem) !important;
            font-weight: 800 !important;
            line-height: 1.1 !important;
            margin: 0 !important;
        }}
        .spa-grid-card.no-notes .spa-grid-subtitle {{
            text-align: center !important;
            font-size: clamp(12px, min(10.5cqi, 23cqh), 4.0rem) !important;
            line-height: 1.15 !important;
            margin: 0 !important;
        }}
        /* Slightly larger but balanced header when card HAS notes */
        .spa-grid-card.has-notes .spa-grid-title {{
            text-align: center !important;
            font-size: clamp(12px, min(10.5cqi, 20cqh), 4.2rem) !important;
            font-weight: 800 !important;
            line-height: 1.1 !important;
            margin: 0 !important;
        }}
        .spa-grid-card.has-notes .spa-grid-subtitle {{
            text-align: center !important;
            font-size: clamp(11px, min(8.5cqi, 15.5cqh), 3.2rem) !important;
            line-height: 1.15 !important;
            margin: 0 !important;
        }}
        .spa-grid-notes {{
            flex: 1;
            min-height: 0;
            margin-top: 1.5cqh !important;
            padding-top: 1.5cqh !important;
            border-top: 1px solid rgba(128, 128, 128, 0.35);
            text-align: left !important;
            font-size: clamp(10px, min(7.5cqi, 14cqh), 2.6rem) !important;
            line-height: 1.22 !important;
            white-space: pre-wrap !important;
            overflow: hidden;
            opacity: 0.94;
        }}
    </style>
    <div class="spa-breakroom-grid">{cards_html}</div>
    """, unsafe_allow_html=True)


def apply_theme(hide_sidebar=False, compact_top=False):
    if not hide_sidebar:
        render_sidebar()
    
    apply_background_and_wakelock(bg_file="background.mp4", enable_wakelock=compact_top)
    
    top_space_css = """
        [data-testid="stHeader"] {
            background: transparent !important;
            height: 0px !important;
            min-height: 0px !important;
        }
        [data-testid="stToolbar"], [data-testid="collapsedControl"] {
            top: 1.5vh !important;
        }
        .block-container, [data-testid="stMainBlockContainer"] {
            padding-top: 3.2vh !important;
            padding-bottom: 1vh !important;
            padding-left: 3.2vw !important;
            padding-right: 3.2vw !important;
            max-width: 100% !important;
        }
        [data-testid="stVerticalBlock"] {
            gap: 0.5vh !important;
        }
        h1 {
            font-size: clamp(1.2rem, 4.0vh, 3.0rem) !important;
            margin-top: 0px !important;
            padding-top: 0px !important;
            margin-bottom: 0.8vh !important;
            line-height: 1.1 !important;
        }
    """ if compact_top else ""

    custom_css = f"""
    <style>
        {top_space_css}

        /* 1. Thicker, brighter horizontal separators (st.divider / hr) */
        hr, [data-testid="stDivider"] hr {{
            border: none !important;
            border-top: 2px solid rgba(255, 255, 255, 0.75) !important;
            opacity: 1 !important;
        }}

        /* 2. Thicker, brighter border outlines for st.form and bordered st.container boxes */
        [data-testid="stForm"],
        [data-testid="stVerticalBlockBorderWrapper"] {{
            border: 2px solid rgba(255, 255, 255, 0.8) !important;
            border-radius: 12px !important;
            background: rgba(15, 20, 30, 0.55) !important;
            backdrop-filter: blur(6px) !important;
            -webkit-backdrop-filter: blur(6px) !important;
        }}

        /* 3. Brighter outlines on buttons (Add to Shift, Remove, Assign to Room, Clear Room) */
        [data-testid="stBaseButton-secondary"],
        [data-testid="stFormSubmitButton"] button,
        .stButton > button {{
            border: 1.5px solid rgba(255, 255, 255, 0.8) !important;
            background-color: rgba(20, 26, 38, 0.85) !important;
            color: #ffffff !important;
            font-weight: 600 !important;
        }}
        .stButton > button:hover,
        [data-testid="stFormSubmitButton"] button:hover {{
            border-color: #ffffff !important;
            background-color: rgba(255, 255, 255, 0.15) !important;
        }}

        /* 4. Subtle crisp border around text inputs and dropdowns so they pop against the background */
        [data-baseweb="input"],
        [data-baseweb="select"] > div {{
            border: 1px solid rgba(255, 255, 255, 0.45) !important;
        }}

        [data-testid="stAudio"] {{
            display: none !important;
        }}

        .spa-card {{
            border: 2px solid #ffffff !important;
            border-radius: 12px !important;
            margin-bottom: 1.2vh !important;
        }}
        .spa-card-title {{
            font-weight: 700 !important;
            line-height: 1.2 !important;
        }}
        .spa-card-subtitle {{
            line-height: 1.3 !important;
            white-space: nowrap !important;
            overflow: hidden !important;
            text-overflow: ellipsis !important;
        }}
        .spa-card-notes {{
            line-height: 1.35 !important;
            white-space: pre-wrap !important;
            word-wrap: break-word !important;
            opacity: 0.9 !important;
        }}
    </style>
    """
    st.markdown(custom_css, unsafe_allow_html=True)