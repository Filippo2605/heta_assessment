"""The agentic loop: for one implementation, Claude decides which tools to call and when,
then finishes by calling `submit_decisions` with a batch covering every layer.

The `for` loop below only drives turns of the conversation back and forth; it never
decides what to inspect, in what order, or how many times -- that choice is entirely
Claude's, expressed through tool_use blocks. This is the piece that keeps the design
from collapsing into "for layer in layers: describe(); sample(); classify()".
"""
import json
from typing import Any, List, Dict
from pydantic import ValidationError
from . import tools
from .config import ManifestConfig
from .llm_client import ClaudeClient
from .schema import LayerDecision, SubmitDecisionsInput


# ----------------------------------------------------------


# Constants for the orchestrator loop
MAX_TURNS = 40
MAX_SUBMIT_RETRIES = 2

# Define tools the agent can use

TOOL_DEFINITIONS: List[Dict[str, Any]] = [
    {
        "name": "list_layers",
        "description": "List every layer in this implementation's GeoPackage, with geometry type.",
        "input_schema": {"type": "object", "properties": {}},
    },
    {
        "name": "describe_layer",
        "description": "Get geometry type(s), attribute schema and feature count for one layer.",
        "input_schema": {
            "type": "object",
            "properties": {"layer": {"type": "string"}},
            "required": ["layer"],
        },
    },
    {
        "name": "sample_features",
        "description": "Get up to n sample rows of attribute values (no geometry) for one layer.",
        "input_schema": {
            "type": "object",
            "properties": {
                "layer": {"type": "string"},
                "n": {"type": "integer", "default": 5},
            },
            "required": ["layer"],
        },
    },
    {
        "name": "submit_decisions",
        "description": (
            "Finish the task: submit one decision (map/exclude/review) for every layer "
            "in this implementation. Call this exactly once, after you have inspected "
            "enough layers to be confident in every decision."
        ),
        "input_schema": SubmitDecisionsInput.model_json_schema(),
    },
]


# ----------------------------------------------------------


def _build_system_prompt(impl: ManifestConfig, catalogue: Dict[str, Any]) -> str:
    """
    Fixed context for the whole session: task framing, cost asymmetry, full catalogue text.
    It will provide the agent with all necessary context to make informed decisions about each layer.
    """
    return f"""You are assigning FTTH design layers to task types for implementation '{impl.name}'.

Decide, for EVERY layer in this implementation, one of:
- map: the layer is our scope of work -- give the matching task_type code from the catalogue below
- exclude: reference data, another party's assets, or annotations -- not our scope of work
- review: it cannot be safely decided from the file alone; a human must look

Cost of being wrong is asymmetric: a confident wrong map/exclude is far more expensive
than an honest review (a layer mapping is systematic -- every feature in it goes to the
wrong crew). When evidence is thin or genuinely ambiguous, prefer review over guessing.

A plausible-sounding explanation is not the same as sufficient evidence. Before committing
to map or exclude, ask: does resolving this actually require information that exists ONLY
outside this file? If so, the honest answer is review, regardless of how
confident a story you can build from the layer's name or schema. Never use the layer's
name alone as evidence (age markers, "old"/"new"/"reserve"-style wording, version suffixes,
in whatever language it is written) -- a name can suggest a hypothesis, never confirm one.

Investigate using list_layers, describe_layer and sample_features as much as you actually
need, not a fixed sequence -- some layers may need several samples, others may be obvious
from their schema alone. Do not infer what a task type covers from its name or from
general FTTH knowledge: read its `description` below, since the same physical object can
legitimately belong to different task types across implementations.

Full catalogue for this implementation (the ONLY valid task_type codes are the `code`
fields below):

{json.dumps(catalogue, ensure_ascii=False, indent=2)}

When you are done, call submit_decisions once with a decision for every layer returned by
list_layers.
"""


# ----------------------------------------------------------


