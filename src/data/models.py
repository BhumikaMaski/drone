"""
Data models for the Drone Operations Coordinator.
Uses dataclasses for clean, typed data structures.
"""

from __future__ import annotations
from dataclasses import dataclass, field
from datetime import date, datetime
from enum import Enum
from typing import List, Optional


class PilotStatus(str, Enum):
    AVAILABLE = "Available"
    ASSIGNED = "Assigned"
    ON_LEAVE = "On Leave"
    UNAVAILABLE = "Unavailable"


class DroneStatus(str, Enum):
    AVAILABLE = "Available"
    DEPLOYED = "Deployed"
    MAINTENANCE = "Maintenance"
    RETIRED = "Retired"


class MissionPriority(str, Enum):
    URGENT = "Urgent"
    HIGH = "High"
    STANDARD = "Standard"
    LOW = "Low"


class MissionStatus(str, Enum):
    PLANNED = "Planned"
    ACTIVE = "Active"
    COMPLETED = "Completed"
    CANCELLED = "Cancelled"


class ConflictType(str, Enum):
    DOUBLE_BOOKING_PILOT = "Double-Booking (Pilot)"
    DOUBLE_BOOKING_DRONE = "Double-Booking (Drone)"
    SKILL_MISMATCH = "Skill Mismatch"
    CERT_MISMATCH = "Certification Mismatch"
    LOCATION_MISMATCH_PILOT = "Location Mismatch (Pilot-Mission)"
    LOCATION_MISMATCH_DRONE = "Location Mismatch (Drone-Mission)"
    LOCATION_MISMATCH_PAIR = "Location Mismatch (Pilot-Drone)"
    DRONE_IN_MAINTENANCE = "Drone In Maintenance"
    PILOT_ON_LEAVE = "Pilot On Leave"
    PILOT_UNAVAILABLE = "Pilot Unavailable"


class ConflictSeverity(str, Enum):
    CRITICAL = "CRITICAL"
    WARNING = "WARNING"
    INFO = "INFO"


@dataclass
class Pilot:
    pilot_id: str
    name: str
    skills: List[str]
    certifications: List[str]
    location: str
    status: PilotStatus
    current_assignment: Optional[str]
    available_from: Optional[date]

    def has_skill(self, skill: str) -> bool:
        return any(s.strip().lower() == skill.strip().lower() for s in self.skills)

    def has_certification(self, cert: str) -> bool:
        return any(c.strip().lower() == cert.strip().lower() for c in self.certifications)

    def is_available(self) -> bool:
        return self.status == PilotStatus.AVAILABLE

    def to_dict(self) -> dict:
        return {
            "pilot_id": self.pilot_id,
            "name": self.name,
            "skills": ", ".join(self.skills),
            "certifications": ", ".join(self.certifications),
            "location": self.location,
            "status": self.status.value,
            "current_assignment": self.current_assignment or "–",
            "available_from": self.available_from.isoformat() if self.available_from else "–",
        }


@dataclass
class Drone:
    drone_id: str
    model: str
    capabilities: List[str]
    status: DroneStatus
    location: str
    current_assignment: Optional[str]
    maintenance_due: Optional[date]

    def has_capability(self, cap: str) -> bool:
        return any(c.strip().lower() == cap.strip().lower() for c in self.capabilities)

    def is_available(self) -> bool:
        return self.status == DroneStatus.AVAILABLE

    def is_maintenance_overdue(self) -> bool:
        if self.maintenance_due:
            return self.maintenance_due <= date.today()
        return False

    def to_dict(self) -> dict:
        return {
            "drone_id": self.drone_id,
            "model": self.model,
            "capabilities": ", ".join(self.capabilities),
            "status": self.status.value,
            "location": self.location,
            "current_assignment": self.current_assignment or "–",
            "maintenance_due": self.maintenance_due.isoformat() if self.maintenance_due else "–",
        }


@dataclass
class Mission:
    project_id: str
    client: str
    location: str
    required_skills: List[str]
    required_certs: List[str]
    start_date: date
    end_date: date
    priority: MissionPriority
    status: MissionStatus = MissionStatus.PLANNED
    assigned_pilot: Optional[str] = None
    assigned_drone: Optional[str] = None

    def overlaps_with(self, other: "Mission") -> bool:
        return self.start_date <= other.end_date and other.start_date <= self.end_date

    def is_active_on(self, check_date: date) -> bool:
        return self.start_date <= check_date <= self.end_date

    def to_dict(self) -> dict:
        return {
            "project_id": self.project_id,
            "client": self.client,
            "location": self.location,
            "required_skills": ", ".join(self.required_skills),
            "required_certs": ", ".join(self.required_certs),
            "start_date": self.start_date.isoformat(),
            "end_date": self.end_date.isoformat(),
            "priority": self.priority.value,
            "status": self.status.value,
            "assigned_pilot": self.assigned_pilot or "–",
            "assigned_drone": self.assigned_drone or "–",
        }


@dataclass
class Conflict:
    conflict_type: ConflictType
    severity: ConflictSeverity
    entity_ids: List[str]
    mission_id: Optional[str]
    description: str
    recommendation: str

    def to_dict(self) -> dict:
        return {
            "type": self.conflict_type.value,
            "severity": self.severity.value,
            "entities": ", ".join(self.entity_ids),
            "mission": self.mission_id or "–",
            "description": self.description,
            "recommendation": self.recommendation,
        }


@dataclass
class Assignment:
    """Represents a proposed or active assignment of pilot + drone to mission."""
    mission_id: str
    pilot_id: str
    drone_id: str
    score: float = 0.0
    conflicts: List[Conflict] = field(default_factory=list)
    reason: str = ""

    @property
    def is_clean(self) -> bool:
        return len(self.conflicts) == 0

    @property
    def has_critical(self) -> bool:
        return any(c.severity == ConflictSeverity.CRITICAL for c in self.conflicts)


@dataclass
class ReassignmentPlan:
    """Result of an urgent reassignment operation."""
    trigger_mission_id: str
    reason: str
    steps: List[dict] = field(default_factory=list)
    new_assignments: List[Assignment] = field(default_factory=list)
    displaced_missions: List[str] = field(default_factory=list)
    success: bool = False
    summary: str = ""
