"""Shared state and structured output for the incident workflow."""
from typing import Literal, TypedDict

from pydantic import BaseModel, Field


class Analysis(BaseModel):
    """The model's one judgment call. Field order matters: it compares first, then decides."""
    comparison: str = Field(
        description="1-2 sentences: which candidate runbooks fit the evidence and which do not, and why")
    chosen_runbook: str = Field(description="Exactly one of the candidate runbook names")
    root_cause_hypothesis: str = Field(description="1-2 sentences, based only on the evidence given")
    evidence: list[str] = Field(
        min_length=1, description="Log lines or metrics copied from the evidence that support the hypothesis")
    proposed_fix: list[str] = Field(
        min_length=1, description="Steps copied from the chosen runbook's Fix section")
    confidence: Literal["low", "medium", "high"]


class IncidentState(TypedDict, total=False):
    incident_id: str
    alert: dict
    metrics: dict
    logs: list[str]
    candidates: list[str]
    runbooks: dict[str, str]
    past_incidents: list[dict]
    analysis: dict
    attempts: int
    matches: dict
    review_id: str
    issued: float
    trace: list[str]
    ticket_draft: dict
    approval: dict
    ticket: dict
    outcome: str