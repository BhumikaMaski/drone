"""
Google Sheets 2-way Sync Client.

Reads pilot roster and drone fleet from Google Sheets,
and writes back status updates.

Uses gspread with service account authentication.
"""

from __future__ import annotations

import json
import logging
from typing import Optional, List, Dict, Any, TYPE_CHECKING

try:
    import gspread
    from google.oauth2.service_account import Credentials
    GSPREAD_AVAILABLE = True
except ImportError:
    GSPREAD_AVAILABLE = False

from src.data.models import (
    Pilot, PilotStatus, Drone, DroneStatus, Mission, MissionPriority, MissionStatus,
)

if TYPE_CHECKING:
    from src.data.store import DataStore

logger = logging.getLogger(__name__)

SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",
]


class GoogleSheetsClient:
    """
    Handles 2-way sync between the app and Google Sheets.

    Sheet structure expected:
      - Sheet 1 (or "Pilots"): pilot_id, name, skills, certifications, location,
        status, current_assignment, available_from
      - Sheet 2 (or "Drones"): drone_id, model, capabilities, status, location,
        current_assignment, maintenance_due
      - Sheet 3 (or "Missions"): project_id, client, location, required_skills,
        required_certs, start_date, end_date, priority
    """

    def __init__(self):
        self.client: Optional[gspread.Client] = None
        self.spreadsheet: Optional[gspread.Spreadsheet] = None
        self.connected = False
        self._sheet_id: Optional[str] = None

    def connect(self, credentials_json: str, sheet_id: str) -> bool:
        """
        Connect to Google Sheets using service account credentials.

        Args:
            credentials_json: JSON string of service account credentials
            sheet_id: The Google Sheet ID (from the URL)
        """
        if not GSPREAD_AVAILABLE:
            logger.error("gspread not installed")
            return False

        try:
            creds_dict = json.loads(credentials_json)
            creds = Credentials.from_service_account_info(creds_dict, scopes=SCOPES)
            self.client = gspread.authorize(creds)
            self.spreadsheet = self.client.open_by_key(sheet_id)
            self._sheet_id = sheet_id
            self.connected = True
            logger.info(f"Connected to Google Sheet: {self.spreadsheet.title}")
            return True
        except Exception as e:
            logger.error(f"Failed to connect to Google Sheets: {e}")
            self.connected = False
            return False

    def disconnect(self):
        self.client = None
        self.spreadsheet = None
        self.connected = False

    # ── READ operations ──────────────────────────────────────────

    def read_pilots(self) -> List[Dict[str, Any]]:
        """Read all pilot data from the Pilots sheet."""
        if not self.connected:
            return []
        try:
            worksheet = self._get_worksheet("Pilots", 0)
            return worksheet.get_all_records()
        except Exception as e:
            logger.error(f"Failed to read pilots: {e}")
            return []

    def read_drones(self) -> List[Dict[str, Any]]:
        """Read all drone data from the Drones sheet."""
        if not self.connected:
            return []
        try:
            worksheet = self._get_worksheet("Drones", 1)
            return worksheet.get_all_records()
        except Exception as e:
            logger.error(f"Failed to read drones: {e}")
            return []

    def read_missions(self) -> List[Dict[str, Any]]:
        """Read all mission data from the Missions sheet."""
        if not self.connected:
            return []
        try:
            worksheet = self._get_worksheet("Missions", 2)
            return worksheet.get_all_records()
        except Exception as e:
            logger.error(f"Failed to read missions: {e}")
            return []

    # ── WRITE operations ─────────────────────────────────────────

    def update_pilot_status(self, pilot_id: str, new_status: str, assignment: str = "–") -> bool:
        """Write pilot status update back to the sheet."""
        if not self.connected:
            return False
        try:
            worksheet = self._get_worksheet("Pilots", 0)
            cell = worksheet.find(pilot_id)
            if cell:
                row = cell.row
                # Status column (6), assignment column (7)
                worksheet.update_cell(row, 6, new_status)
                worksheet.update_cell(row, 7, assignment)
                logger.info(f"Updated pilot {pilot_id} status to {new_status}")
                return True
            return False
        except Exception as e:
            logger.error(f"Failed to update pilot status: {e}")
            return False

    def update_drone_status(self, drone_id: str, new_status: str, assignment: str = "–") -> bool:
        """Write drone status update back to the sheet."""
        if not self.connected:
            return False
        try:
            worksheet = self._get_worksheet("Drones", 1)
            cell = worksheet.find(drone_id)
            if cell:
                row = cell.row
                # Status column (4), assignment column (6)
                worksheet.update_cell(row, 4, new_status)
                worksheet.update_cell(row, 6, assignment)
                logger.info(f"Updated drone {drone_id} status to {new_status}")
                return True
            return False
        except Exception as e:
            logger.error(f"Failed to update drone status: {e}")
            return False

    def full_sync_from_store(self, store: "DataStore") -> dict:
        """Push all current store data to Google Sheets."""
        if not self.connected:
            return {"success": False, "error": "Not connected"}

        results = {"pilots_synced": 0, "drones_synced": 0, "errors": []}

        try:
            # Sync pilots
            pilot_ws = self._get_worksheet("Pilots", 0)
            for pilot in store.get_all_pilots():
                try:
                    cell = pilot_ws.find(pilot.pilot_id)
                    if cell:
                        row = cell.row
                        pilot_ws.update_cell(row, 6, pilot.status.value)
                        pilot_ws.update_cell(row, 7, pilot.current_assignment or "–")
                        results["pilots_synced"] += 1
                except Exception as e:
                    results["errors"].append(f"Pilot {pilot.pilot_id}: {e}")

            # Sync drones
            drone_ws = self._get_worksheet("Drones", 1)
            for drone in store.get_all_drones():
                try:
                    cell = drone_ws.find(drone.drone_id)
                    if cell:
                        row = cell.row
                        drone_ws.update_cell(row, 4, drone.status.value)
                        drone_ws.update_cell(row, 6, drone.current_assignment or "–")
                        results["drones_synced"] += 1
                except Exception as e:
                    results["errors"].append(f"Drone {drone.drone_id}: {e}")

            results["success"] = True
        except Exception as e:
            results["success"] = False
            results["error"] = str(e)

        return results

    def sync_callback(self, entity_type: str, entity_id: str, store: "DataStore"):
        """Callback for automatic sync when data changes."""
        if not self.connected:
            return

        try:
            if entity_type == "pilot":
                pilot = store.get_pilot(entity_id)
                if pilot:
                    self.update_pilot_status(
                        entity_id,
                        pilot.status.value,
                        pilot.current_assignment or "–",
                    )
            elif entity_type == "drone":
                drone = store.get_drone(entity_id)
                if drone:
                    self.update_drone_status(
                        entity_id,
                        drone.status.value,
                        drone.current_assignment or "–",
                    )
        except Exception as e:
            logger.error(f"Sync callback failed for {entity_type} {entity_id}: {e}")

    # ── Helpers ──────────────────────────────────────────────────

    def _get_worksheet(self, name: str, index: int):
        """Get worksheet by name, falling back to index."""
        try:
            return self.spreadsheet.worksheet(name)
        except gspread.exceptions.WorksheetNotFound:
            return self.spreadsheet.get_worksheet(index)

    def get_status(self) -> dict:
        return {
            "connected": self.connected,
            "sheet_id": self._sheet_id,
            "sheet_title": self.spreadsheet.title if self.spreadsheet else None,
        }
