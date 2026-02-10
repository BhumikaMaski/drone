"""
SKYLINK — Drone Operations Coordinator AI Agent
Main Streamlit Application

A Mission-Control themed conversational interface for managing
drone fleet operations, pilot assignments, and conflict detection.
"""

import streamlit as st
import pandas as pd
import plotly.graph_objects as go
import plotly.express as px
import sys
import os

# Ensure the project root is in the path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from src.agent.engine import SkyLinkAgent
from src.sheets.client import GoogleSheetsClient
from src.data.models import PilotStatus, DroneStatus, MissionPriority

# ── Page Configuration ────────────────────────────────────────────

st.set_page_config(
    page_title="SKYLINK | Drone Ops Coordinator",
    page_icon="🛰️",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── Custom CSS — Mission Control Theme ────────────────────────────

st.markdown("""
<style>
    /* Main theme overrides */
    .stApp {
        background: linear-gradient(135deg, #0a0e17 0%, #0d1320 50%, #111827 100%);
    }

    /* Header styling */
    .main-header {
        background: linear-gradient(90deg, #0f172a 0%, #1a2744 50%, #0f172a 100%);
        border: 1px solid #1e3a5f;
        border-radius: 12px;
        padding: 20px 30px;
        margin-bottom: 20px;
        text-align: center;
        box-shadow: 0 0 30px rgba(0, 212, 170, 0.1);
    }

    .main-header h1 {
        color: #00d4aa;
        font-size: 2.2em;
        margin: 0;
        letter-spacing: 4px;
        font-weight: 700;
    }

    .main-header p {
        color: #7dd3c0;
        margin: 5px 0 0 0;
        font-size: 0.9em;
        letter-spacing: 2px;
    }

    /* Status indicator */
    .status-bar {
        display: flex;
        justify-content: center;
        gap: 30px;
        margin-top: 10px;
        flex-wrap: wrap;
    }

    .status-item {
        display: flex;
        align-items: center;
        gap: 6px;
        color: #94a3b8;
        font-size: 0.8em;
    }

    .status-dot {
        width: 8px;
        height: 8px;
        border-radius: 50%;
        display: inline-block;
    }

    .status-dot.green { background: #00d4aa; box-shadow: 0 0 6px #00d4aa; }
    .status-dot.amber { background: #f59e0b; box-shadow: 0 0 6px #f59e0b; }
    .status-dot.red { background: #ef4444; box-shadow: 0 0 6px #ef4444; }

    /* Chat messages */
    .agent-msg {
        background: linear-gradient(135deg, #132237 0%, #0f1d30 100%);
        border: 1px solid #1e3a5f;
        border-left: 3px solid #00d4aa;
        border-radius: 8px;
        padding: 15px 20px;
        margin: 10px 0;
        color: #e0e6f0;
    }

    .user-msg {
        background: linear-gradient(135deg, #1a2744 0%, #1e3050 100%);
        border: 1px solid #2d4a6f;
        border-left: 3px solid #3b82f6;
        border-radius: 8px;
        padding: 15px 20px;
        margin: 10px 0;
        color: #e0e6f0;
    }

    /* Metric cards */
    .metric-card {
        background: linear-gradient(135deg, #0f172a, #1a2744);
        border: 1px solid #1e3a5f;
        border-radius: 10px;
        padding: 15px;
        text-align: center;
        box-shadow: 0 4px 15px rgba(0, 0, 0, 0.3);
    }

    .metric-card h3 {
        color: #00d4aa;
        font-size: 2em;
        margin: 0;
    }

    .metric-card p {
        color: #94a3b8;
        margin: 5px 0 0 0;
        font-size: 0.85em;
    }

    /* Sidebar styling */
    section[data-testid="stSidebar"] {
        background: linear-gradient(180deg, #0a0e17 0%, #111827 100%);
        border-right: 1px solid #1e3a5f;
    }

    section[data-testid="stSidebar"] .stMarkdown h1,
    section[data-testid="stSidebar"] .stMarkdown h2,
    section[data-testid="stSidebar"] .stMarkdown h3 {
        color: #00d4aa;
    }

    /* Quick action buttons */
    .quick-actions {
        display: flex;
        gap: 8px;
        flex-wrap: wrap;
        margin: 10px 0;
    }

    /* Tab styling fix */
    .stTabs [data-baseweb="tab-list"] {
        gap: 8px;
    }

    .stTabs [data-baseweb="tab"] {
        background: #132237;
        border: 1px solid #1e3a5f;
        border-radius: 6px;
        color: #94a3b8;
    }

    .stTabs [aria-selected="true"] {
        background: #1a2744 !important;
        border-color: #00d4aa !important;
        color: #00d4aa !important;
    }

    /* Input styling */
    .stTextInput input {
        background: #0f172a !important;
        border: 1px solid #1e3a5f !important;
        color: #e0e6f0 !important;
        border-radius: 8px !important;
    }

    .stTextInput input:focus {
        border-color: #00d4aa !important;
        box-shadow: 0 0 10px rgba(0, 212, 170, 0.2) !important;
    }
</style>
""", unsafe_allow_html=True)


# ── Session State Initialization ──────────────────────────────────

def init_session_state():
    if "agent" not in st.session_state:
        st.session_state.agent = SkyLinkAgent()
    if "messages" not in st.session_state:
        st.session_state.messages = []
    if "sheets_client" not in st.session_state:
        st.session_state.sheets_client = GoogleSheetsClient()
    if "sheets_connected" not in st.session_state:
        st.session_state.sheets_connected = False

init_session_state()

agent: SkyLinkAgent = st.session_state.agent
sheets: GoogleSheetsClient = st.session_state.sheets_client


# ── Sidebar ───────────────────────────────────────────────────────

with st.sidebar:
    st.markdown("### 🛰️ SKYLINK")
    st.markdown("*Mission Control Panel*")
    st.markdown("---")

    # Quick Stats
    stats = agent.store.get_stats()
    st.markdown("#### System Status")
    col1, col2 = st.columns(2)
    with col1:
        st.metric("Pilots", stats["total_pilots"], f"{stats['available_pilots']} avail")
        st.metric("Missions", stats["total_missions"], f"{stats['urgent_missions']} urgent")
    with col2:
        st.metric("Drones", stats["total_drones"], f"{stats['available_drones']} avail")
        st.metric("Active", stats["active_missions"], f"{stats['planned_missions']} planned")

    st.markdown("---")

    # Google Sheets Config
    st.markdown("#### Google Sheets Sync")
    with st.expander("Configure Connection", expanded=False):
        creds_file = st.file_uploader(
            "Service Account JSON Key",
            type=["json"],
            help="Upload your Google Cloud service account JSON key file",
        )
        sheet_id = st.text_input(
            "Google Sheet ID",
            placeholder="e.g., 1BxiMVs0XRA5nFMdKvBdBZjgmUUqptlbs74OgVE2upms",
            help="The ID from your Google Sheet URL",
        )

        if st.button("Connect", type="primary", use_container_width=True):
            if creds_file and sheet_id:
                creds_json = creds_file.read().decode("utf-8")
                success = sheets.connect(creds_json, sheet_id)
                if success:
                    st.session_state.sheets_connected = True
                    # Register sync callback
                    agent.store.register_sync_callback(sheets.sync_callback)
                    st.success(f"Connected to: {sheets.spreadsheet.title}")
                else:
                    st.error("Connection failed. Check credentials and sheet ID.")
            else:
                st.warning("Please provide both credentials and sheet ID.")

        if st.session_state.sheets_connected:
            st.markdown("🟢 **Connected**")
            if st.button("Sync Now", use_container_width=True):
                result = sheets.full_sync_from_store(agent.store)
                if result.get("success"):
                    st.success(
                        f"Synced {result['pilots_synced']} pilots, "
                        f"{result['drones_synced']} drones"
                    )
                else:
                    st.error(f"Sync failed: {result.get('error', 'Unknown error')}")
        else:
            st.markdown("🔴 **Not connected**")
            st.caption("App works offline with CSV data. Connect to enable 2-way sync.")

    st.markdown("---")

    # Quick Actions
    st.markdown("#### Quick Commands")
    quick_cmds = {
        "📋 Show Pilots": "Show all pilots",
        "🚁 Show Drones": "Show all drones",
        "🎯 Show Missions": "Show all missions",
        "✅ Available Pilots": "Available pilots",
        "🔍 Scan Conflicts": "Scan for conflicts",
        "📊 Dashboard": "Show stats",
        "⚡ Urgent Reassign": "Handle urgent reassignment",
        "🔧 Maintenance Check": "Maintenance check",
    }

    for label, cmd in quick_cmds.items():
        if st.button(label, use_container_width=True, key=f"qc_{cmd}"):
            st.session_state.messages.append({"role": "user", "content": cmd})
            response = agent.process(cmd)
            st.session_state.messages.append({"role": "assistant", "content": response})
            st.rerun()

    st.markdown("---")
    if st.button("🔄 Reset Agent", use_container_width=True):
        agent.reset()
        st.session_state.messages = []
        st.rerun()


# ── Main Content ──────────────────────────────────────────────────

# Header
mission_dot_color = "green" if not stats.get("urgent_missions") else "amber"
st.markdown(f"""
<div class="main-header">
    <h1>🛰️ SKYLINK</h1>
    <p>DRONE OPERATIONS COORDINATOR — AI AGENT</p>
    <div class="status-bar">
        <span class="status-item"><span class="status-dot green"></span> SYSTEM ONLINE</span>
        <span class="status-item"><span class="status-dot green"></span> {stats["total_pilots"]} PILOTS TRACKED</span>
        <span class="status-item"><span class="status-dot green"></span> {stats["total_drones"]} DRONES IN FLEET</span>
        <span class="status-item"><span class="status-dot {mission_dot_color}"></span> {stats["total_missions"]} MISSIONS</span>
    </div>
</div>
""", unsafe_allow_html=True)


# Tabs: Chat | Dashboard | Data Explorer
tab_chat, tab_dashboard, tab_data = st.tabs(["💬 Mission Comms", "📊 Operations Dashboard", "📁 Data Explorer"])


# ── Tab 1: Chat Interface ────────────────────────────────────────

with tab_chat:
    # Display welcome message if no history
    if not st.session_state.messages:
        welcome = agent.process("hello")
        st.session_state.messages.append({"role": "assistant", "content": welcome})

    # Chat history
    chat_container = st.container()
    with chat_container:
        for msg in st.session_state.messages:
            with st.chat_message(msg["role"], avatar="🛰️" if msg["role"] == "assistant" else "👤"):
                st.markdown(msg["content"])

    # Chat input
    if prompt := st.chat_input("Enter command or ask a question..."):
        # Add user message
        st.session_state.messages.append({"role": "user", "content": prompt})
        with st.chat_message("user", avatar="👤"):
            st.markdown(prompt)

        # Get agent response
        with st.chat_message("assistant", avatar="🛰️"):
            with st.spinner("Processing..."):
                response = agent.process(prompt)
            st.markdown(response)
        st.session_state.messages.append({"role": "assistant", "content": response})


# ── Tab 2: Dashboard ─────────────────────────────────────────────

with tab_dashboard:
    st.markdown("### Operations Overview")

    # Metrics row
    m1, m2, m3, m4 = st.columns(4)
    with m1:
        st.markdown(f"""
        <div class="metric-card">
            <h3>{stats['available_pilots']}/{stats['total_pilots']}</h3>
            <p>Pilots Available</p>
        </div>
        """, unsafe_allow_html=True)
    with m2:
        st.markdown(f"""
        <div class="metric-card">
            <h3>{stats['available_drones']}/{stats['total_drones']}</h3>
            <p>Drones Available</p>
        </div>
        """, unsafe_allow_html=True)
    with m3:
        st.markdown(f"""
        <div class="metric-card">
            <h3>{stats['active_missions']}</h3>
            <p>Active Missions</p>
        </div>
        """, unsafe_allow_html=True)
    with m4:
        st.markdown(f"""
        <div class="metric-card">
            <h3>{stats['urgent_missions']}</h3>
            <p>Urgent Missions</p>
        </div>
        """, unsafe_allow_html=True)

    st.markdown("---")

    # Charts
    chart1, chart2 = st.columns(2)

    with chart1:
        st.markdown("#### Pilot Status Distribution")
        pilot_status_counts = {}
        for p in agent.store.get_all_pilots():
            s = p.status.value
            pilot_status_counts[s] = pilot_status_counts.get(s, 0) + 1

        colors = {
            "Available": "#00d4aa",
            "Assigned": "#3b82f6",
            "On Leave": "#f59e0b",
            "Unavailable": "#ef4444",
        }

        fig1 = go.Figure(data=[go.Pie(
            labels=list(pilot_status_counts.keys()),
            values=list(pilot_status_counts.values()),
            hole=0.5,
            marker_colors=[colors.get(k, "#94a3b8") for k in pilot_status_counts.keys()],
            textinfo="label+value",
            textfont=dict(color="#e0e6f0"),
        )])
        fig1.update_layout(
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            font=dict(color="#e0e6f0"),
            showlegend=False,
            height=300,
            margin=dict(t=20, b=20, l=20, r=20),
        )
        st.plotly_chart(fig1, use_container_width=True)

    with chart2:
        st.markdown("#### Drone Fleet Status")
        drone_status_counts = {}
        for d in agent.store.get_all_drones():
            s = d.status.value
            drone_status_counts[s] = drone_status_counts.get(s, 0) + 1

        d_colors = {
            "Available": "#00d4aa",
            "Deployed": "#3b82f6",
            "Maintenance": "#f59e0b",
            "Retired": "#ef4444",
        }

        fig2 = go.Figure(data=[go.Pie(
            labels=list(drone_status_counts.keys()),
            values=list(drone_status_counts.values()),
            hole=0.5,
            marker_colors=[d_colors.get(k, "#94a3b8") for k in drone_status_counts.keys()],
            textinfo="label+value",
            textfont=dict(color="#e0e6f0"),
        )])
        fig2.update_layout(
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            font=dict(color="#e0e6f0"),
            showlegend=False,
            height=300,
            margin=dict(t=20, b=20, l=20, r=20),
        )
        st.plotly_chart(fig2, use_container_width=True)

    # Mission timeline
    st.markdown("#### Mission Timeline")
    missions = agent.store.get_all_missions()
    if missions:
        timeline_data = []
        priority_colors = {
            "Urgent": "#ef4444",
            "High": "#f59e0b",
            "Standard": "#3b82f6",
            "Low": "#00d4aa",
        }
        for m in missions:
            timeline_data.append({
                "Mission": f"{m.project_id} ({m.client})",
                "Start": pd.Timestamp(m.start_date),
                "End": pd.Timestamp(m.end_date),
                "Priority": m.priority.value,
                "Status": m.status.value,
                "Pilot": m.assigned_pilot or "Unassigned",
                "Drone": m.assigned_drone or "Unassigned",
            })

        df_timeline = pd.DataFrame(timeline_data)
        fig3 = px.timeline(
            df_timeline,
            x_start="Start",
            x_end="End",
            y="Mission",
            color="Priority",
            color_discrete_map=priority_colors,
            hover_data=["Status", "Pilot", "Drone"],
        )
        fig3.update_layout(
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            font=dict(color="#e0e6f0"),
            height=250,
            margin=dict(t=20, b=20, l=20, r=20),
            xaxis=dict(gridcolor="#1e3a5f"),
            yaxis=dict(gridcolor="#1e3a5f"),
        )
        st.plotly_chart(fig3, use_container_width=True)

    # Conflict Radar
    st.markdown("#### Conflict Radar")
    from src.conflicts.detector import ConflictDetector
    detector = ConflictDetector(agent.store)
    conflicts = detector.run_full_scan()

    if conflicts:
        st.warning(f"**{len(conflicts)} conflict(s) detected!**")
        for c in conflicts:
            severity_color = {
                "CRITICAL": "🔴",
                "WARNING": "🟡",
                "INFO": "🔵",
            }
            icon = severity_color.get(c.severity.value, "⚪")
            with st.expander(f"{icon} {c.conflict_type.value} — {c.severity.value}"):
                st.markdown(f"**Description:** {c.description}")
                st.markdown(f"**Entities:** {', '.join(c.entity_ids)}")
                st.markdown(f"**Mission:** {c.mission_id or 'N/A'}")
                st.markdown(f"**Recommendation:** {c.recommendation}")
    else:
        st.success("**All clear!** No conflicts detected.")


# ── Tab 3: Data Explorer ─────────────────────────────────────────

with tab_data:
    st.markdown("### Data Explorer")

    data_tab1, data_tab2, data_tab3 = st.tabs(["👨‍✈️ Pilots", "🚁 Drones", "🎯 Missions"])

    with data_tab1:
        st.markdown("#### Pilot Roster")
        pilots_data = [p.to_dict() for p in agent.store.get_all_pilots()]
        if pilots_data:
            df_pilots = pd.DataFrame(pilots_data)
            st.dataframe(
                df_pilots,
                use_container_width=True,
                hide_index=True,
                column_config={
                    "status": st.column_config.TextColumn("Status", width="small"),
                    "pilot_id": st.column_config.TextColumn("ID", width="small"),
                },
            )

        # Inline pilot status update
        st.markdown("##### Update Pilot Status")
        up_col1, up_col2, up_col3 = st.columns([1, 1, 1])
        with up_col1:
            sel_pilot = st.selectbox(
                "Select Pilot",
                options=[f"{p.pilot_id} - {p.name}" for p in agent.store.get_all_pilots()],
                key="upd_pilot_sel",
            )
        with up_col2:
            new_p_status = st.selectbox(
                "New Status",
                options=["Available", "On Leave", "Unavailable", "Assigned"],
                key="upd_pilot_status",
            )
        with up_col3:
            st.markdown("<br>", unsafe_allow_html=True)
            if st.button("Update Pilot", type="primary", key="upd_pilot_btn"):
                pid = sel_pilot.split(" - ")[0]
                status_map = {
                    "Available": PilotStatus.AVAILABLE,
                    "On Leave": PilotStatus.ON_LEAVE,
                    "Unavailable": PilotStatus.UNAVAILABLE,
                    "Assigned": PilotStatus.ASSIGNED,
                }
                agent.store.update_pilot_status(pid, status_map[new_p_status])
                st.success(f"Updated {pid} to {new_p_status}")
                st.rerun()

    with data_tab2:
        st.markdown("#### Drone Fleet")
        drones_data = [d.to_dict() for d in agent.store.get_all_drones()]
        if drones_data:
            df_drones = pd.DataFrame(drones_data)
            st.dataframe(
                df_drones,
                use_container_width=True,
                hide_index=True,
            )

        # Inline drone status update
        st.markdown("##### Update Drone Status")
        ud_col1, ud_col2, ud_col3 = st.columns([1, 1, 1])
        with ud_col1:
            sel_drone = st.selectbox(
                "Select Drone",
                options=[f"{d.drone_id} - {d.model}" for d in agent.store.get_all_drones()],
                key="upd_drone_sel",
            )
        with ud_col2:
            new_d_status = st.selectbox(
                "New Status",
                options=["Available", "Maintenance", "Deployed", "Retired"],
                key="upd_drone_status",
            )
        with ud_col3:
            st.markdown("<br>", unsafe_allow_html=True)
            if st.button("Update Drone", type="primary", key="upd_drone_btn"):
                did = sel_drone.split(" - ")[0]
                status_map = {
                    "Available": DroneStatus.AVAILABLE,
                    "Maintenance": DroneStatus.MAINTENANCE,
                    "Deployed": DroneStatus.DEPLOYED,
                    "Retired": DroneStatus.RETIRED,
                }
                agent.store.update_drone_status(did, status_map[new_d_status])
                st.success(f"Updated {did} to {new_d_status}")
                st.rerun()

    with data_tab3:
        st.markdown("#### Missions")
        missions_data = [m.to_dict() for m in agent.store.get_all_missions()]
        if missions_data:
            df_missions = pd.DataFrame(missions_data)
            st.dataframe(
                df_missions,
                use_container_width=True,
                hide_index=True,
            )


# ── Footer ────────────────────────────────────────────────────────

st.markdown("---")
st.markdown(
    "<div style='text-align:center; color:#4a5568; font-size:0.8em;'>"
    "SKYLINK v1.0 | Drone Operations Coordinator AI Agent | "
    "Built with Streamlit + Python"
    "</div>",
    unsafe_allow_html=True,
)
