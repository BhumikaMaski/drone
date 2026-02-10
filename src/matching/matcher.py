"""
Smart Matching Engine — matches pilots and drones to missions using
a weighted constraint-satisfaction scoring algorithm.

Scoring weights:
  - Skill match:         30 points per matching skill
  - Certification match: 25 points per matching cert
  - Location match:      20 points (same location)
  - Availability:        15 points (currently available)
  - No conflicts:        10 points bonus

Penalties:
  - Missing skill:       -50 per missing skill
  - Missing cert:        -40 per missing cert
  - Location mismatch:   -15
  - On leave / unavail:  -100
  - Double-booked:       -100
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional, Tuple, TYPE_CHECKING

from src.data.models import (
    Assignment, DroneStatus, MissionStatus, PilotStatus,
)

if TYPE_CHECKING:
    from src.data.store import DataStore
    from src.data.models import Mission, Pilot, Drone


@dataclass
class MatchCandidate:
    entity_id: str
    entity_name: str
    score: float
    reasons: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    disqualified: bool = False


class MatchingEngine:
    """Finds optimal pilot and drone assignments for missions."""

    # Scoring constants
    SKILL_MATCH = 30
    CERT_MATCH = 25
    LOCATION_MATCH = 20
    AVAILABILITY_BONUS = 15
    CLEAN_BONUS = 10

    MISSING_SKILL_PENALTY = -50
    MISSING_CERT_PENALTY = -40
    LOCATION_PENALTY = -15
    STATUS_PENALTY = -100
    DOUBLE_BOOK_PENALTY = -100

    def __init__(self, store: "DataStore"):
        self.store = store

    def find_best_pilots(self, mission_id: str, top_n: int = 3) -> List[MatchCandidate]:
        """Score and rank all pilots for a mission. Returns top N candidates."""
        mission = self.store.get_mission(mission_id)
        if not mission:
            return []

        candidates = []
        for pilot in self.store.get_all_pilots():
            candidate = self._score_pilot(pilot, mission)
            candidates.append(candidate)

        candidates.sort(key=lambda c: c.score, reverse=True)
        return candidates[:top_n]

    def find_best_drones(self, mission_id: str, top_n: int = 3) -> List[MatchCandidate]:
        """Score and rank all drones for a mission. Returns top N candidates."""
        mission = self.store.get_mission(mission_id)
        if not mission:
            return []

        candidates = []
        for drone in self.store.get_all_drones():
            candidate = self._score_drone(drone, mission)
            candidates.append(candidate)

        candidates.sort(key=lambda c: c.score, reverse=True)
        return candidates[:top_n]

    def auto_assign(self, mission_id: str) -> Optional[Assignment]:
        """Automatically find the best pilot+drone combo for a mission."""
        mission = self.store.get_mission(mission_id)
        if not mission:
            return None

        pilot_candidates = self.find_best_pilots(mission_id)
        drone_candidates = self.find_best_drones(mission_id)

        # Filter out disqualified
        valid_pilots = [c for c in pilot_candidates if not c.disqualified]
        valid_drones = [c for c in drone_candidates if not c.disqualified]

        if not valid_pilots or not valid_drones:
            return Assignment(
                mission_id=mission_id,
                pilot_id=valid_pilots[0].entity_id if valid_pilots else "",
                drone_id=valid_drones[0].entity_id if valid_drones else "",
                score=0,
                reason="No suitable candidates found. Manual assignment required.",
            )

        best_pilot = valid_pilots[0]
        best_drone = valid_drones[0]

        # Prefer same-location pilot-drone pair
        for pc in valid_pilots:
            for dc in valid_drones:
                p = self.store.get_pilot(pc.entity_id)
                d = self.store.get_drone(dc.entity_id)
                if p and d and p.location.lower() == d.location.lower():
                    combined_score = pc.score + dc.score + self.LOCATION_MATCH
                    if combined_score > best_pilot.score + best_drone.score:
                        best_pilot = pc
                        best_drone = dc

        from src.conflicts.detector import ConflictDetector
        detector = ConflictDetector(self.store)
        conflicts = detector.validate_assignment(
            mission_id, best_pilot.entity_id, best_drone.entity_id
        )

        total_score = best_pilot.score + best_drone.score
        if not conflicts:
            total_score += self.CLEAN_BONUS

        reasons = []
        reasons.append(f"Pilot: {best_pilot.entity_name} (score {best_pilot.score:.0f})")
        reasons.extend(f"  + {r}" for r in best_pilot.reasons)
        reasons.append(f"Drone: {best_drone.entity_name} (score {best_drone.score:.0f})")
        reasons.extend(f"  + {r}" for r in best_drone.reasons)
        if best_pilot.warnings:
            reasons.extend(f"  ! {w}" for w in best_pilot.warnings)
        if best_drone.warnings:
            reasons.extend(f"  ! {w}" for w in best_drone.warnings)

        return Assignment(
            mission_id=mission_id,
            pilot_id=best_pilot.entity_id,
            drone_id=best_drone.entity_id,
            score=total_score,
            conflicts=conflicts,
            reason="\n".join(reasons),
        )

    def _score_pilot(self, pilot: "Pilot", mission: "Mission") -> MatchCandidate:
        score = 0.0
        reasons = []
        warnings = []
        disqualified = False

        # Skill matching
        matched_skills = [s for s in mission.required_skills if pilot.has_skill(s)]
        missing_skills = [s for s in mission.required_skills if not pilot.has_skill(s)]

        for s in matched_skills:
            score += self.SKILL_MATCH
            reasons.append(f"Has skill: {s}")
        for s in missing_skills:
            score += self.MISSING_SKILL_PENALTY
            warnings.append(f"Missing skill: {s}")
            disqualified = True

        # Cert matching
        matched_certs = [c for c in mission.required_certs if pilot.has_certification(c)]
        missing_certs = [c for c in mission.required_certs if not pilot.has_certification(c)]

        for c in matched_certs:
            score += self.CERT_MATCH
            reasons.append(f"Has cert: {c}")
        for c in missing_certs:
            score += self.MISSING_CERT_PENALTY
            warnings.append(f"Missing cert: {c}")
            disqualified = True

        # Location
        if pilot.location.lower() == mission.location.lower():
            score += self.LOCATION_MATCH
            reasons.append(f"Same location: {pilot.location}")
        else:
            score += self.LOCATION_PENALTY
            warnings.append(f"Different location: {pilot.location} vs {mission.location}")

        # Availability
        if pilot.status == PilotStatus.AVAILABLE:
            score += self.AVAILABILITY_BONUS
            reasons.append("Currently available")
        elif pilot.status == PilotStatus.ON_LEAVE:
            score += self.STATUS_PENALTY
            warnings.append("On leave")
            disqualified = True
        elif pilot.status == PilotStatus.UNAVAILABLE:
            score += self.STATUS_PENALTY
            warnings.append("Unavailable")
            disqualified = True
        elif pilot.status == PilotStatus.ASSIGNED:
            # Check for overlap
            existing = self.store.get_pilot_missions(pilot.pilot_id)
            overlapping = [
                m for m in existing
                if m.project_id != mission.project_id
                and m.status in (MissionStatus.ACTIVE, MissionStatus.PLANNED)
                and m.overlaps_with(mission)
            ]
            if overlapping:
                score += self.DOUBLE_BOOK_PENALTY
                warnings.append(
                    f"Double-booked with: {', '.join(m.project_id for m in overlapping)}"
                )
                disqualified = True
            else:
                score += self.AVAILABILITY_BONUS * 0.5
                reasons.append("Assigned but no date overlap")

        return MatchCandidate(
            entity_id=pilot.pilot_id,
            entity_name=pilot.name,
            score=score,
            reasons=reasons,
            warnings=warnings,
            disqualified=disqualified,
        )

    def _score_drone(self, drone: "Drone", mission: "Mission") -> MatchCandidate:
        score = 0.0
        reasons = []
        warnings = []
        disqualified = False

        # Location
        if drone.location.lower() == mission.location.lower():
            score += self.LOCATION_MATCH
            reasons.append(f"Same location: {drone.location}")
        else:
            score += self.LOCATION_PENALTY
            warnings.append(f"Different location: {drone.location} vs {mission.location}")

        # Status
        if drone.status == DroneStatus.AVAILABLE:
            score += self.AVAILABILITY_BONUS
            reasons.append("Available")
        elif drone.status == DroneStatus.MAINTENANCE:
            score += self.STATUS_PENALTY
            warnings.append("In maintenance")
            disqualified = True
        elif drone.status == DroneStatus.DEPLOYED:
            existing = self.store.get_drone_missions(drone.drone_id)
            overlapping = [
                m for m in existing
                if m.project_id != mission.project_id
                and m.status in (MissionStatus.ACTIVE, MissionStatus.PLANNED)
                and m.overlaps_with(mission)
            ]
            if overlapping:
                score += self.DOUBLE_BOOK_PENALTY
                warnings.append(f"Double-booked with: {', '.join(m.project_id for m in overlapping)}")
                disqualified = True
            else:
                score += self.AVAILABILITY_BONUS * 0.5
                reasons.append("Deployed but no date overlap")

        # Capability bonus — drones don't have "required capabilities" in the
        # mission model, but we give bonus if drone capabilities overlap with
        # mission required skills (Thermal mission → Thermal drone, etc.)
        skill_cap_map = {
            "thermal": "Thermal",
            "mapping": "LiDAR",
            "survey": "LiDAR",
            "inspection": "RGB",
            "lidar": "LiDAR",
            "rgb": "RGB",
        }
        for skill in mission.required_skills:
            expected_cap = skill_cap_map.get(skill.lower())
            if expected_cap and drone.has_capability(expected_cap):
                score += self.SKILL_MATCH * 0.5
                reasons.append(f"Capability match: {expected_cap} for {skill}")

        # Maintenance window check
        if drone.maintenance_due and drone.maintenance_due <= mission.end_date:
            score -= 10
            warnings.append(
                f"Maintenance due {drone.maintenance_due} before mission ends {mission.end_date}"
            )

        return MatchCandidate(
            entity_id=drone.drone_id,
            entity_name=f"{drone.model} ({drone.drone_id})",
            score=score,
            reasons=reasons,
            warnings=warnings,
            disqualified=disqualified,
        )
