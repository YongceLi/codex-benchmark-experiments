from __future__ import annotations

import asyncio
import inspect
import sys
import types
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from typing import Annotated, Any, Generic, TypeVar, get_args, get_origin, get_type_hints

StateT = TypeVar("StateT")
DepsT = TypeVar("DepsT")
RunEndT = TypeVar("RunEndT")


@dataclass(slots=True)
class GraphRunContext(Generic[StateT, DepsT]):
    state: StateT
    deps: DepsT


@dataclass(slots=True)
class End(Generic[RunEndT]):
    data: RunEndT


@dataclass(slots=True)
class Edge:
    label: str | None = None


class BaseNode(Generic[StateT, DepsT, RunEndT]):
    docstring_notes = False

    async def run(self, ctx: GraphRunContext[StateT, DepsT]) -> Any:
        raise NotImplementedError

    @classmethod
    def get_note(cls) -> str | None:
        if cls.docstring_notes:
            return inspect.getdoc(cls)
        return None


@dataclass(slots=True)
class GraphRunResult(Generic[StateT, RunEndT]):
    output: RunEndT
    state: StateT
    history: list[Any]


class Graph(Generic[StateT, DepsT, RunEndT]):
    def __init__(self, *, nodes: list[type[BaseNode[Any, Any, Any]]], name: str | None = None):
        self.nodes = list(nodes)
        self.name = name or "graph"

    async def run(
        self,
        start_node: BaseNode[StateT, DepsT, RunEndT],
        *,
        state: StateT,
        deps: DepsT,
        max_steps: int = 10_000,
    ) -> GraphRunResult[StateT, RunEndT]:
        ctx = GraphRunContext(state=state, deps=deps)
        current: Any = start_node
        history: list[Any] = []

        for _ in range(max_steps):
            history.append(current)
            next_node = await current.run(ctx)
            if isinstance(next_node, End):
                history.append(next_node)
                return GraphRunResult(output=next_node.data, state=state, history=history)
            current = next_node

        raise RuntimeError("Graph exceeded max_steps without reaching End.")

    def run_sync(
        self,
        start_node: BaseNode[StateT, DepsT, RunEndT],
        *,
        state: StateT,
        deps: DepsT,
        max_steps: int = 10_000,
    ) -> GraphRunResult[StateT, RunEndT]:
        return asyncio.run(self.run(start_node, state=state, deps=deps, max_steps=max_steps))

    def mermaid_code(
        self,
        *,
        start_node: type[BaseNode[Any, Any, Any]] | None = None,
        highlighted_nodes: list[type[BaseNode[Any, Any, Any]]] | None = None,
    ) -> str:
        lines = ["---", f"title: {self.name}", "---", "stateDiagram-v2"]
        if start_node is not None:
            lines.append(f"  [*] --> {start_node.__name__}")

        highlighted = {node.__name__ for node in highlighted_nodes or []}
        for node_cls in self.nodes:
            if node_cls.__name__ in highlighted:
                lines.append(f"  class {node_cls.__name__} highlighted")
            for destination, label in self._iter_edges(node_cls):
                if label:
                    lines.append(f"  {node_cls.__name__} --> {destination}: {label}")
                else:
                    lines.append(f"  {node_cls.__name__} --> {destination}")

        if highlighted:
            lines.append("  classDef highlighted fill:#f4e7b5,stroke:#4a4230,stroke-width:2px")
        return "\n".join(lines)

    def _iter_edges(self, node_cls: type[BaseNode[Any, Any, Any]]) -> list[tuple[str, str | None]]:
        module = sys.modules[node_cls.__module__]
        hints = get_type_hints(
            node_cls.run,
            globalns=module.__dict__,
            localns={node_cls.__name__: node_cls},
            include_extras=True,
        )
        return_type = hints.get("return")
        if return_type is None:
            return []
        return self._unwrap_return_type(return_type)

    def _unwrap_return_type(self, annotation: Any) -> list[tuple[str, str | None]]:
        origin = get_origin(annotation)
        if origin in (types.UnionType, None) and isinstance(annotation, types.UnionType):
            items: list[tuple[str, str | None]] = []
            for arg in get_args(annotation):
                items.extend(self._unwrap_return_type(arg))
            return items
        if origin is Annotated:
            base, *extras = get_args(annotation)
            label = next((extra.label for extra in extras if isinstance(extra, Edge)), None)
            return [(destination, label) for destination, _ in self._unwrap_return_type(base)]
        if origin is End:
            return [("[*]", None)]
        if origin is not None:
            if origin is End:
                return [("[*]", None)]
            items: list[tuple[str, str | None]] = []
            for arg in get_args(annotation):
                items.extend(self._unwrap_return_type(arg))
            return items
        if isinstance(annotation, type) and issubclass(annotation, BaseNode):
            return [(annotation.__name__, None)]
        return []


class GraphRun(AbstractAsyncContextManager["GraphRun"]):
    async def __aexit__(self, exc_type, exc, tb) -> bool | None:
        return None


__all__ = [
    "BaseNode",
    "Edge",
    "End",
    "Graph",
    "GraphRunContext",
    "GraphRunResult",
]
