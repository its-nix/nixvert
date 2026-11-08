#!/usr/bin/env python3
"""Local admission policy, separate from Hermes plugin grammar validation."""

import json
import sys
from pathlib import Path

NODE_KEYS = {
    "agent": {"id", "type", "goal", "after", "max_turns", "timeout"},
    "gate": {"id", "type", "question", "after"},
}


def validate(graph):
    if set(graph) - {"name", "nodes"}:
        raise ValueError("unexpected graph keys")
    nodes = graph.get("nodes", [])
    if not 1 <= len(nodes) <= 8:
        raise ValueError("workflow must contain 1..8 nodes")
    ids = set()
    for node in nodes:
        kind = node.get("type")
        if kind not in NODE_KEYS or set(node) - NODE_KEYS[kind]:
            raise ValueError("only bounded agents and human gates; callbacks/argv disallowed")
        if not node.get("id") or node["id"] in ids:
            raise ValueError("invalid or duplicate node id")
        if not set(node.get("after", [])).issubset(ids):
            raise ValueError("dependencies must refer to earlier nodes")
        ids.add(node["id"])
        if kind == "agent":
            if not 1 <= node.get("max_turns", 0) <= 8 or not 1 <= node.get("timeout", 0) <= 300:
                raise ValueError("agent exceeds bounded run policy")
            if not node.get("goal"):
                raise ValueError("missing goal")
        elif not node.get("question"):
            raise ValueError("missing human review question")
    return True


if __name__ == "__main__":
    validate(json.loads(Path(sys.argv[1]).read_text()))
    print(
        "local workflow admission policy passed; Hermes native validation/deployment still required"
    )
