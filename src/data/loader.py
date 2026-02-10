"""
CSV data loader — reads CSV files into typed data model instances.
"""

import csv
import os
from datetime import date, datetime
from typing import List, Optional

from src.data.models import (
    Drone, DroneStatus, Mission, MissionPriority, MissionStatus,
    Pilot, PilotStatus,
)

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "data")


def _parse_list(value: str) -> List[str]:
    """Parse a comma-separated string into a list of trimmed strings."""
    if not value or value.strip() in ("–", "-", ""):
        return []
    return [v.strip() for v in value.split(",") if v.strip()]


def _parse_date(value: str) -> Optional[date]:
    """Parse a date string (YYYY-MM-DD) into a date object."""
    if not value or value.strip() in ("–", "-", ""):
        return None
    try:
        return datetime.strptime(value.strip(), "%Y-%m-%d").date()
    except ValueError:
        return None


def _parse_optional_str(value: str) -> Optional[str]:
    """Return None for dash/empty values."""
    if not value or value.strip() in ("–", "-", ""):
        return None
    return value.strip()


def _safe_pilot_status(value: str) -> PilotStatus:
    v = value.strip()
    for status in PilotStatus:
        if status.value.lower() == v.lower():
            return status
    return PilotStatus.AVAILABLE


def _safe_drone_status(value: str) -> DroneStatus:
    v = value.strip()
    for status in DroneStatus:
        if status.value.lower() == v.lower():
            return status
    return DroneStatus.AVAILABLE


def _safe_priority(value: str) -> MissionPriority:
    v = value.strip()
    for p in MissionPriority:
        if p.value.lower() == v.lower():
            return p
    return MissionPriority.STANDARD


def load_pilots(filepath: str = None) -> List[Pilot]:
    """Load pilots from CSV file."""
    filepath = filepath or os.path.join(DATA_DIR, "pilot_roster.csv")
    pilots = []
    with open(filepath, "r", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for row in reader:
            pilots.append(Pilot(
                pilot_id=row["pilot_id"].strip(),
                name=row["name"].strip(),
                skills=_parse_list(row.get("skills", "")),
                certifications=_parse_list(row.get("certifications", "")),
                location=row.get("location", "").strip(),
                status=_safe_pilot_status(row.get("status", "Available")),
                current_assignment=_parse_optional_str(row.get("current_assignment", "")),
                available_from=_parse_date(row.get("available_from", "")),
            ))
    return pilots


def load_drones(filepath: str = None) -> List[Drone]:
    """Load drones from CSV file."""
    filepath = filepath or os.path.join(DATA_DIR, "drone_fleet.csv")
    drones = []
    with open(filepath, "r", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for row in reader:
            drones.append(Drone(
                drone_id=row["drone_id"].strip(),
                model=row.get("model", "").strip(),
                capabilities=_parse_list(row.get("capabilities", "")),
                status=_safe_drone_status(row.get("status", "Available")),
                location=row.get("location", "").strip(),
                current_assignment=_parse_optional_str(row.get("current_assignment", "")),
                maintenance_due=_parse_date(row.get("maintenance_due", "")),
            ))
    return drones


def load_missions(filepath: str = None) -> List[Mission]:
    """Load missions from CSV file."""
    filepath = filepath or os.path.join(DATA_DIR, "missions.csv")
    missions = []
    with open(filepath, "r", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for row in reader:
            missions.append(Mission(
                project_id=row["project_id"].strip(),
                client=row.get("client", "").strip(),
                location=row.get("location", "").strip(),
                required_skills=_parse_list(row.get("required_skills", "")),
                required_certs=_parse_list(row.get("required_certs", "")),
                start_date=_parse_date(row.get("start_date", "")) or date.today(),
                end_date=_parse_date(row.get("end_date", "")) or date.today(),
                priority=_safe_priority(row.get("priority", "Standard")),
                status=MissionStatus(row["status"]) if row.get("status") else MissionStatus.PLANNED,
                assigned_pilot=_parse_optional_str(row.get("assigned_pilot", "")),
                assigned_drone=_parse_optional_str(row.get("assigned_drone", "")),
            ))
    return missions
