from __future__ import annotations

try:
    from pydantic_graph import BaseNode, Edge, End, Graph, GraphRunContext
except ImportError:  # pragma: no cover - exercised in this workspace
    from benchmark_leaderboard.graph_compat import BaseNode, Edge, End, Graph, GraphRunContext

__all__ = ["BaseNode", "Edge", "End", "Graph", "GraphRunContext"]

