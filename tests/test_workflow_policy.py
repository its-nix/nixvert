"""Policy regression: untrusted workflow edits cannot introduce command execution."""

import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("workflow_policy", ROOT / "ops/validate_workflow.py")
policy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(policy)


def test_reviewed_graph_passes():
    assert policy.validate(json.loads((ROOT / "config/hermes/proposal-workflow.json").read_text()))


@pytest.mark.parametrize(
    "field,value",
    [
        ("wait", {"until_argv": ["sh", "-c", "untrusted"]}),
        ("precheck_argv", ["sh", "-c", "untrusted"]),
        ("profile", "privileged"),
        ("fanout", {"items": ["unbounded"]}),
        ("timeout", 3600),
        ("max_turns", 100),
    ],
)
def test_workflow_edits_cannot_add_execution_or_unbounded_runs(field, value):
    graph = json.loads((ROOT / "config/hermes/proposal-workflow.json").read_text())
    graph["nodes"][0][field] = value
    with pytest.raises(ValueError):
        policy.validate(graph)
