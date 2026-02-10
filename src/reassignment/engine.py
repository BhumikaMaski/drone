"""
Urgent Reassignment Engine — handles priority-based preemptive reassignment.

Interpretation of "urgent reassignment":
  When an urgent mission arrives (or a currently assigned pilot/drone becomes
  unavailable), the engine:
    1. Identifies the highest-priority unassigned mission
    2. Finds the best available resources
    3. If no resources are free, considers preempting lower-priority missions
    4. Builds a cascading reassignment plan that minimizes disruption
    5. Reports the full chain of changes needed

This is a constraint-satisfaction approach with priority-weighted preemption.
"""

from __future__ import annotations

from typing import List, Optional, TYPE_CHECKING

from src.data.models import (
    Assignment, MissionPriority, MissionStatus, PilotStatus,
    DroneStatus, ReassignmentPlan,
)
from src.matching.matcher import MatchingEngine

if TYPE_CHECKING:
    from src.data.store import DataStore


PRIORITY_RANK = {
    MissionPriority.URGENT: 4,
    MissionPriority.HIGH: 3,
    MissionPriority.STANDARD: 2,
    MissionPriority.LOW: 1,
}


class ReassignmentEngine:
    """Handles urgent reassignments with minimum disruption."""

    def __init__(self, store: "DataStore"):
        self.store = store
        self.matcher = MatchingEngine(store)

    def handle_urgent_reassignment(
        self, mission_id: str = None
    ) -> ReassignmentPlan:
        """
        Execute urgent reassignment.
        If mission_id is given, prioritize that specific mission.
        Otherwise, find the highest-priority unassigned mission.
        """
        plan = ReassignmentPlan(
            trigger_mission_id=mission_id or "AUTO",
            reason="Urgent reassignment requested",
        )

        # Determine target mission
        if mission_id:
            target = self.store.get_mission(mission_id)
            if not target:
                plan.summary = f"Mission {mission_id} not found."
                return plan
        else:
            # Find highest-priority unassigned mission
            unassigned = [
                m for m in self.store.get_all_missions()
                if m.status == MissionStatus.PLANNED
                and (not m.assigned_pilot or not m.assigned_drone)
            ]
            if not unassigned:
                plan.summary = "No unassigned missions found. All missions are staffed."
                plan.success = True
                return plan

            unassigned.sort(
                key=lambda m: PRIORITY_RANK.get(m.priority, 0), reverse=True
            )
            target = unassigned[0]
            plan.trigger_mission_id = target.project_id

        plan.reason = (
            f"Urgent reassignment for mission {target.project_id} "
            f"({target.client}, {target.priority.value} priority)"
        )

        # Step 1: Try to assign from available pool
        auto = self.matcher.auto_assign(target.project_id)
        if auto and auto.is_clean and auto.pilot_id and auto.drone_id:
            plan.steps.append({
                "action": "ASSIGN",
                "mission": target.project_id,
                "pilot": auto.pilot_id,
                "drone": auto.drone_id,
                "detail": f"Direct assignment from available pool (score: {auto.score:.0f})",
            })
            plan.new_assignments.append(auto)
            plan.success = True
            plan.summary = (
                f"Successfully assigned {auto.pilot_id} + {auto.drone_id} "
                f"to {target.project_id} from available pool."
            )
            return plan

        # Step 2: Preemptive reassignment — take from lower-priority missions
        plan.steps.append({
            "action": "SCAN",
            "detail": "No clean assignment from available pool. Attempting preemption.",
        })

        # Find missions we can preempt (lower priority, active/planned)
        preemptable = [
            m for m in self.store.get_all_missions()
            if m.project_id != target.project_id
            and m.status in (MissionStatus.ACTIVE, MissionStatus.PLANNED)
            and PRIORITY_RANK.get(m.priority, 0) < PRIORITY_RANK.get(target.priority, 0)
            and (m.assigned_pilot or m.assigned_drone)
        ]
        preemptable.sort(key=lambda m: PRIORITY_RANK.get(m.priority, 0))

        best_pilot_id = None
        best_drone_id = None
        preempted_missions = []

        # Try to find pilot
        if not best_pilot_id:
            # Check available pilots first
            pilot_candidates = self.matcher.find_best_pilots(target.project_id)
            available = [c for c in pilot_candidates if not c.disqualified]
            if available:
                best_pilot_id = available[0].entity_id
                plan.steps.append({
                    "action": "FOUND_PILOT",
                    "pilot": best_pilot_id,
                    "detail": f"Found available pilot: {available[0].entity_name}",
                })
            else:
                # Preempt from lower priority
                for pm in preemptable:
                    if pm.assigned_pilot:
                        pilot = self.store.get_pilot(pm.assigned_pilot)
                        if pilot and self._pilot_fits_mission(pilot, target):
                            best_pilot_id = pilot.pilot_id
                            preempted_missions.append(pm.project_id)
                            plan.steps.append({
                                "action": "PREEMPT_PILOT",
                                "pilot": pilot.pilot_id,
                                "from_mission": pm.project_id,
                                "detail": (
                                    f"Preempting {pilot.name} from {pm.project_id} "
                                    f"({pm.priority.value}) for {target.project_id} "
                                    f"({target.priority.value})"
                                ),
                            })
                            break

        # Try to find drone
        if not best_drone_id:
            drone_candidates = self.matcher.find_best_drones(target.project_id)
            available_d = [c for c in drone_candidates if not c.disqualified]
            if available_d:
                best_drone_id = available_d[0].entity_id
                plan.steps.append({
                    "action": "FOUND_DRONE",
                    "drone": best_drone_id,
                    "detail": f"Found available drone: {available_d[0].entity_name}",
                })
            else:
                for pm in preemptable:
                    if pm.assigned_drone and pm.project_id not in preempted_missions:
                        drone = self.store.get_drone(pm.assigned_drone)
                        if drone and drone.status != DroneStatus.MAINTENANCE:
                            best_drone_id = drone.drone_id
                            if pm.project_id not in preempted_missions:
                                preempted_missions.append(pm.project_id)
                            plan.steps.append({
                                "action": "PREEMPT_DRONE",
                                "drone": drone.drone_id,
                                "from_mission": pm.project_id,
                                "detail": (
                                    f"Preempting {drone.model} from {pm.project_id} "
                                    f"for {target.project_id}"
                                ),
                            })
                            break

        if best_pilot_id and best_drone_id:
            plan.new_assignments.append(Assignment(
                mission_id=target.project_id,
                pilot_id=best_pilot_id,
                drone_id=best_drone_id,
                reason="Urgent reassignment",
            ))
            plan.displaced_missions = preempted_missions
            plan.success = True

            summary_parts = [
                f"Reassignment plan for {target.project_id}:",
                f"  Assign pilot {best_pilot_id} + drone {best_drone_id}",
            ]
            if preempted_missions:
                summary_parts.append(
                    f"  Preempted from: {', '.join(preempted_missions)}"
                )
                summary_parts.append(
                    "  Note: Preempted missions need new assignments."
                )
            plan.summary = "\n".join(summary_parts)
        else:
            plan.success = False
            missing = []
            if not best_pilot_id:
                missing.append("pilot")
            if not best_drone_id:
                missing.append("drone")
            plan.summary = (
                f"Unable to fulfill urgent reassignment for {target.project_id}. "
                f"No suitable {' or '.join(missing)} found, even with preemption."
            )

        return plan

    def execute_plan(self, plan: ReassignmentPlan) -> bool:
        """Execute a reassignment plan — makes the actual data changes."""
        if not plan.success:
            return False

        # Unassign displaced missions
        for mid in plan.displaced_missions:
            self.store.unassign_mission(mid)

        # Make new assignments
        for assignment in plan.new_assignments:
            self.store.assign_mission(
                assignment.mission_id,
                pilot_id=assignment.pilot_id,
                drone_id=assignment.drone_id,
            )

        return True

    def _pilot_fits_mission(self, pilot, mission) -> bool:
        """Quick check if a pilot meets basic mission requirements."""
        for skill in mission.required_skills:
            if not pilot.has_skill(skill):
                return False
        for cert in mission.required_certs:
            if not pilot.has_certification(cert):
                return False
        return True
