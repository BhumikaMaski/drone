"""
Intent Classification — maps natural language input to structured intents
using keyword matching, fuzzy matching, and pattern recognition.

No external LLM needed — this is a deterministic, fast, rule-based classifier.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional, Tuple


class Intent(str, Enum):
    # Roster
    LIST_PILOTS = "list_pilots"
    QUERY_PILOT = "query_pilot"
    PILOT_AVAILABILITY = "pilot_availability"
    UPDATE_PILOT_STATUS = "update_pilot_status"

    # Drones
    LIST_DRONES = "list_drones"
    QUERY_DRONE = "query_drone"
    DRONE_AVAILABILITY = "drone_availability"
    UPDATE_DRONE_STATUS = "update_drone_status"
    MAINTENANCE_CHECK = "maintenance_check"

    # Missions
    LIST_MISSIONS = "list_missions"
    QUERY_MISSION = "query_mission"
    MISSION_STATUS = "mission_status"

    # Assignment
    ASSIGN_PILOT = "assign_pilot"
    ASSIGN_DRONE = "assign_drone"
    AUTO_ASSIGN = "auto_assign"
    UNASSIGN = "unassign"

    # Matching
    FIND_BEST_PILOT = "find_best_pilot"
    FIND_BEST_DRONE = "find_best_drone"

    # Conflicts
    RUN_CONFLICT_SCAN = "run_conflict_scan"
    VALIDATE_ASSIGNMENT = "validate_assignment"

    # Reassignment
    URGENT_REASSIGN = "urgent_reassign"

    # Dashboard / Stats
    SHOW_DASHBOARD = "show_dashboard"
    SHOW_STATS = "show_stats"

    # Sync
    SYNC_SHEETS = "sync_sheets"

    # Help
    HELP = "help"
    GREETING = "greeting"
    UNKNOWN = "unknown"


@dataclass
class ParsedInput:
    intent: Intent
    confidence: float
    entities: Dict[str, str] = field(default_factory=dict)
    raw_text: str = ""
    filters: Dict[str, str] = field(default_factory=dict)


# ── Pattern definitions ──────────────────────────────────────────────

INTENT_PATTERNS: List[Tuple[Intent, List[str], float]] = [
    # Greetings
    (Intent.GREETING, [
        r"\b(hi|hello|hey|greetings|good morning|good afternoon|good evening|howdy)\b",
    ], 0.95),

    # Help
    (Intent.HELP, [
        r"\b(help|what can you do|commands|capabilities|how to use|guide|instructions)\b",
    ], 0.95),

    # Pilot queries
    (Intent.LIST_PILOTS, [
        r"\b(show|list|display|get|view)\b.*\b(all\s+)?pilots?\b",
        r"\bpilot\s+(roster|list|table|overview)\b",
        r"\bwho\s+are\s+(the|our|all)\s+pilots?\b",
        r"\broster\b",
    ], 0.90),

    (Intent.PILOT_AVAILABILITY, [
        r"\b(who|which)\b.*\b(available|free|ready)\b.*\bpilots?\b",
        r"\bavailable\s+pilots?\b",
        r"\bpilots?\s+(who|that)\s+(are\s+)?available\b",
        r"\bfree\s+pilots?\b",
        r"\bpilot\s+availability\b",
    ], 0.92),

    (Intent.QUERY_PILOT, [
        r"\b(show|get|find|info|details|about)\b.*\bpilot\b",
        r"\bpilot\s+(P\d+|[A-Z][a-z]+)\b",
        r"\b(P\d{3})\b.*\b(details?|info|status)\b",
        r"\b(who\s+is|tell\s+me\s+about)\b.*\b(P\d+|[A-Z][a-z]+)\b",
    ], 0.85),

    (Intent.UPDATE_PILOT_STATUS, [
        r"\b(update|change|set|mark|make)\b.*\bpilot\b.*\b(status|available|on\s+leave|unavailable|assigned)\b",
        r"\b(update|change|set|mark|make)\b.*\b(P\d+|[A-Z][a-z]+)\b.*\b(available|on\s+leave|unavailable|assigned)\b",
        r"\bpilot\b.*\b(status)\b.*\b(update|change)\b",
        r"\bmark\b.*\b(available|on\s+leave|unavailable)\b",
    ], 0.93),

    # Drone queries
    (Intent.LIST_DRONES, [
        r"\b(show|list|display|get|view)\b.*\b(all\s+)?drones?\b",
        r"\bdrone\s+(fleet|list|table|inventory|overview)\b",
        r"\bfleet\s+(status|overview|list)\b",
        r"\binventory\b",
    ], 0.90),

    (Intent.DRONE_AVAILABILITY, [
        r"\b(which|what)\b.*\b(available|free|ready)\b.*\bdrones?\b",
        r"\bavailable\s+drones?\b",
        r"\bdrones?\s+(that\s+)?(are\s+)?available\b",
    ], 0.92),

    (Intent.QUERY_DRONE, [
        r"\b(show|get|find|info|details|about)\b.*\bdrone\b",
        r"\bdrone\s+(D\d+)\b",
        r"\b(D\d{3})\b.*\b(details?|info|status)\b",
    ], 0.85),

    (Intent.UPDATE_DRONE_STATUS, [
        r"\b(update|change|set|mark|make)\b.*\bdrone\b.*\b(status|available|maintenance|deployed|retired)\b",
        r"\b(update|change|set|mark)\b.*\b(D\d+)\b.*\b(available|maintenance|deployed)\b",
        r"\bdrone\b.*\bstatus\b.*\b(update|change)\b",
    ], 0.93),

    (Intent.MAINTENANCE_CHECK, [
        r"\bmaintenance\b",
        r"\b(drones?\s+)?(due|overdue|needs?)\s+maintenance\b",
        r"\bmaintenance\s+(due|check|schedule|status)\b",
        r"\b(flag|check)\b.*\bmaintenance\b",
    ], 0.90),

    # Mission queries
    (Intent.LIST_MISSIONS, [
        r"\b(show|list|display|get|view)\b.*\b(all\s+)?missions?\b",
        r"\b(show|list|display|get|view)\b.*\bprojects?\b",
        r"\bmission\s+(list|table|overview|board)\b",
        r"\bactive\s+missions?\b",
        r"\bproject\s+(list|overview)\b",
    ], 0.90),

    (Intent.QUERY_MISSION, [
        r"\b(show|get|find|info|details|about)\b.*\b(mission|project)\b",
        r"\b(PRJ\d+|Project-[A-Z])\b.*\b(details?|info|status)\b",
        r"\bmission\s+(PRJ\d+)\b",
    ], 0.85),

    # Assignment — drone patterns MUST come first to avoid
    # the pilot name wildcard [A-Z][a-z]+ matching "drone"
    (Intent.ASSIGN_DRONE, [
        r"\bassign\b.*\bdrone\b.*\b(to|for)\b",
        r"\bassign\b.*\b(D\d{3})\b.*\b(to|for)\b",
        r"\bdeploy\b.*\bdrone\b",
        r"\bdeploy\b.*\b(D\d{3})\b",
    ], 0.93),

    (Intent.ASSIGN_PILOT, [
        r"\bassign\b.*\bpilot\b.*\b(to|for)\b",
        r"\bassign\b.*\b(P\d{3})\b.*\b(to|for)\b.*\b(PRJ\d+)\b",
        r"\bput\b.*\bpilot\b.*\bon\b.*\b(mission|project)\b",
        r"\bassign\b.*\b(Arjun|Neha|Rohit|Sneha)\b.*\b(to|for)\b",
    ], 0.92),

    (Intent.AUTO_ASSIGN, [
        r"\b(auto|automatic|smart|best)\s*(assign|assignment|match)\b",
        r"\bfind\b.*\bbest\b.*\b(match|team|assignment|combo|combination)\b.*\bfor\b",
        r"\bauto[\s-]?assign\b",
        r"\bsuggest\s+assignment\b",
        r"\bwho\s+should\b.*\b(assign|send|go)\b",
        r"\brecommend\b.*\bassignment\b",
    ], 0.93),

    (Intent.UNASSIGN, [
        r"\b(unassign|remove|detach|free\s+up|release)\b.*\b(from|pilot|drone|mission)\b",
        r"\b(clear|reset)\b.*\bassignment\b",
    ], 0.90),

    # Matching
    (Intent.FIND_BEST_PILOT, [
        r"\b(find|suggest|recommend|best|top)\b.*\bpilot\b.*\bfor\b",
        r"\bwho\b.*\b(best|ideal|suitable)\b.*\bpilot\b",
        r"\bpilot\s+match\b",
        r"\bmatch\s+pilot\b",
    ], 0.88),

    (Intent.FIND_BEST_DRONE, [
        r"\b(find|suggest|recommend|best|top)\b.*\bdrone\b.*\bfor\b",
        r"\bwhich\b.*\b(best|ideal|suitable)\b.*\bdrone\b",
        r"\bdrone\s+match\b",
        r"\bmatch\s+drone\b",
    ], 0.88),

    # Conflicts
    (Intent.RUN_CONFLICT_SCAN, [
        r"\b(scan|check|detect|find|run)\b.*\bconflicts?\b",
        r"\bconflict\s+(scan|check|detection|report)\b",
        r"\b(any\s+)?conflicts?\b",
        r"\b(issues?|problems?|warnings?)\b",
        r"\bvalidate\b.*\b(all|everything|data)\b",
    ], 0.90),

    (Intent.VALIDATE_ASSIGNMENT, [
        r"\bvalidate\b.*\bassignment\b",
        r"\bcheck\b.*\bassignment\b.*\b(valid|ok|conflict)\b",
    ], 0.88),

    # Reassignment
    (Intent.URGENT_REASSIGN, [
        r"\burgent\b.*\b(reassign|assignment|swap)\b",
        r"\b(emergency|urgent|critical)\b.*\b(reassign|realloc|swap|reshuffle)\b",
        r"\breassign\b",
        r"\b(handle|process|do)\b.*\burgent\b",
        r"\b(swap|switch)\b.*\b(pilot|drone|assignment)\b",
    ], 0.93),

    # Dashboard / Stats
    (Intent.SHOW_DASHBOARD, [
        r"\bdashboard\b",
        r"\b(show|display|open)\b.*\bdashboard\b",
        r"\boverview\b",
        r"\bstatus\s+board\b",
    ], 0.90),

    (Intent.SHOW_STATS, [
        r"\bstats?\b",
        r"\bstatistics?\b",
        r"\bsummary\b",
        r"\b(how\s+many|count|total)\b",
        r"\bnumbers?\b",
    ], 0.88),

    # Sync
    (Intent.SYNC_SHEETS, [
        r"\bsync\b",
        r"\bgoogle\s+sheets?\b",
        r"\bspreadsheet\b",
        r"\b(push|pull|upload|download)\b.*\b(sheet|data)\b",
    ], 0.90),
]

# ── Entity extraction patterns ─────────────────────────────────────

ENTITY_PATTERNS = {
    "pilot_id": r"\b(P\d{3})\b",
    "drone_id": r"\b(D\d{3})\b",
    "mission_id": r"\b(PRJ\d{3})\b",
    "pilot_name": r"\b(Arjun|Neha|Rohit|Sneha)\b",
    "location": r"\b(Bangalore|Mumbai|Delhi|Hyderabad|Chennai|Pune|Kolkata)\b",
    "skill": r"\b(Mapping|Survey|Inspection|Thermal|LiDAR|RGB)\b",
    "certification": r"\b(DGCA|Night\s*Ops)\b",
    "pilot_status": r"\b(Available|On\s*Leave|Unavailable|Assigned)\b",
    "drone_status": r"\b(Available|Maintenance|Deployed|Retired)\b",
    "priority": r"\b(Urgent|High|Standard|Low)\b",
}


def classify_intent(text: str) -> ParsedInput:
    """Classify the user's input into an intent with extracted entities."""
    text_lower = text.lower().strip()

    best_intent = Intent.UNKNOWN
    best_confidence = 0.0

    for intent, patterns, base_conf in INTENT_PATTERNS:
        for pattern in patterns:
            if re.search(pattern, text_lower, re.IGNORECASE):
                if base_conf > best_confidence:
                    best_intent = intent
                    best_confidence = base_conf
                break

    # Extract entities
    entities = {}
    for entity_name, pattern in ENTITY_PATTERNS.items():
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            entities[entity_name] = match.group(1).strip()

    # Resolve pilot name to ID if name given but no ID
    if "pilot_name" in entities and "pilot_id" not in entities:
        name_to_id = {
            "arjun": "P001", "neha": "P002", "rohit": "P003", "sneha": "P004",
        }
        pid = name_to_id.get(entities["pilot_name"].lower())
        if pid:
            entities["pilot_id"] = pid

    # Extract filters
    filters = {}
    if "location" in entities:
        filters["location"] = entities["location"]
    if "skill" in entities:
        filters["skill"] = entities["skill"]
    if "certification" in entities:
        filters["certification"] = entities["certification"]

    return ParsedInput(
        intent=best_intent,
        confidence=best_confidence,
        entities=entities,
        raw_text=text,
        filters=filters,
    )
