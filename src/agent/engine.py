"""
SKYLINK Agent Engine — the main orchestrator that ties together
intent classification, entity extraction, and action execution.

This is the single entry point for processing user messages.
"""

from __future__ import annotations

from typing import List, Tuple

from src.agent.intents import classify_intent, ParsedInput, Intent
from src.agent.actions import ActionExecutor
from src.data.store import DataStore


class SkyLinkAgent:
    """
    The SKYLINK Drone Operations Coordinator Agent.

    Processes natural language input through a pipeline:
      1. Intent classification (rule-based NLP)
      2. Entity extraction (regex patterns)
      3. Action execution (business logic)
      4. Response formatting (markdown)
    """

    def __init__(self):
        self.store = DataStore()
        self.store.initialize()
        self.executor = ActionExecutor(self.store)
        self.history: List[Tuple[str, str]] = []

    def process(self, user_input: str) -> str:
        """Process a user message and return the agent's response."""
        if not user_input or not user_input.strip():
            return "Please enter a command or question. Type `help` for guidance."

        # Classify intent
        parsed = classify_intent(user_input)

        # Execute action
        response = self.executor.execute(parsed)

        # Store in history
        self.history.append((user_input, response))

        return response

    def get_history(self) -> List[Tuple[str, str]]:
        return self.history

    def reset(self):
        """Reset the agent state and reload data."""
        self.store.reload()
        self.history.clear()
