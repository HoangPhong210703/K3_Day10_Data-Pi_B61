"""The asset graph must stay identical in shape to the lab's canonical figure.

The reference below is the Mermaid source from the lab brief. If someone adds or
reroutes an asset, this test fails rather than the diagram quietly drifting away
from what the report claims the pipeline does.
"""

from __future__ import annotations

import re

from core import assets

MERMAID = """
flowchart LR
    A["Crossref API (Source)"] --> B["Raw Artifacts"]
    B --> C["Clean Dataset"]
    C --> D["Embedding + ChromaDB"]
    D --> E["Evaluation Set + Answers"]
    E --> F["Baseline Evidence"]
    C --> G["Quality + Freshness Checks"]
    C --> H["Controlled Corruption"]
    H --> I["Corrupted Evidence"]
    B --> J["Repair from Saved Raw"]
    J --> K["Repaired Evidence"]
    F --> L["Fair Comparison"]
    I --> L
    K --> L
"""

_EDGE = re.compile(r'^\s*(\w+)(?:\["([^"]+)"\])?\s*-->\s*(\w+)(?:\["([^"]+)"\])?\s*$')


def _parse_mermaid() -> tuple[dict[str, str], set[tuple[str, str]]]:
    labels: dict[str, str] = {}
    edges: set[tuple[str, str]] = set()
    for line in MERMAID.splitlines():
        match = _EDGE.match(line)
        if not match:
            continue
        src, src_label, dst, dst_label = match.groups()
        if src_label:
            labels[src] = src_label
        if dst_label:
            labels[dst] = dst_label
        edges.add((src, dst))
    return labels, edges


def test_node_labels_match_the_brief():
    labels, _ = _parse_mermaid()
    expected = set(labels.values())
    actual = {a.name for a in assets.ASSETS}
    assert actual == expected


def test_edges_match_the_brief():
    labels, edges = _parse_mermaid()
    by_name = {a.name: a.key for a in assets.ASSETS}
    expected = {(by_name[labels[s]], by_name[labels[d]]) for s, d in edges}
    actual = {(e["from"], e["to"]) for e in assets.edges()}
    assert actual == expected


def test_repair_edge_leaves_raw_not_corruption():
    """The thesis of the lab: recovery re-derives from the preserved raw artifact."""
    emphasised = [e for e in assets.edges() if e.get("emphasis")]
    assert emphasised == [
        {"from": "raw_artifacts", "to": "repair_from_raw", "kind": "repair", "emphasis": True}
    ]
    parents = {e["from"] for e in assets.edges() if e["to"] == "repair_from_raw"}
    assert "controlled_corruption" not in parents


def test_every_asset_belongs_to_a_declared_group():
    known = {g.key for g in assets.GROUPS}
    assert {a.group for a in assets.ASSETS} <= known


def test_grid_positions_are_unique():
    cells = [(a.col, a.row) for a in assets.ASSETS]
    assert len(set(cells)) == len(cells)


def test_produced_by_covers_every_asset():
    assert set(assets.PRODUCED_BY) == {a.key for a in assets.ASSETS}


def test_views_reference_real_assets():
    known = {a.key for a in assets.ASSETS}
    for name, keys in assets.VIEWS.items():
        assert set(keys) <= known, name


def test_graph_view_filters_edges_to_visible_assets():
    graph = assets.graph("baseline")
    visible = {a["key"] for a in graph["assets"]}
    for edge in graph["edges"]:
        assert edge["from"] in visible and edge["to"] in visible
