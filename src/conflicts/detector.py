"""
Conflict Detection Engine — scans all assignments for scheduling conflicts,
skill mismatches, location mismatches, and equipment issues.

Uses a cascading detection approach:
  1. Scan existing assignments for conflicts
  2. Validate proposed new assignments
  3. Predict future conflicts from planned missions
"""

from __future__ import annotations

from datetime import date
from typing import List, Optional, TYPE_CHECKING

from src.data.models import (
    Conflict, ConflictSeverity, ConflictType,
    DroneStatus, MissionStatus, PilotStatus,
)

if TYPE_CHECKING:
    from src.data.store import DataStore
    from src.data.models import Mission, Pilot, Drone


class ConflictDetector:
    """Detects and reports all types of operational conflicts."""

    def __init__(self, store: "DataStore"):
        self.store = store

    def run_full_scan(self) -> List[Conflict]:
        """Run a comprehensive scan of all data for conflicts."""
        conflicts: List[Conflict] = []
        conflicts.extend(self._detect_pilot_double_bookings())
        conflicts.extend(self._detect_drone_double_bookings())
        conflicts.extend(self._detect_skill_mismatches())
        conflicts.extend(self._detect_cert_mismatches())
        conflicts.extend(self._detect_location_mismatches())
        conflicts.extend(self._detect_maintenance_conflicts())
        conflicts.extend(self._detect_status_conflicts())
        return conflicts

    def validate_assignment(
        self, mission_id: str, pilot_id: str = None, drone_id: str = None
    ) -> List[Conflict]:
        """Validate a proposed assignment before it's made."""
        conflicts: List[Conflict] = []
        mission = self.store.get_mission(mission_id)
        if not mission:
            return conflicts

        if pilot_id:
            pilot = self.store.get_pilot(pilot_id)
            if pilot:
                conflicts.extend(self._validate_pilot_for_mission(pilot, mission))

        if drone_id:
            drone = self.store.get_drone(drone_id)
            if drone:
                conflicts.extend(self._validate_drone_for_mission(drone, mission))

        if pilot_id and drone_id:
            pilot = self.store.get_pilot(pilot_id)
            drone = self.store.get_drone(drone_id)
            if pilot and drone:
                conflicts.extend(self._validate_pilot_drone_pair(pilot, drone, mission))

        return conflicts

    # ── Pilot double-booking ───────────────────────────────────

    def _detect_pilot_double_bookings(self) -> List[Conflict]:
        conflicts = []
        active_missions = [
            m for m in self.store.get_all_missions()
            if m.status in (MissionStatus.ACTIVE, MissionStatus.PLANNED) and m.assigned_pilot
        ]

        for i, m1 in enumerate(active_missions):
            for m2 in active_missions[i + 1:]:
                if m1.assigned_pilot == m2.assigned_pilot and m1.overlaps_with(m2):
                    pilot = self.store.get_pilot(m1.assigned_pilot)
                    pname = pilot.name if pilot else m1.assigned_pilot
                    conflicts.append(Conflict(
                        conflict_type=ConflictType.DOUBLE_BOOKING_PILOT,
                        severity=ConflictSeverity.CRITICAL,
                        entity_ids=[m1.assigned_pilot],
                        mission_id=f"{m1.project_id} & {m2.project_id}",
                        description=(
                            f"Pilot {pname} ({m1.assigned_pilot}) is assigned to "
                            f"both {m1.project_id} ({m1.start_date}–{m1.end_date}) "
                            f"and {m2.project_id} ({m2.start_date}–{m2.end_date}). "
                            f"These dates overlap."
                        ),
                        recommendation=(
                            f"Reassign one of the missions. Consider priority: "
                            f"{m1.project_id}={m1.priority.value}, "
                            f"{m2.project_id}={m2.priority.value}."
                        ),
                    ))
        return conflicts

    # ── Drone double-booking ───────────────────────────────────

    def _detect_drone_double_bookings(self) -> List[Conflict]:
        conflicts = []
        active_missions = [
            m for m in self.store.get_all_missions()
            if m.status in (MissionStatus.ACTIVE, MissionStatus.PLANNED) and m.assigned_drone
        ]

        for i, m1 in enumerate(active_missions):
            for m2 in active_missions[i + 1:]:
                if m1.assigned_drone == m2.assigned_drone and m1.overlaps_with(m2):
                    drone = self.store.get_drone(m1.assigned_drone)
                    dmodel = drone.model if drone else m1.assigned_drone
                    conflicts.append(Conflict(
                        conflict_type=ConflictType.DOUBLE_BOOKING_DRONE,
                        severity=ConflictSeverity.CRITICAL,
                        entity_ids=[m1.assigned_drone],
                        mission_id=f"{m1.project_id} & {m2.project_id}",
                        description=(
                            f"Drone {dmodel} ({m1.assigned_drone}) is assigned to "
                            f"both {m1.project_id} and {m2.project_id} with overlapping dates."
                        ),
                        recommendation=f"Deploy an alternative drone for the lower-priority mission.",
                    ))
        return conflicts

    # ── Skill mismatches ───────────────────────────────────────

    def _detect_skill_mismatches(self) -> List[Conflict]:
        conflicts = []
        for m in self.store.get_all_missions():
            if not m.assigned_pilot or m.status == MissionStatus.COMPLETED:
                continue
            pilot = self.store.get_pilot(m.assigned_pilot)
            if not pilot:
                continue
            missing = [s for s in m.required_skills if not pilot.has_skill(s)]
            if missing:
                conflicts.append(Conflict(
                    conflict_type=ConflictType.SKILL_MISMATCH,
                    severity=ConflictSeverity.CRITICAL,
                    entity_ids=[pilot.pilot_id],
                    mission_id=m.project_id,
                    description=(
                        f"Pilot {pilot.name} lacks required skill(s): {', '.join(missing)} "
                        f"for mission {m.project_id}."
                    ),
                    recommendation=f"Assign a pilot with {', '.join(missing)} skills.",
                ))
        return conflicts

    # ── Certification mismatches ───────────────────────────────

    def _detect_cert_mismatches(self) -> List[Conflict]:
        conflicts = []
        for m in self.store.get_all_missions():
            if not m.assigned_pilot or m.status == MissionStatus.COMPLETED:
                continue
            pilot = self.store.get_pilot(m.assigned_pilot)
            if not pilot:
                continue
            missing = [c for c in m.required_certs if not pilot.has_certification(c)]
            if missing:
                conflicts.append(Conflict(
                    conflict_type=ConflictType.CERT_MISMATCH,
                    severity=ConflictSeverity.CRITICAL,
                    entity_ids=[pilot.pilot_id],
                    mission_id=m.project_id,
                    description=(
                        f"Pilot {pilot.name} lacks required certification(s): "
                        f"{', '.join(missing)} for mission {m.project_id}."
                    ),
                    recommendation=f"Assign a pilot with {', '.join(missing)} certification(s).",
                ))
        return conflicts

    # ── Location mismatches ────────────────────────────────────

    def _detect_location_mismatches(self) -> List[Conflict]:
        conflicts = []
        for m in self.store.get_all_missions():
            if m.status == MissionStatus.COMPLETED:
                continue

            # Pilot-mission location
            if m.assigned_pilot:
                pilot = self.store.get_pilot(m.assigned_pilot)
                if pilot and pilot.location.lower() != m.location.lower():
                    conflicts.append(Conflict(
                        conflict_type=ConflictType.LOCATION_MISMATCH_PILOT,
                        severity=ConflictSeverity.WARNING,
                        entity_ids=[pilot.pilot_id],
                        mission_id=m.project_id,
                        description=(
                            f"Pilot {pilot.name} is in {pilot.location} but mission "
                            f"{m.project_id} is in {m.location}."
                        ),
                        recommendation=f"Arrange travel or assign a local pilot.",
                    ))

            # Drone-mission location
            if m.assigned_drone:
                drone = self.store.get_drone(m.assigned_drone)
                if drone and drone.location.lower() != m.location.lower():
                    conflicts.append(Conflict(
                        conflict_type=ConflictType.LOCATION_MISMATCH_DRONE,
                        severity=ConflictSeverity.WARNING,
                        entity_ids=[drone.drone_id],
                        mission_id=m.project_id,
                        description=(
                            f"Drone {drone.model} ({drone.drone_id}) is in {drone.location} "
                            f"but mission {m.project_id} is in {m.location}."
                        ),
                        recommendation=f"Ship drone or use a local one.",
                    ))

            # Pilot-drone location
            if m.assigned_pilot and m.assigned_drone:
                pilot = self.store.get_pilot(m.assigned_pilot)
                drone = self.store.get_drone(m.assigned_drone)
                if pilot and drone and pilot.location.lower() != drone.location.lower():
                    conflicts.append(Conflict(
                        conflict_type=ConflictType.LOCATION_MISMATCH_PAIR,
                        severity=ConflictSeverity.WARNING,
                        entity_ids=[pilot.pilot_id, drone.drone_id],
                        mission_id=m.project_id,
                        description=(
                            f"Pilot {pilot.name} ({pilot.location}) and Drone "
                            f"{drone.model} ({drone.location}) are in different locations "
                            f"for mission {m.project_id}."
                        ),
                        recommendation=f"Co-locate pilot and drone before mission start.",
                    ))
        return conflicts

    # ── Maintenance conflicts ──────────────────────────────────

    def _detect_maintenance_conflicts(self) -> List[Conflict]:
        conflicts = []
        for m in self.store.get_all_missions():
            if not m.assigned_drone or m.status == MissionStatus.COMPLETED:
                continue
            drone = self.store.get_drone(m.assigned_drone)
            if not drone:
                continue
            if drone.status == DroneStatus.MAINTENANCE:
                conflicts.append(Conflict(
                    conflict_type=ConflictType.DRONE_IN_MAINTENANCE,
                    severity=ConflictSeverity.CRITICAL,
                    entity_ids=[drone.drone_id],
                    mission_id=m.project_id,
                    description=(
                        f"Drone {drone.model} ({drone.drone_id}) is currently in "
                        f"maintenance but assigned to mission {m.project_id}."
                    ),
                    recommendation=f"Assign an available drone or wait for maintenance completion.",
                ))
            elif drone.maintenance_due and drone.maintenance_due <= m.end_date:
                conflicts.append(Conflict(
                    conflict_type=ConflictType.DRONE_IN_MAINTENANCE,
                    severity=ConflictSeverity.WARNING,
                    entity_ids=[drone.drone_id],
                    mission_id=m.project_id,
                    description=(
                        f"Drone {drone.model} ({drone.drone_id}) has maintenance due "
                        f"on {drone.maintenance_due} which falls before mission "
                        f"{m.project_id} ends on {m.end_date}."
                    ),
                    recommendation=f"Schedule maintenance after mission or use alternate drone.",
                ))
        return conflicts

    # ── Status conflicts ───────────────────────────────────────

    def _detect_status_conflicts(self) -> List[Conflict]:
        conflicts = []
        for m in self.store.get_all_missions():
            if not m.assigned_pilot or m.status == MissionStatus.COMPLETED:
                continue
            pilot = self.store.get_pilot(m.assigned_pilot)
            if not pilot:
                continue
            if pilot.status == PilotStatus.ON_LEAVE:
                conflicts.append(Conflict(
                    conflict_type=ConflictType.PILOT_ON_LEAVE,
                    severity=ConflictSeverity.CRITICAL,
                    entity_ids=[pilot.pilot_id],
                    mission_id=m.project_id,
                    description=(
                        f"Pilot {pilot.name} is on leave but assigned to "
                        f"mission {m.project_id}."
                    ),
                    recommendation=(
                        f"Reassign mission or wait until pilot returns "
                        f"(available from {pilot.available_from})."
                    ),
                ))
            elif pilot.status == PilotStatus.UNAVAILABLE:
                conflicts.append(Conflict(
                    conflict_type=ConflictType.PILOT_UNAVAILABLE,
                    severity=ConflictSeverity.CRITICAL,
                    entity_ids=[pilot.pilot_id],
                    mission_id=m.project_id,
                    description=(
                        f"Pilot {pilot.name} is unavailable but assigned to "
                        f"mission {m.project_id}."
                    ),
                    recommendation=f"Reassign mission to an available pilot.",
                ))
        return conflicts

    # ── Single-assignment validation ───────────────────────────

    def _validate_pilot_for_mission(self, pilot: "Pilot", mission: "Mission") -> List[Conflict]:
        conflicts = []

        # Status checks
        if pilot.status == PilotStatus.ON_LEAVE:
            conflicts.append(Conflict(
                conflict_type=ConflictType.PILOT_ON_LEAVE,
                severity=ConflictSeverity.CRITICAL,
                entity_ids=[pilot.pilot_id],
                mission_id=mission.project_id,
                description=f"Pilot {pilot.name} is currently on leave.",
                recommendation=f"Available from: {pilot.available_from}.",
            ))
        elif pilot.status == PilotStatus.UNAVAILABLE:
            conflicts.append(Conflict(
                conflict_type=ConflictType.PILOT_UNAVAILABLE,
                severity=ConflictSeverity.CRITICAL,
                entity_ids=[pilot.pilot_id],
                mission_id=mission.project_id,
                description=f"Pilot {pilot.name} is marked unavailable.",
                recommendation="Choose another pilot.",
            ))

        # Skill check
        missing_skills = [s for s in mission.required_skills if not pilot.has_skill(s)]
        if missing_skills:
            conflicts.append(Conflict(
                conflict_type=ConflictType.SKILL_MISMATCH,
                severity=ConflictSeverity.CRITICAL,
                entity_ids=[pilot.pilot_id],
                mission_id=mission.project_id,
                description=f"Pilot {pilot.name} lacks skills: {', '.join(missing_skills)}.",
                recommendation=f"Assign a pilot with {', '.join(missing_skills)}.",
            ))

        # Cert check
        missing_certs = [c for c in mission.required_certs if not pilot.has_certification(c)]
        if missing_certs:
            conflicts.append(Conflict(
                conflict_type=ConflictType.CERT_MISMATCH,
                severity=ConflictSeverity.CRITICAL,
                entity_ids=[pilot.pilot_id],
                mission_id=mission.project_id,
                description=f"Pilot {pilot.name} lacks certs: {', '.join(missing_certs)}.",
                recommendation=f"Assign a pilot with {', '.join(missing_certs)}.",
            ))

        # Location check
        if pilot.location.lower() != mission.location.lower():
            conflicts.append(Conflict(
                conflict_type=ConflictType.LOCATION_MISMATCH_PILOT,
                severity=ConflictSeverity.WARNING,
                entity_ids=[pilot.pilot_id],
                mission_id=mission.project_id,
                description=f"Pilot {pilot.name} is in {pilot.location}, mission is in {mission.location}.",
                recommendation="Arrange travel or pick a local pilot.",
            ))

        # Double-booking check
        pilot_missions = self.store.get_pilot_missions(pilot.pilot_id)
        for pm in pilot_missions:
            if pm.project_id != mission.project_id and pm.status in (
                MissionStatus.ACTIVE, MissionStatus.PLANNED
            ) and pm.overlaps_with(mission):
                conflicts.append(Conflict(
                    conflict_type=ConflictType.DOUBLE_BOOKING_PILOT,
                    severity=ConflictSeverity.CRITICAL,
                    entity_ids=[pilot.pilot_id],
                    mission_id=f"{mission.project_id} & {pm.project_id}",
                    description=(
                        f"Pilot {pilot.name} is already assigned to {pm.project_id} "
                        f"({pm.start_date}–{pm.end_date}) which overlaps."
                    ),
                    recommendation=f"Reassign {pm.project_id} or choose another pilot.",
                ))

        return conflicts

    def _validate_drone_for_mission(self, drone: "Drone", mission: "Mission") -> List[Conflict]:
        conflicts = []

        if drone.status == DroneStatus.MAINTENANCE:
            conflicts.append(Conflict(
                conflict_type=ConflictType.DRONE_IN_MAINTENANCE,
                severity=ConflictSeverity.CRITICAL,
                entity_ids=[drone.drone_id],
                mission_id=mission.project_id,
                description=f"Drone {drone.model} ({drone.drone_id}) is in maintenance.",
                recommendation="Use another drone or wait for maintenance completion.",
            ))

        if drone.location.lower() != mission.location.lower():
            conflicts.append(Conflict(
                conflict_type=ConflictType.LOCATION_MISMATCH_DRONE,
                severity=ConflictSeverity.WARNING,
                entity_ids=[drone.drone_id],
                mission_id=mission.project_id,
                description=f"Drone is in {drone.location}, mission is in {mission.location}.",
                recommendation="Ship drone or use a local one.",
            ))

        # Double-booking
        drone_missions = self.store.get_drone_missions(drone.drone_id)
        for dm in drone_missions:
            if dm.project_id != mission.project_id and dm.status in (
                MissionStatus.ACTIVE, MissionStatus.PLANNED
            ) and dm.overlaps_with(mission):
                conflicts.append(Conflict(
                    conflict_type=ConflictType.DOUBLE_BOOKING_DRONE,
                    severity=ConflictSeverity.CRITICAL,
                    entity_ids=[drone.drone_id],
                    mission_id=f"{mission.project_id} & {dm.project_id}",
                    description=(
                        f"Drone {drone.model} is already assigned to {dm.project_id} "
                        f"({dm.start_date}–{dm.end_date}) which overlaps."
                    ),
                    recommendation="Deploy alternate drone.",
                ))

        return conflicts

    def _validate_pilot_drone_pair(
        self, pilot: "Pilot", drone: "Drone", mission: "Mission"
    ) -> List[Conflict]:
        conflicts = []
        if pilot.location.lower() != drone.location.lower():
            conflicts.append(Conflict(
                conflict_type=ConflictType.LOCATION_MISMATCH_PAIR,
                severity=ConflictSeverity.WARNING,
                entity_ids=[pilot.pilot_id, drone.drone_id],
                mission_id=mission.project_id,
                description=(
                    f"Pilot {pilot.name} ({pilot.location}) and Drone "
                    f"{drone.model} ({drone.location}) are in different locations."
                ),
                recommendation="Co-locate before mission start.",
            ))
        return conflicts
