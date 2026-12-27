"""A stand-in for `gh api graphql` that answers the collector's issue query from a
list of made-up issues, reading the variables from the argument list as gh would."""
from __future__ import annotations

import json


def variables(argv: list[str]) -> dict[str, str]:
    out = {}
    for flag, pair in zip(argv, argv[1:]):
        if flag == "-f" and "=" in pair:
            key, value = pair.split("=", 1)
            out[key] = value
    return out


def issue(number, updated, comments=0, labels=(), title=None, url=None) -> dict:
    """One made-up open issue, as the fake's input."""
    return {
        "number": number, "title": title if title is not None else f"Issue {number}",
        "updatedAt": updated, "comments": comments, "labels": list(labels),
        "url": url if url is not None else f"https://github.com/o/n/issues/{number}",
    }


def _node(i: dict) -> dict:
    return {"number": i["number"], "title": i["title"], "updatedAt": i["updatedAt"],
            "url": i["url"], "comments": {"totalCount": i["comments"]}}


def response(argv: list[str], issues: list[dict]) -> str:
    """The JSON gh prints for the issue query over `issues` (newest given first wins ties)."""
    v = variables(argv)
    recent = sorted(issues, key=lambda i: i["updatedAt"], reverse=True)
    commented = sorted(recent, key=lambda i: i["comments"], reverse=True)
    repo = {
        "open": {"totalCount": len(issues)},
        "recent": {"nodes": [_node(i) for i in recent[:10]]},
        "commented": {"nodes": [_node(i) for i in commented[:10]]},
    }
    for slot in range(10):
        name = v.get(f"l{slot}", "")
        known = name != "" and any(name in i["labels"] for i in issues)
        repo[f"l{slot}"] = (
            {"issues": {"totalCount": sum(name in i["labels"] for i in issues)}} if known else None
        )
    return json.dumps({"data": {"repository": repo}})


def is_issue_query(argv: list[str]) -> bool:
    return argv[:3] == ["gh", "api", "graphql"]
