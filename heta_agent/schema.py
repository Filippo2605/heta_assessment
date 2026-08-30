from typing import Literal, Optional, List
from pydantic import BaseModel, Field, model_validator

# ------------------------------------------------------


class LayerDecisionInput(BaseModel):
    """
    Input schema for a layer decision submitted by the model.
    Each field represents a specific aspect of the layer decision and it follows the instructions provided for the assignment.
    """
    layer: str
    decision: Literal["map", "exclude", "review"]
    task_type: Optional[str] = None
    confidence: float = Field(ge=0.0, le=1.0)
    reason: str
    evidence: Optional[List[str]] = [] # Evidence is a list of supporting information for the decision and can be empty

    @model_validator(mode="after")
    def _task_type_matches_decision(self) -> "LayerDecisionInput":
        # Apply validation rules based on the decision type following the given instructions
        if self.decision == "map" and not self.task_type:
            raise ValueError("decision='map' requires a non-empty task_type")
        if self.decision != "map" and self.task_type:
            raise ValueError(f"decision='{self.decision}' must not set task_type")
        return self


# ------------------------------------------------------


class SubmitDecisionsInput(BaseModel):
    """
    Input schema for the "submit_decisions" tool, converted via "model_json_schema()" into the
    JSON schema Claude is given. Wraps the list in a "decisions".
    """
    decisions: list[LayerDecisionInput]


# ------------------------------------------------------


class LayerDecision(LayerDecisionInput):
    """
    The final record written to predictions.jsonl: everything the model submitted, plus
    "implementation"
    """

    implementation: str  # never asked of the model -- injected by the caller, who already knows
    # which implementation is running, so a hallucinated name can never reach the output file

    def check_task_type_in_catalogue(self, valid_codes: set[str]) -> None:
        """Catalogue membership can't be expressed in a static schema -- checked separately."""
        if self.decision == "map" and self.task_type not in valid_codes: # Check if the task_type is in the valid codes set
            raise ValueError(
                f"task_type '{self.task_type}' is not a code in {self.implementation}'s catalogue"
            )


# ------------------------------------------------------