"""Directed chain graph built from chain_relation rows."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from typing import Iterable, Mapping, Sequence


@dataclass(frozen=True)
class ChainEdge:
    """One stored chain_relation row: upstream_node ships to downstream_node."""

    upstream_node: str
    downstream_node: str

    @classmethod
    def from_row(cls, row: Mapping[str, object]) -> "ChainEdge":
        return cls(
            upstream_node=str(row["upstream_node"]).strip(),
            downstream_node=str(row["downstream_node"]).strip(),
        )


@dataclass(frozen=True)
class ChainPath:
    """A resolved upstream/downstream relation between two chain nodes.

    nodes runs from the upstream end to the downstream end, so nodes[0] is the
    upstream party and nodes[-1] is the downstream party. members names which
    side of the pair each end belongs to.
    """

    upstream_node: str
    downstream_node: str
    nodes: tuple[str, ...]
    upstream_member_id: str
    downstream_member_id: str

    @property
    def hops(self) -> int:
        return max(len(self.nodes) - 1, 1)

    @property
    def path_text(self) -> str:
        return " -> ".join(self.nodes)

    def to_evidence(self) -> dict:
        return {
            "upstream_member_id": self.upstream_member_id,
            "downstream_member_id": self.downstream_member_id,
            "upstream_node": self.upstream_node,
            "downstream_node": self.downstream_node,
            "path": list(self.nodes),
            "path_text": self.path_text,
            "hops": self.hops,
        }


class ChainGraph:
    """Adjacency indexes over chain_relation edges.

    edges are interpreted strictly: an edge (A, B) means A is upstream of B.
    The graph therefore answers both directions from a single import, which is
    what acceptance criterion 2 checks.
    """

    def __init__(self, edges: Iterable[ChainEdge] = ()) -> None:
        self._down: dict[str, set[str]] = {}
        self._up: dict[str, set[str]] = {}
        self._edge_count = 0
        for edge in edges:
            self.add_edge(edge)

    @classmethod
    def from_rows(cls, rows: Iterable[Mapping[str, object]]) -> "ChainGraph":
        return cls(ChainEdge.from_row(r) for r in rows)

    def add_edge(self, edge: ChainEdge) -> None:
        """Insert an edge, ignoring blank nodes and self loops (already rejected)."""
        up, down = edge.upstream_node, edge.downstream_node
        if not up or not down or up == down:
            return
        self._down.setdefault(up, set()).add(down)
        self._up.setdefault(down, set()).add(up)
        self._edge_count += 1

    def __len__(self) -> int:
        return self._edge_count

    def nodes(self) -> tuple[str, ...]:
        return tuple(sorted(set(self._down) | set(self._up)))

    def _bfs(self, start: str, goal: str, adjacency: Mapping[str, set[str]], max_hops: int) -> list[str] | None:
        """Shortest node path start -> goal, or None when unreachable within max_hops."""
        if start == goal:
            return None
        if start not in adjacency:
            return None
        seen = {start}
        queue: deque[list[str]] = deque([[start]])
        while queue:
            current = queue.popleft()
            if len(current) - 1 >= max_hops:
                continue
            for nxt in sorted(adjacency.get(current[-1], ())):
                if nxt in seen:
                    continue
                candidate = current + [nxt]
                if nxt == goal:
                    return candidate
                seen.add(nxt)
                queue.append(candidate)
        return None
    
    def find_relation(
        self,
        member_a: str,
        node_a: str | None,
        member_b: str,
        node_b: str | None,
        *,
        max_hops: int = 6,
    ) -> ChainPath | None:
        """Resolve the upstream/downstream relation between two members.

        Returns None when the two chain nodes are not connected in either
        direction. When both directions resolve (a cycle), the shorter path wins
        and the tie is broken deterministically by node code sort order.
        """
        if not node_a or not node_b or node_a == node_b:
            return None
        forward = self._bfs(node_a, node_b, self._down, max_hops)
        backward = self._bfs(node_b, node_a, self._down, max_hops)
        candidates: list[tuple[int, str, list[str], str, str]] = []
        if forward:
            candidates.append((len(forward), node_a, forward, member_a, member_b))
        if backward:
            candidates.append((len(backward), node_b, backward, member_b, member_a))
        if not candidates:
            return None
        candidates.sort(key=lambda c: (c[0], c[1]))
        _, up_node, nodes, up_member, down_member = candidates[0]
        return ChainPath(
            upstream_node=up_node,
            downstream_node=nodes[-1],
            nodes=tuple(nodes),
            upstream_member_id=up_member,
            downstream_member_id=down_member,
        )

    def upstream_of(self, node: str) -> tuple[str, ...]:
        return tuple(sorted(self._up.get(node, ())))

    def downstream_of(self, node: str) -> tuple[str, ...]:
        return tuple(sorted(self._down.get(node, ())))


def build_graph(rows: Sequence[Mapping[str, object]]) -> ChainGraph:
    return ChainGraph.from_rows(rows)
