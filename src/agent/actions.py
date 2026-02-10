"""
Action Executor — executes the resolved intent by calling the appropriate
business logic and formatting the response.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from src.data.models import (
    DroneStatus, MissionPriority, PilotStatus,
)
from src.conflicts.detector import ConflictDetector
from src.matching.matcher import MatchingEngine
from src.reassignment.engine import ReassignmentEngine

if TYPE_CHECKING:
    from src.data.store import DataStore
    from src.agent.intents import ParsedInput


class ActionExecutor:
    """Executes actions based on parsed intents."""

    def __init__(self, store: "DataStore"):
        self.store = store
        self.conflict_detector = ConflictDetector(store)
        self.matcher = MatchingEngine(store)
        self.reassignment_engine = ReassignmentEngine(store)

    def execute(self, parsed: "ParsedInput") -> str:
        from src.agent.intents import Intent

        handlers = {
            Intent.GREETING: self._handle_greeting,
            Intent.HELP: self._handle_help,
            Intent.LIST_PILOTS: self._handle_list_pilots,
            Intent.QUERY_PILOT: self._handle_query_pilot,
            Intent.PILOT_AVAILABILITY: self._handle_pilot_availability,
            Intent.UPDATE_PILOT_STATUS: self._handle_update_pilot_status,
            Intent.LIST_DRONES: self._handle_list_drones,
            Intent.QUERY_DRONE: self._handle_query_drone,
            Intent.DRONE_AVAILABILITY: self._handle_drone_availability,
            Intent.UPDATE_DRONE_STATUS: self._handle_update_drone_status,
            Intent.MAINTENANCE_CHECK: self._handle_maintenance_check,
            Intent.LIST_MISSIONS: self._handle_list_missions,
            Intent.QUERY_MISSION: self._handle_query_mission,
            Intent.ASSIGN_PILOT: self._handle_assign_pilot,
            Intent.ASSIGN_DRONE: self._handle_assign_drone,
            Intent.AUTO_ASSIGN: self._handle_auto_assign,
            Intent.UNASSIGN: self._handle_unassign,
            Intent.FIND_BEST_PILOT: self._handle_find_best_pilot,
            Intent.FIND_BEST_DRONE: self._handle_find_best_drone,
            Intent.RUN_CONFLICT_SCAN: self._handle_conflict_scan,
            Intent.URGENT_REASSIGN: self._handle_urgent_reassign,
            Intent.SHOW_STATS: self._handle_stats,
            Intent.SHOW_DASHBOARD: self._handle_stats,
            Intent.SYNC_SHEETS: self._handle_sync,
            Intent.UNKNOWN: self._handle_unknown,
        }

        handler = handlers.get(parsed.intent, self._handle_unknown)
        try:
            return handler(parsed)
        except Exception as e:
            return f"**Error executing command:** {str(e)}\n\nPlease try again or type `help` for available commands."

    # ── Handlers ─────────────────────────────────────────────────

    def _handle_greeting(self, parsed: "ParsedInput") -> str:
        return (
            "**Welcome to SKYLINK Mission Control**\n\n"
            "I'm your Drone Operations Coordinator. I can help you with:\n\n"
            "- **Pilot roster** — availability, assignments, status updates\n"
            "- **Drone fleet** — inventory, capabilities, maintenance flags\n"
            "- **Missions** — tracking, assignments, conflict detection\n"
            "- **Smart matching** — find the best pilot+drone for any mission\n"
            "- **Urgent reassignments** — handle priority-based reshuffling\n\n"
            "Type `help` for a full command guide, or just ask me anything in natural language!"
        )

    def _handle_help(self, parsed: "ParsedInput") -> str:
        return (
            "**SKYLINK Command Guide**\n\n"
            "**Roster Management:**\n"
            "- `Show all pilots` — List the full pilot roster\n"
            "- `Available pilots` — Who's free right now?\n"
            "- `Pilots in Bangalore with Mapping skill` — Filter by location/skill\n"
            "- `Update pilot P001 status to On Leave` — Change pilot status\n"
            "- `Show pilot P001` / `Tell me about Arjun` — Pilot details\n\n"
            "**Drone Fleet:**\n"
            "- `Show all drones` — List fleet inventory\n"
            "- `Available drones` — Which drones are ready?\n"
            "- `Maintenance check` — Flag overdue maintenance\n"
            "- `Update drone D001 to Maintenance` — Change drone status\n\n"
            "**Missions:**\n"
            "- `Show all missions` — List all projects\n"
            "- `Mission PRJ001 details` — Mission info\n\n"
            "**Assignments:**\n"
            "- `Assign pilot P001 to PRJ001` — Manual assignment\n"
            "- `Auto assign PRJ001` — Smart matching\n"
            "- `Find best pilot for PRJ001` — Ranked candidates\n"
            "- `Unassign PRJ001` — Clear assignment\n\n"
            "**Conflict Detection:**\n"
            "- `Scan for conflicts` — Full system scan\n"
            "- `Any issues?` — Quick conflict check\n\n"
            "**Urgent Reassignment:**\n"
            "- `Urgent reassign PRJ002` — Priority-based reassignment\n"
            "- `Handle urgent reassignment` — Auto-detect highest priority\n\n"
            "**Other:**\n"
            "- `Show stats` / `Dashboard` — System overview\n"
            "- `Sync to Google Sheets` — Push/pull data\n"
        )

    def _handle_list_pilots(self, parsed: "ParsedInput") -> str:
        pilots = self.store.get_all_pilots()
        filters = parsed.filters

        if filters.get("location"):
            pilots = [p for p in pilots if p.location.lower() == filters["location"].lower()]
        if filters.get("skill"):
            pilots = [p for p in pilots if p.has_skill(filters["skill"])]
        if filters.get("certification"):
            pilots = [p for p in pilots if p.has_certification(filters["certification"])]

        if not pilots:
            return "No pilots found matching the specified criteria."

        header = "**Pilot Roster"
        if filters:
            filter_strs = [f"{k}: {v}" for k, v in filters.items()]
            header += f" (Filtered: {', '.join(filter_strs)})"
        header += f"** ({len(pilots)} pilots)\n\n"

        lines = [header]
        lines.append("| ID | Name | Skills | Certs | Location | Status | Assignment |")
        lines.append("|------|--------|------------|---------|------------|-----------|--------------|")
        for p in pilots:
            lines.append(
                f"| {p.pilot_id} | {p.name} | {', '.join(p.skills)} | "
                f"{', '.join(p.certifications)} | {p.location} | "
                f"{self._status_icon(p.status.value)} {p.status.value} | "
                f"{p.current_assignment or '–'} |"
            )
        return "\n".join(lines)

    def _handle_query_pilot(self, parsed: "ParsedInput") -> str:
        pid = parsed.entities.get("pilot_id")
        if not pid:
            name = parsed.entities.get("pilot_name")
            if name:
                pilot = self.store.find_pilot_by_name(name)
            else:
                return "Please specify a pilot ID (e.g., P001) or name (e.g., Arjun)."
        else:
            pilot = self.store.get_pilot(pid)

        if not pilot:
            return f"Pilot not found. Available IDs: {', '.join(self.store.pilots.keys())}"

        missions = self.store.get_pilot_missions(pilot.pilot_id)
        mission_info = ""
        if missions:
            mission_info = "\n**Assigned Missions:**\n"
            for m in missions:
                mission_info += f"- {m.project_id} ({m.client}) | {m.start_date} to {m.end_date} | {m.priority.value}\n"

        return (
            f"**Pilot Details: {pilot.name}** ({pilot.pilot_id})\n\n"
            f"- **Skills:** {', '.join(pilot.skills)}\n"
            f"- **Certifications:** {', '.join(pilot.certifications)}\n"
            f"- **Location:** {pilot.location}\n"
            f"- **Status:** {self._status_icon(pilot.status.value)} {pilot.status.value}\n"
            f"- **Current Assignment:** {pilot.current_assignment or 'None'}\n"
            f"- **Available From:** {pilot.available_from or 'Now'}\n"
            f"{mission_info}"
        )

    def _handle_pilot_availability(self, parsed: "ParsedInput") -> str:
        pilots = self.store.get_available_pilots()
        filters = parsed.filters

        if filters.get("location"):
            pilots = [p for p in pilots if p.location.lower() == filters["location"].lower()]
        if filters.get("skill"):
            pilots = [p for p in pilots if p.has_skill(filters["skill"])]
        if filters.get("certification"):
            pilots = [p for p in pilots if p.has_certification(filters["certification"])]

        if not pilots:
            return "No available pilots found matching the criteria."

        lines = [f"**Available Pilots** ({len(pilots)} found)\n"]
        for p in pilots:
            lines.append(
                f"- **{p.name}** ({p.pilot_id}) | Skills: {', '.join(p.skills)} | "
                f"Location: {p.location}"
            )
        return "\n".join(lines)

    def _handle_update_pilot_status(self, parsed: "ParsedInput") -> str:
        pid = parsed.entities.get("pilot_id")
        if not pid:
            return "Please specify a pilot ID (e.g., `Update pilot P001 status to Available`)."

        new_status_str = parsed.entities.get("pilot_status")
        if not new_status_str:
            return "Please specify the new status: `Available`, `On Leave`, `Unavailable`, or `Assigned`."

        status_map = {
            "available": PilotStatus.AVAILABLE,
            "on leave": PilotStatus.ON_LEAVE,
            "unavailable": PilotStatus.UNAVAILABLE,
            "assigned": PilotStatus.ASSIGNED,
        }
        new_status = status_map.get(new_status_str.lower().strip())
        if not new_status:
            return f"Invalid status: '{new_status_str}'. Use: Available, On Leave, Unavailable, Assigned."

        success = self.store.update_pilot_status(pid, new_status)
        if success:
            pilot = self.store.get_pilot(pid)
            return (
                f"**Status Updated**\n\n"
                f"Pilot **{pilot.name}** ({pid}) is now **{new_status.value}**.\n\n"
                f"_This change will sync to Google Sheets automatically._"
            )
        return f"Failed to update. Pilot {pid} not found."

    def _handle_list_drones(self, parsed: "ParsedInput") -> str:
        drones = self.store.get_all_drones()
        filters = parsed.filters

        if filters.get("location"):
            drones = [d for d in drones if d.location.lower() == filters["location"].lower()]

        if not drones:
            return "No drones found matching the criteria."

        lines = [f"**Drone Fleet Inventory** ({len(drones)} drones)\n"]
        lines.append("| ID | Model | Capabilities | Status | Location | Assignment | Maint. Due |")
        lines.append("|------|-----------|----------------|-----------|------------|--------------|------------|")
        for d in drones:
            lines.append(
                f"| {d.drone_id} | {d.model} | {', '.join(d.capabilities)} | "
                f"{self._status_icon(d.status.value)} {d.status.value} | "
                f"{d.location} | {d.current_assignment or '–'} | {d.maintenance_due or '–'} |"
            )
        return "\n".join(lines)

    def _handle_query_drone(self, parsed: "ParsedInput") -> str:
        did = parsed.entities.get("drone_id")
        if not did:
            return "Please specify a drone ID (e.g., D001)."

        drone = self.store.get_drone(did)
        if not drone:
            return f"Drone not found. Available IDs: {', '.join(self.store.drones.keys())}"

        missions = self.store.get_drone_missions(drone.drone_id)
        mission_info = ""
        if missions:
            mission_info = "\n**Assigned Missions:**\n"
            for m in missions:
                mission_info += f"- {m.project_id} ({m.client}) | {m.start_date} to {m.end_date}\n"

        overdue = "YES" if drone.is_maintenance_overdue() else "No"

        return (
            f"**Drone Details: {drone.model}** ({drone.drone_id})\n\n"
            f"- **Capabilities:** {', '.join(drone.capabilities)}\n"
            f"- **Status:** {self._status_icon(drone.status.value)} {drone.status.value}\n"
            f"- **Location:** {drone.location}\n"
            f"- **Current Assignment:** {drone.current_assignment or 'None'}\n"
            f"- **Maintenance Due:** {drone.maintenance_due or 'N/A'}\n"
            f"- **Maintenance Overdue:** {overdue}\n"
            f"{mission_info}"
        )

    def _handle_drone_availability(self, parsed: "ParsedInput") -> str:
        drones = self.store.get_available_drones()
        filters = parsed.filters

        if filters.get("location"):
            drones = [d for d in drones if d.location.lower() == filters["location"].lower()]

        if not drones:
            return "No available drones found."

        lines = [f"**Available Drones** ({len(drones)} found)\n"]
        for d in drones:
            lines.append(
                f"- **{d.model}** ({d.drone_id}) | Capabilities: {', '.join(d.capabilities)} | "
                f"Location: {d.location}"
            )
        return "\n".join(lines)

    def _handle_update_drone_status(self, parsed: "ParsedInput") -> str:
        did = parsed.entities.get("drone_id")
        if not did:
            return "Please specify a drone ID (e.g., `Update drone D001 to Maintenance`)."

        new_status_str = parsed.entities.get("drone_status")
        if not new_status_str:
            return "Please specify the new status: `Available`, `Maintenance`, `Deployed`, or `Retired`."

        status_map = {
            "available": DroneStatus.AVAILABLE,
            "maintenance": DroneStatus.MAINTENANCE,
            "deployed": DroneStatus.DEPLOYED,
            "retired": DroneStatus.RETIRED,
        }
        new_status = status_map.get(new_status_str.lower().strip())
        if not new_status:
            return f"Invalid status: '{new_status_str}'. Use: Available, Maintenance, Deployed, Retired."

        success = self.store.update_drone_status(did, new_status)
        if success:
            drone = self.store.get_drone(did)
            return (
                f"**Status Updated**\n\n"
                f"Drone **{drone.model}** ({did}) is now **{new_status.value}**.\n\n"
                f"_This change will sync to Google Sheets automatically._"
            )
        return f"Failed to update. Drone {did} not found."

    def _handle_maintenance_check(self, parsed: "ParsedInput") -> str:
        overdue = self.store.get_maintenance_due_drones()
        if not overdue:
            return "**All clear!** No drones have overdue maintenance."

        lines = [f"**Maintenance Alert** ({len(overdue)} drones flagged)\n"]
        for d in overdue:
            lines.append(
                f"- **{d.model}** ({d.drone_id}) | Due: {d.maintenance_due} | "
                f"Status: {d.status.value} | Location: {d.location}"
            )
        lines.append("\n_Recommend scheduling maintenance immediately._")
        return "\n".join(lines)

    def _handle_list_missions(self, parsed: "ParsedInput") -> str:
        missions = self.store.get_all_missions()
        filters = parsed.filters

        if filters.get("location"):
            missions = [m for m in missions if m.location.lower() == filters["location"].lower()]

        if not missions:
            return "No missions found."

        lines = [f"**Mission Board** ({len(missions)} missions)\n"]
        lines.append("| ID | Client | Location | Skills | Priority | Dates | Pilot | Drone | Status |")
        lines.append("|--------|----------|------------|----------|----------|-------------|---------|---------|----------|")
        for m in missions:
            lines.append(
                f"| {m.project_id} | {m.client} | {m.location} | "
                f"{', '.join(m.required_skills)} | "
                f"{self._priority_icon(m.priority.value)} {m.priority.value} | "
                f"{m.start_date} to {m.end_date} | "
                f"{m.assigned_pilot or '–'} | {m.assigned_drone or '–'} | "
                f"{m.status.value} |"
            )
        return "\n".join(lines)

    def _handle_query_mission(self, parsed: "ParsedInput") -> str:
        mid = parsed.entities.get("mission_id")
        if not mid:
            return "Please specify a mission/project ID (e.g., PRJ001)."

        mission = self.store.get_mission(mid)
        if not mission:
            return f"Mission not found. Available: {', '.join(self.store.missions.keys())}"

        pilot_info = "Not assigned"
        if mission.assigned_pilot:
            pilot = self.store.get_pilot(mission.assigned_pilot)
            if pilot:
                pilot_info = f"{pilot.name} ({pilot.pilot_id})"

        drone_info = "Not assigned"
        if mission.assigned_drone:
            drone = self.store.get_drone(mission.assigned_drone)
            if drone:
                drone_info = f"{drone.model} ({drone.drone_id})"

        return (
            f"**Mission Details: {mission.project_id}**\n\n"
            f"- **Client:** {mission.client}\n"
            f"- **Location:** {mission.location}\n"
            f"- **Required Skills:** {', '.join(mission.required_skills)}\n"
            f"- **Required Certs:** {', '.join(mission.required_certs)}\n"
            f"- **Dates:** {mission.start_date} to {mission.end_date}\n"
            f"- **Priority:** {self._priority_icon(mission.priority.value)} {mission.priority.value}\n"
            f"- **Status:** {mission.status.value}\n"
            f"- **Assigned Pilot:** {pilot_info}\n"
            f"- **Assigned Drone:** {drone_info}\n"
        )

    def _handle_assign_pilot(self, parsed: "ParsedInput") -> str:
        pid = parsed.entities.get("pilot_id")
        mid = parsed.entities.get("mission_id")
        if not pid or not mid:
            return "Please specify both pilot and mission: `Assign pilot P001 to PRJ001`"

        # Validate first
        conflicts = self.conflict_detector.validate_assignment(mid, pilot_id=pid)
        critical = [c for c in conflicts if c.severity.value == "CRITICAL"]

        if critical:
            lines = [f"**Assignment Blocked — {len(critical)} critical conflict(s):**\n"]
            for c in critical:
                lines.append(f"- **{c.conflict_type.value}:** {c.description}")
                lines.append(f"  Recommendation: {c.recommendation}")
            lines.append("\n_Resolve conflicts before assigning, or use `urgent reassign`._")
            return "\n".join(lines)

        self.store.assign_mission(mid, pilot_id=pid)
        pilot = self.store.get_pilot(pid)
        pname = pilot.name if pilot else pid

        result = f"**Pilot Assigned**\n\nPilot **{pname}** ({pid}) assigned to mission **{mid}**."
        if conflicts:
            result += "\n\n**Warnings:**\n"
            for c in conflicts:
                result += f"- {c.description}\n"
        return result

    def _handle_assign_drone(self, parsed: "ParsedInput") -> str:
        did = parsed.entities.get("drone_id")
        mid = parsed.entities.get("mission_id")
        if not did or not mid:
            return "Please specify both drone and mission: `Assign drone D001 to PRJ001`"

        conflicts = self.conflict_detector.validate_assignment(mid, drone_id=did)
        critical = [c for c in conflicts if c.severity.value == "CRITICAL"]

        if critical:
            lines = [f"**Assignment Blocked — {len(critical)} critical conflict(s):**\n"]
            for c in critical:
                lines.append(f"- **{c.conflict_type.value}:** {c.description}")
            return "\n".join(lines)

        self.store.assign_mission(mid, drone_id=did)
        drone = self.store.get_drone(did)
        dname = f"{drone.model}" if drone else did

        result = f"**Drone Assigned**\n\nDrone **{dname}** ({did}) deployed to mission **{mid}**."
        if conflicts:
            result += "\n\n**Warnings:**\n"
            for c in conflicts:
                result += f"- {c.description}\n"
        return result

    def _handle_auto_assign(self, parsed: "ParsedInput") -> str:
        mid = parsed.entities.get("mission_id")
        if not mid:
            # Auto-detect: find highest priority unassigned mission
            unassigned = [
                m for m in self.store.get_all_missions()
                if not m.assigned_pilot or not m.assigned_drone
            ]
            if not unassigned:
                return "All missions are fully assigned!"
            unassigned.sort(
                key=lambda m: {"Urgent": 4, "High": 3, "Standard": 2, "Low": 1}.get(m.priority.value, 0),
                reverse=True,
            )
            mid = unassigned[0].project_id

        assignment = self.matcher.auto_assign(mid)
        if not assignment:
            return f"Could not find a suitable assignment for {mid}."

        mission = self.store.get_mission(mid)
        lines = [
            f"**Smart Assignment for {mid}** ({mission.client if mission else ''})\n",
            f"**Match Score:** {assignment.score:.0f}/100\n",
            f"**Recommended Assignment:**\n",
        ]

        if assignment.pilot_id:
            pilot = self.store.get_pilot(assignment.pilot_id)
            lines.append(f"- **Pilot:** {pilot.name if pilot else assignment.pilot_id} ({assignment.pilot_id})")
        if assignment.drone_id:
            drone = self.store.get_drone(assignment.drone_id)
            lines.append(f"- **Drone:** {drone.model if drone else assignment.drone_id} ({assignment.drone_id})")

        lines.append(f"\n**Scoring Breakdown:**\n```\n{assignment.reason}\n```")

        if assignment.conflicts:
            lines.append(f"\n**Conflicts ({len(assignment.conflicts)}):**")
            for c in assignment.conflicts:
                icon = "!!!" if c.severity.value == "CRITICAL" else "!"
                lines.append(f"- [{icon}] {c.description}")

        if assignment.is_clean:
            lines.append("\n_No conflicts detected. Ready to assign._")
            lines.append("Say `assign pilot {pid} to {mid}` and `assign drone {did} to {mid}` to confirm.")
        else:
            lines.append("\n_Review conflicts before confirming._")

        return "\n".join(lines)

    def _handle_unassign(self, parsed: "ParsedInput") -> str:
        mid = parsed.entities.get("mission_id")
        if not mid:
            return "Please specify the mission to unassign: `Unassign PRJ001`"

        mission = self.store.get_mission(mid)
        if not mission:
            return f"Mission {mid} not found."

        old_pilot = mission.assigned_pilot
        old_drone = mission.assigned_drone
        self.store.unassign_mission(mid)

        return (
            f"**Assignment Cleared**\n\n"
            f"Mission **{mid}** has been unassigned.\n"
            f"- Released pilot: {old_pilot or 'None'}\n"
            f"- Released drone: {old_drone or 'None'}"
        )

    def _handle_find_best_pilot(self, parsed: "ParsedInput") -> str:
        mid = parsed.entities.get("mission_id")
        if not mid:
            return "Please specify a mission: `Find best pilot for PRJ001`"

        candidates = self.matcher.find_best_pilots(mid)
        if not candidates:
            return f"No pilot candidates found for {mid}."

        mission = self.store.get_mission(mid)
        lines = [f"**Top Pilot Candidates for {mid}** ({mission.client if mission else ''})\n"]

        for i, c in enumerate(candidates, 1):
            medal = ["1st", "2nd", "3rd"][i - 1] if i <= 3 else f"{i}th"
            dq = " [DISQUALIFIED]" if c.disqualified else ""
            lines.append(f"**{medal}: {c.entity_name}** ({c.entity_id}) — Score: {c.score:.0f}{dq}")
            for r in c.reasons:
                lines.append(f"  + {r}")
            for w in c.warnings:
                lines.append(f"  ! {w}")
            lines.append("")

        return "\n".join(lines)

    def _handle_find_best_drone(self, parsed: "ParsedInput") -> str:
        mid = parsed.entities.get("mission_id")
        if not mid:
            return "Please specify a mission: `Find best drone for PRJ001`"

        candidates = self.matcher.find_best_drones(mid)
        if not candidates:
            return f"No drone candidates found for {mid}."

        lines = [f"**Top Drone Candidates for {mid}**\n"]
        for i, c in enumerate(candidates, 1):
            medal = ["1st", "2nd", "3rd"][i - 1] if i <= 3 else f"{i}th"
            dq = " [DISQUALIFIED]" if c.disqualified else ""
            lines.append(f"**{medal}: {c.entity_name}** — Score: {c.score:.0f}{dq}")
            for r in c.reasons:
                lines.append(f"  + {r}")
            for w in c.warnings:
                lines.append(f"  ! {w}")
            lines.append("")

        return "\n".join(lines)

    def _handle_conflict_scan(self, parsed: "ParsedInput") -> str:
        conflicts = self.conflict_detector.run_full_scan()

        if not conflicts:
            return "**All Clear!** No conflicts detected across all assignments."

        critical = [c for c in conflicts if c.severity.value == "CRITICAL"]
        warnings = [c for c in conflicts if c.severity.value == "WARNING"]

        lines = [
            f"**Conflict Scan Report**\n",
            f"Found **{len(conflicts)}** issue(s): "
            f"**{len(critical)}** critical, **{len(warnings)}** warnings\n",
        ]

        if critical:
            lines.append("**CRITICAL Issues:**\n")
            for c in critical:
                lines.append(f"- **{c.conflict_type.value}** | {c.description}")
                lines.append(f"  _Recommendation: {c.recommendation}_\n")

        if warnings:
            lines.append("**Warnings:**\n")
            for c in warnings:
                lines.append(f"- **{c.conflict_type.value}** | {c.description}")
                lines.append(f"  _Recommendation: {c.recommendation}_\n")

        return "\n".join(lines)

    def _handle_urgent_reassign(self, parsed: "ParsedInput") -> str:
        mid = parsed.entities.get("mission_id")
        plan = self.reassignment_engine.handle_urgent_reassignment(mid)

        lines = [f"**Urgent Reassignment Report**\n"]
        lines.append(f"**Target:** {plan.trigger_mission_id}")
        lines.append(f"**Reason:** {plan.reason}\n")

        if plan.steps:
            lines.append("**Steps:**\n")
            for i, step in enumerate(plan.steps, 1):
                lines.append(f"{i}. [{step.get('action', '?')}] {step.get('detail', '')}")
            lines.append("")

        if plan.success:
            lines.append("**Result: SUCCESS**\n")
            lines.append(plan.summary)
            if plan.displaced_missions:
                lines.append(
                    f"\n**Displaced missions** needing reassignment: "
                    f"{', '.join(plan.displaced_missions)}"
                )
            lines.append("\n_Type `execute reassignment` to apply changes, or review the plan first._")

            # Auto-execute for simplicity
            self.reassignment_engine.execute_plan(plan)
            lines.append("\n**Plan auto-executed.** Changes applied to data store.")
        else:
            lines.append("**Result: FAILED**\n")
            lines.append(plan.summary)

        return "\n".join(lines)

    def _handle_stats(self, parsed: "ParsedInput") -> str:
        stats = self.store.get_stats()
        return (
            f"**SKYLINK Operations Dashboard**\n\n"
            f"**Pilots:**\n"
            f"- Total: {stats['total_pilots']}\n"
            f"- Available: {stats['available_pilots']}\n"
            f"- Assigned: {stats['assigned_pilots']}\n"
            f"- On Leave: {stats['on_leave_pilots']}\n\n"
            f"**Drones:**\n"
            f"- Total: {stats['total_drones']}\n"
            f"- Available: {stats['available_drones']}\n"
            f"- Deployed: {stats['deployed_drones']}\n"
            f"- In Maintenance: {stats['maintenance_drones']}\n\n"
            f"**Missions:**\n"
            f"- Total: {stats['total_missions']}\n"
            f"- Planned: {stats['planned_missions']}\n"
            f"- Active: {stats['active_missions']}\n"
            f"- Urgent: {stats['urgent_missions']}\n"
        )

    def _handle_sync(self, parsed: "ParsedInput") -> str:
        return (
            "**Google Sheets Sync**\n\n"
            "To enable Google Sheets sync, configure these in the sidebar:\n"
            "1. Upload your Google Service Account JSON key\n"
            "2. Enter the Google Sheet ID (from the sheet URL)\n\n"
            "Once configured, all status updates (pilot & drone) will "
            "automatically sync back to Google Sheets.\n\n"
            "Use the **Sync Now** button in the sidebar to force a full sync."
        )

    def _handle_unknown(self, parsed: "ParsedInput") -> str:
        return (
            f"I didn't quite understand that. Here's what I picked up:\n\n"
            f"- **Input:** \"{parsed.raw_text}\"\n"
            f"- **Detected entities:** {parsed.entities if parsed.entities else 'None'}\n\n"
            f"Try rephrasing, or type `help` for available commands.\n\n"
            f"**Quick examples:**\n"
            f"- \"Show all pilots\"\n"
            f"- \"Available drones in Bangalore\"\n"
            f"- \"Auto assign PRJ001\"\n"
            f"- \"Scan for conflicts\"\n"
            f"- \"Urgent reassign PRJ002\""
        )

    # ── Helpers ───────────────────────────────────────────────────

    @staticmethod
    def _status_icon(status: str) -> str:
        icons = {
            "Available": "🟢",
            "Assigned": "🔵",
            "On Leave": "🟡",
            "Unavailable": "🔴",
            "Deployed": "🔵",
            "Maintenance": "🟠",
            "Retired": "⚫",
        }
        return icons.get(status, "⚪")

    @staticmethod
    def _priority_icon(priority: str) -> str:
        icons = {
            "Urgent": "🔴",
            "High": "🟠",
            "Standard": "🔵",
            "Low": "🟢",
        }
        return icons.get(priority, "⚪")
