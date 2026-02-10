# Decision Log — SKYLINK Drone Operations Coordinator AI Agent

## Key Assumptions

1. **Pilot-skill exclusivity**: A pilot cannot operate in two overlapping missions regardless of whether they have the skills for both. Time is the hard constraint.
2. **Location = base**: A pilot/drone's `location` field represents their base/current city. Travel between cities is possible but flagged as a warning-level conflict, not a blocker.
3. **Single-drone per mission**: Each mission requires exactly one pilot and one drone. Multi-drone swarm missions are out of scope for v1.
4. **Data fits in memory**: With fleet sizes typical of a mid-scale drone company (tens of pilots, dozens of drones, hundreds of missions), an in-memory store is sufficient. No database needed for the prototype.
5. **Google Sheets as source of truth (when connected)**: When Sheets sync is active, status changes propagate immediately. When offline, the app works with CSV data as fallback.

## Trade-offs Chosen

| Decision | Alternative | Why |
|----------|-------------|-----|
| **Streamlit** as framework | Flask + React, Gradio | Single-file Python deployment, native chat UI with `st.chat_message`, built-in data tables, one-click deploy to Streamlit Cloud. Trade-off: less customizable than React but dramatically faster to build and deploy. |
| **Rule-based NLP** vs LLM | OpenAI/Gemini API calls | Zero external API dependency means the prototype works offline, has no API costs, and has deterministic behavior. The intent classifier covers 25+ intents with regex patterns. Trade-off: less flexible than an LLM for novel queries, but far more predictable and debuggable. |
| **Weighted scoring** for matching | Simple filter-and-pick | A scoring algorithm (skills: 30pts, certs: 25pts, location: 20pts, availability: 15pts) produces ranked candidates with transparent reasoning. Trade-off: scoring weights are heuristic, not learned. |
| **Singleton DataStore** | Per-request loading | Maintains state across chat interactions within a session. Trade-off: not multi-tenant without session isolation (which Streamlit handles via `st.session_state`). |
| **gspread** for Sheets | googleapis directly | Higher-level API, cleaner code, well-maintained. Trade-off: slightly less control over batch operations. |

## What I'd Do Differently With More Time

1. **LLM integration**: Add optional OpenAI/Gemini function-calling as a second agent layer for truly free-form conversation, while keeping the rule-based engine as a fast-path fallback.
2. **Database backend**: Replace in-memory store with PostgreSQL or SQLite for persistence across restarts and multi-user support.
3. **Real-time notifications**: Push alerts via Slack/email when conflicts are detected or urgent reassignments trigger.
4. **Map visualization**: Add a Folium/Mapbox map showing pilot and drone locations with mission zones.
5. **Audit trail**: Log every state change with timestamps for compliance and accountability.
6. **Multi-drone missions**: Support missions requiring multiple drones (e.g., large-area surveys).
7. **Automated scheduling**: Build a full constraint-satisfaction solver (e.g., OR-Tools) for global schedule optimization rather than greedy per-mission matching.

## Interpretation of "Urgent Reassignments"

**Definition**: An urgent reassignment is triggered when a high-priority mission cannot be staffed from the available pool and requires preempting resources from lower-priority missions.

**Implementation — Priority-Based Preemption with Minimum Disruption**:

1. **Trigger**: User requests reassignment for a specific mission or the system auto-detects the highest-priority unassigned mission.
2. **Step 1 — Try available pool**: The matching engine scores all available pilots and drones. If a clean (conflict-free) assignment exists, use it.
3. **Step 2 — Preemptive scan**: If no clean assignment exists, scan active/planned missions sorted by priority (lowest first). Identify missions whose assigned pilot/drone meets the urgent mission's requirements.
4. **Step 3 — Cascade**: Unassign the preempted mission's resources and reassign them to the urgent mission. The preempted mission is flagged as needing new assignment.
5. **Constraint**: Preemption only happens when `priority(urgent_mission) > priority(victim_mission)`. Equal-priority missions are never preempted.
6. **Output**: A full reassignment plan with steps, displaced missions, and recommendations — giving the coordinator visibility before (or after) auto-execution.

This mirrors real-world operations: an "Urgent" client call preempts a "Standard" survey, but never another "Urgent" mission.
