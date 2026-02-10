"""
In-memory data store — single source of truth for all operational data.
Thread-safe singleton that loads from CSV and syncs to Google Sheets.
"""

from __future__ import annotations

import threading
from datetime import date
from typing import Dict, List, Optional, Callable

from src.data.models import (
    Drone, DroneStatus, Mission, MissionPriority, MissionStatus,
    Pilot, PilotStatus, Assignment,
)
from src.data.loader import load_pilots, load_drones, load_missions


class DataStore:
    """
    Centralized data store holding pilots, drones, missions, and active assignments.
    Provides query/filter methods and mutation methods with optional sync callbacks.
    """

    _instance: Optional["DataStore"] = None
    _lock = threading.Lock()

    def __new__(cls) -> "DataStore":
        with cls._lock:
            if cls._instance is None:
                cls._instance = super().__new__(cls)
                cls._instance._initialized = False
            return cls._instance

    def initialize(self):
        if self._initialized:
            return
        self.pilots: Dict[str, Pilot] = {}
        self.drones: Dict[str, Drone] = {}
        self.missions: Dict[str, Mission] = {}
        self.assignments: List[Assignment] = []
        self._sync_callbacks: List[Callable] = []
        self._load_from_csv()
        self._initialized = True

    def _load_from_csv(self):
        for p in load_pilots():
            self.pilots[p.pilot_id] = p
        for d in load_drones():
            self.drones[d.drone_id] = d
        for m in load_missions():
            self.missions[m.project_id] = m

    def reload(self):
        """Force reload all data from CSV."""
        self.pilots.clear()
        self.drones.clear()
        self.missions.clear()
        self.assignments.clear()
        self._load_from_csv()

    def register_sync_callback(self, callback: Callable):
        self._sync_callbacks.append(callback)

    def _notify_sync(self, entity_type: str, entity_id: str):
        for cb in self._sync_callbacks:
            try:
                cb(entity_type, entity_id, self)
            except Exception:
                pass

    # ── Pilot queries ──────────────────────────────────────────

    def get_pilot(self, pilot_id: str) -> Optional[Pilot]:
        return self.pilots.get(pilot_id)

    def find_pilot_by_name(self, name: str) -> Optional[Pilot]:
        name_lower = name.strip().lower()
        for p in self.pilots.values():
            if p.name.lower() == name_lower:
                return p
        return None

    def get_all_pilots(self) -> List[Pilot]:
        return list(self.pilots.values())

    def query_pilots(
        self,
        skill: str = None,
        certification: str = None,
        location: str = None,
        status: PilotStatus = None,
        available_before: date = None,
    ) -> List[Pilot]:
        results = list(self.pilots.values())

        if skill:
            results = [p for p in results if p.has_skill(skill)]
        if certification:
            results = [p for p in results if p.has_certification(certification)]
        if location:
            loc = location.strip().lower()
            results = [p for p in results if p.location.lower() == loc]
        if status:
            results = [p for p in results if p.status == status]
        if available_before:
            results = [
                p for p in results
                if p.available_from and p.available_from <= available_before
            ]
        return results

    def get_available_pilots(self) -> List[Pilot]:
        return self.query_pilots(status=PilotStatus.AVAILABLE)

    def update_pilot_status(self, pilot_id: str, new_status: PilotStatus, assignment: str = None) -> bool:
        pilot = self.pilots.get(pilot_id)
        if not pilot:
            return False
        pilot.status = new_status
        if assignment is not None:
            pilot.current_assignment = assignment if assignment != "–" else None
        if new_status == PilotStatus.AVAILABLE:
            pilot.current_assignment = None
        self._notify_sync("pilot", pilot_id)
        return True

    # ── Drone queries ──────────────────────────────────────────

    def get_drone(self, drone_id: str) -> Optional[Drone]:
        return self.drones.get(drone_id)

    def get_all_drones(self) -> List[Drone]:
        return list(self.drones.values())

    def query_drones(
        self,
        capability: str = None,
        location: str = None,
        status: DroneStatus = None,
    ) -> List[Drone]:
        results = list(self.drones.values())
        if capability:
            results = [d for d in results if d.has_capability(capability)]
        if location:
            loc = location.strip().lower()
            results = [d for d in results if d.location.lower() == loc]
        if status:
            results = [d for d in results if d.status == status]
        return results

    def get_available_drones(self) -> List[Drone]:
        return self.query_drones(status=DroneStatus.AVAILABLE)

    def get_maintenance_due_drones(self) -> List[Drone]:
        today = date.today()
        return [d for d in self.drones.values() if d.maintenance_due and d.maintenance_due <= today]

    def update_drone_status(self, drone_id: str, new_status: DroneStatus, assignment: str = None) -> bool:
        drone = self.drones.get(drone_id)
        if not drone:
            return False
        drone.status = new_status
        if assignment is not None:
            drone.current_assignment = assignment if assignment != "–" else None
        if new_status in (DroneStatus.AVAILABLE, DroneStatus.MAINTENANCE):
            drone.current_assignment = None
        self._notify_sync("drone", drone_id)
        return True

    # ── Mission queries ────────────────────────────────────────

    def get_mission(self, project_id: str) -> Optional[Mission]:
        return self.missions.get(project_id)

    def get_all_missions(self) -> List[Mission]:
        return list(self.missions.values())

    def query_missions(
        self,
        location: str = None,
        priority: MissionPriority = None,
        status: MissionStatus = None,
        assigned_pilot: str = None,
        assigned_drone: str = None,
    ) -> List[Mission]:
        results = list(self.missions.values())
        if location:
            loc = location.strip().lower()
            results = [m for m in results if m.location.lower() == loc]
        if priority:
            results = [m for m in results if m.priority == priority]
        if status:
            results = [m for m in results if m.status == status]
        if assigned_pilot:
            results = [m for m in results if m.assigned_pilot == assigned_pilot]
        if assigned_drone:
            results = [m for m in results if m.assigned_drone == assigned_drone]
        return results

    def get_pilot_missions(self, pilot_id: str) -> List[Mission]:
        return [m for m in self.missions.values() if m.assigned_pilot == pilot_id]

    def get_drone_missions(self, drone_id: str) -> List[Mission]:
        return [m for m in self.missions.values() if m.assigned_drone == drone_id]

    def assign_mission(self, project_id: str, pilot_id: str = None, drone_id: str = None) -> bool:
        mission = self.missions.get(project_id)
        if not mission:
            return False

        if pilot_id:
            mission.assigned_pilot = pilot_id
            pilot = self.pilots.get(pilot_id)
            if pilot:
                pilot.status = PilotStatus.ASSIGNED
                pilot.current_assignment = project_id
                self._notify_sync("pilot", pilot_id)

        if drone_id:
            mission.assigned_drone = drone_id
            drone = self.drones.get(drone_id)
            if drone:
                drone.status = DroneStatus.DEPLOYED
                drone.current_assignment = project_id
                self._notify_sync("drone", drone_id)

        mission.status = MissionStatus.ACTIVE
        return True

    def unassign_mission(self, project_id: str) -> bool:
        mission = self.missions.get(project_id)
        if not mission:
            return False

        if mission.assigned_pilot:
            pid = mission.assigned_pilot
            pilot = self.pilots.get(pid)
            if pilot:
                # Only free pilot if they have no other active missions
                other_missions = [
                    m for m in self.missions.values()
                    if m.assigned_pilot == pid and m.project_id != project_id
                    and m.status in (MissionStatus.ACTIVE, MissionStatus.PLANNED)
                ]
                if not other_missions:
                    pilot.status = PilotStatus.AVAILABLE
                    pilot.current_assignment = None
                    self._notify_sync("pilot", pid)
            mission.assigned_pilot = None

        if mission.assigned_drone:
            did = mission.assigned_drone
            drone = self.drones.get(did)
            if drone:
                other_missions = [
                    m for m in self.missions.values()
                    if m.assigned_drone == did and m.project_id != project_id
                    and m.status in (MissionStatus.ACTIVE, MissionStatus.PLANNED)
                ]
                if not other_missions:
                    drone.status = DroneStatus.AVAILABLE
                    drone.current_assignment = None
                    self._notify_sync("drone", did)
            mission.assigned_drone = None

        mission.status = MissionStatus.PLANNED
        return True

    # ── Stats ──────────────────────────────────────────────────

    def get_stats(self) -> dict:
        return {
            "total_pilots": len(self.pilots),
            "available_pilots": len([p for p in self.pilots.values() if p.is_available()]),
            "assigned_pilots": len([p for p in self.pilots.values() if p.status == PilotStatus.ASSIGNED]),
            "on_leave_pilots": len([p for p in self.pilots.values() if p.status == PilotStatus.ON_LEAVE]),
            "total_drones": len(self.drones),
            "available_drones": len([d for d in self.drones.values() if d.is_available()]),
            "deployed_drones": len([d for d in self.drones.values() if d.status == DroneStatus.DEPLOYED]),
            "maintenance_drones": len([d for d in self.drones.values() if d.status == DroneStatus.MAINTENANCE]),
            "total_missions": len(self.missions),
            "planned_missions": len([m for m in self.missions.values() if m.status == MissionStatus.PLANNED]),
            "active_missions": len([m for m in self.missions.values() if m.status == MissionStatus.ACTIVE]),
            "urgent_missions": len([m for m in self.missions.values() if m.priority == MissionPriority.URGENT]),
        }