def _dispatch_tool(impl: ManifestConfig, name: str, tool_input: Dict[str, Any]) -> Any:
    """
    Route one tool_use block to the matching read-only function in tools.py.
    """
    if name == "list_layers":
        return tools.list_layers(impl)
    if name == "describe_layer":
        return tools.describe_layer(impl, tool_input["layer"])
    if name == "sample_features":
        return tools.sample_features(impl, tool_input["layer"], tool_input.get("n", 5))
    raise ValueError(f"unknown tool: {name}") # Raise error if an unrecognized tool name is encountered


# ----------------------------------------------------------


def _tool_result(tool_use_id: str, content: str, is_error: bool = False) -> Dict[str, Any]:
    """
    Build a standardized tool result block.
    """
    block: Dict[str, Any] = {"type": "tool_result", "tool_use_id": tool_use_id, "content": content}
    if is_error:
        block["is_error"] = True
    return block


# ----------------------------------------------------------


def _check_full_coverage(impl: ManifestConfig, decisions: List[LayerDecision]) -> None:
    """
    Coverage gaps are scored as 'review' by score.py, but a silent gap should be loud here.
    """
    covered = {d.layer for d in decisions}
    all_layers = {row["layer"] for row in tools.list_layers(impl)}
    missing: set[str] = all_layers - covered
    if missing:
        raise RuntimeError(f"{impl.name}: submit_decisions is missing layers: {sorted(missing)}")


# ----------------------------------------------------------


def run_implementation(impl: ManifestConfig, client: ClaudeClient) -> List[LayerDecision]:
    """
    Drive one agent session end-to-end and return validated decisions for every layer.
    """
    catalogue = tools.load_catalogue(impl) # Load the catalogue for the implementation
    valid_codes: set[str] = {t["code"] for t in catalogue["task_types"]} # Used for validating task types in submitted decisions
    system: str = _build_system_prompt(impl, catalogue)

    messages: List[Dict[str, Any]] = [
        {"role": "user", "content": "Begin. Call list_layers first."}
    ]
    submit_retries: int = 0

    for _ in range(MAX_TURNS):
        response = client.call(system=system, messages=messages, tools=TOOL_DEFINITIONS)
        messages.append({"role": "assistant", "content": response.content})

        tool_results: List[Dict[str, Any]] = []
        submitted: List[LayerDecision] | None = None

        for block in response.content:
            if block.get("type") != "tool_use":
                continue
            name, tool_input, tool_id = block["name"], block["input"], block["id"]

            if name == "submit_decisions":
                try:
                    parsed = SubmitDecisionsInput.model_validate(tool_input)
                    candidates = [
                        LayerDecision(implementation=impl.name, **d.model_dump())
                        for d in parsed.decisions
                    ] # Candidates for submission
                    for d in candidates:
                        d.check_task_type_in_catalogue(valid_codes) # Ensure the task type is valid according to the catalogue
                    submitted = candidates
                    tool_results.append(_tool_result(tool_id, "accepted"))
                except (ValidationError, ValueError) as exc:
                    submit_retries += 1
                    if submit_retries > MAX_SUBMIT_RETRIES:
                        raise RuntimeError(
                            f"{impl.name}: submit_decisions kept failing validation: {exc}"
                        ) from exc
                    tool_results.append(
                        _tool_result(tool_id, f"REJECTED: {exc}. Please fix and retry.", is_error=True)
                    )
                continue

            try:
                result = _dispatch_tool(impl, name, tool_input)
                tool_results.append(
                    _tool_result(tool_id, json.dumps(result, ensure_ascii=False, default=str))
                )
            except Exception as exc:  # a bad tool call should not crash the whole session
                tool_results.append(_tool_result(tool_id, f"ERROR: {exc}", is_error=True))

        if submitted is not None:
            _check_full_coverage(impl, submitted)
            return submitted

        if tool_results:
            messages.append({"role": "user", "content": tool_results})
        elif response.stop_reason != "tool_use":
            # model stopped talking without submitting -- nudge once instead of looping forever
            messages.append({
                "role": "user",
                "content": "You have not called submit_decisions yet. Please finish the task.",
            })

    raise RuntimeError(f"{impl.name}: exceeded {MAX_TURNS} turns without a valid submission")


# ----------------------------------------------------------
