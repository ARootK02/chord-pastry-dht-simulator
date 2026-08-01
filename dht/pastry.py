from __future__ import annotations

from dataclasses import dataclass, field
import random
import time
from typing import Dict, Iterable, List, Optional, Tuple

from .hash_utils import key_id, node_id


StateSnapshot = Dict[
    int,
    Tuple[Tuple[int, ...], Tuple[int, ...], Tuple[int, ...]],
]


def _digits(value: int, m: int, b: int) -> List[int]:
    """Represent an m-bit identifier as base-2**b digits."""
    rows = m // b
    mask = (1 << b) - 1
    return [
        (value >> (m - b * (index + 1))) & mask
        for index in range(rows)
    ]


def _prefix_len(first: int, second: int, m: int, b: int) -> int:
    """Return the number of shared leading base-2**b digits."""
    first_digits = _digits(first, m, b)
    second_digits = _digits(second, m, b)

    for index, (left, right) in enumerate(zip(first_digits, second_digits)):
        if left != right:
            return index
    return len(first_digits)


def _ring_dist(first: int, second: int, mod: int) -> int:
    """Return the shortest distance between two identifiers on a ring."""
    clockwise = (second - first) % mod
    return min(clockwise, mod - clockwise)


def _in_interval_open_closed(
    value: int,
    start: int,
    end: int,
    mod: int,
) -> bool:
    """Return whether value belongs to the clockwise interval (start, end]."""
    value %= mod
    start %= mod
    end %= mod

    if start == end:
        return True
    if start < end:
        return start < value <= end
    return value > start or value <= end


@dataclass
class PastryNode:
    """A node in a simulated Pastry overlay."""

    name: str
    nid: int
    m: int
    b: int = 2
    L: int = 16
    leaf_smaller: List["PastryNode"] = field(default_factory=list)
    leaf_larger: List["PastryNode"] = field(default_factory=list)
    routing: List[List[Optional["PastryNode"]]] = field(default_factory=list)
    data: Dict[str, List[dict]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.routing:
            rows = self.m // self.b
            columns = 1 << self.b
            self.routing = [
                [None for _ in range(columns)]
                for _ in range(rows)
            ]

    @property
    def mod(self) -> int:
        return 1 << self.m

    def _leaf_all(self) -> List["PastryNode"]:
        return self.leaf_smaller + [self] + self.leaf_larger

    def _leaf_range(self) -> Optional[Tuple[int, int]]:
        if not self.leaf_smaller and not self.leaf_larger:
            return None

        lower = self.leaf_smaller[-1].nid if self.leaf_smaller else self.nid
        upper = self.leaf_larger[-1].nid if self.leaf_larger else self.nid
        return lower, upper

    def route(self, kid: int) -> Tuple["PastryNode", int]:
        """Route a key ID to the numerically closest reachable node."""
        kid %= self.mod
        current = self
        hops = 0
        visited: set[int] = set()

        while True:
            if current.nid in visited:
                return current, hops
            visited.add(current.nid)

            leaf_candidates = {
                node.nid: node
                for node in current._leaf_all()
            }
            leaf_neighbor_ids = set(leaf_candidates) - {current.nid}

            # In a small overlay, the leaf set contains every other node.
            if len(leaf_neighbor_ids) < current.L:
                destination = min(
                    leaf_candidates.values(),
                    key=lambda node: (
                        _ring_dist(node.nid, kid, current.mod),
                        node.nid,
                    ),
                )
                return destination, hops + int(destination is not current)

            leaf_range = current._leaf_range()
            if kid == current.nid or (
                leaf_range is not None
                and _in_interval_open_closed(
                    kid,
                    leaf_range[0],
                    leaf_range[1],
                    current.mod,
                )
            ):
                destination = min(
                    leaf_candidates.values(),
                    key=lambda node: (
                        _ring_dist(node.nid, kid, current.mod),
                        node.nid,
                    ),
                )
                return destination, hops + int(destination is not current)

            current_prefix = _prefix_len(
                current.nid,
                kid,
                current.m,
                current.b,
            )
            rows = current.m // current.b

            if current_prefix < rows:
                target_digit = _digits(kid, current.m, current.b)[current_prefix]
                exact_match = current.routing[current_prefix][target_digit]

                if (
                    exact_match is not None
                    and exact_match.nid not in visited
                    and _prefix_len(
                        exact_match.nid,
                        kid,
                        current.m,
                        current.b,
                    )
                    > current_prefix
                ):
                    current = exact_match
                    hops += 1
                    continue

            candidates = {
                node.nid: node
                for node in current.leaf_smaller + current.leaf_larger
                if node is not current
            }
            for row in current.routing:
                for node in row:
                    if node is not None and node is not current:
                        candidates[node.nid] = node

            current_score = (
                _ring_dist(current.nid, kid, current.mod),
                current.nid,
            )
            eligible: List[Tuple[Tuple[int, int], int, PastryNode]] = []

            for candidate in candidates.values():
                if candidate.nid in visited:
                    continue

                candidate_prefix = _prefix_len(
                    candidate.nid,
                    kid,
                    current.m,
                    current.b,
                )
                candidate_score = (
                    _ring_dist(candidate.nid, kid, current.mod),
                    candidate.nid,
                )

                if (
                    candidate_prefix >= current_prefix
                    and candidate_score < current_score
                ):
                    eligible.append(
                        (candidate_score, -candidate_prefix, candidate)
                    )

            if not eligible:
                return current, hops

            _, _, current = min(
                eligible,
                key=lambda item: (item[0], item[1]),
            )
            hops += 1

    def lookup(self, title: str) -> Tuple[Optional[dict], int]:
        destination, hops = self.route(key_id(title, self.m))
        bucket = destination.data.get(title)
        return (bucket[0] if bucket else None), hops

    def insert(self, title: str, record: dict) -> int:
        destination, hops = self.route(key_id(title, self.m))
        destination.data.setdefault(title, []).append(record)
        return hops

    def delete(self, title: str) -> int:
        destination, hops = self.route(key_id(title, self.m))
        destination.data.pop(title, None)
        return hops

    def update(self, title: str, record: dict) -> int:
        destination, hops = self.route(key_id(title, self.m))
        destination.data[title] = [record]
        return hops


class PastryOverlay:
    """Manage nodes and membership changes in a simulated Pastry overlay."""

    def __init__(
        self,
        *,
        m: int = 16,
        b: int = 2,
        L: int = 16,
        seed: int = 0,
    ):
        if m <= 0:
            raise ValueError("m must be a positive integer.")
        if b <= 0 or m % b != 0:
            raise ValueError("b must be positive and divide m exactly.")
        if L <= 0 or L % 2 != 0:
            raise ValueError("L must be a positive even integer.")

        self.m = m
        self.b = b
        self.L = L
        self.mod = 1 << m
        self.rng = random.Random(seed)
        self.nodes: List[PastryNode] = []

    def _unique_id(self, base_name: str) -> Tuple[str, int]:
        suffix = 0
        while True:
            name = f"{base_name}-{suffix}"
            nid = node_id(name, self.m)
            if all(node.nid != nid for node in self.nodes):
                return name, nid
            suffix += 1

    def build(self, n: int) -> None:
        """Build an overlay containing n uniquely identified nodes."""
        if n <= 0:
            raise ValueError("The overlay must contain at least one node.")
        if n > self.mod:
            raise ValueError(
                f"Cannot place {n} unique nodes in a {self.mod}-identifier space."
            )

        self.nodes = []
        for index in range(n):
            name, nid = self._unique_id(f"node{index}")
            self.nodes.append(
                PastryNode(
                    name=name,
                    nid=nid,
                    m=self.m,
                    b=self.b,
                    L=self.L,
                )
            )

        self.nodes.sort(key=lambda node: node.nid)
        self._rebuild_state_all()

    def _rebuild_state_all(self) -> None:
        """Rebuild leaf sets and routing tables for every node."""
        node_count = len(self.nodes)
        if node_count == 0:
            return

        rows = self.m // self.b
        columns = 1 << self.b
        total_leaf_nodes = min(self.L, node_count - 1)
        smaller_count = total_leaf_nodes // 2
        larger_count = total_leaf_nodes - smaller_count

        for index, node in enumerate(self.nodes):
            node.leaf_smaller = [
                self.nodes[(index - offset) % node_count]
                for offset in range(1, smaller_count + 1)
            ]
            node.leaf_larger = [
                self.nodes[(index + offset) % node_count]
                for offset in range(1, larger_count + 1)
            ]
            node.routing = [
                [None for _ in range(columns)]
                for _ in range(rows)
            ]

        for node in self.nodes:
            node_digits = _digits(node.nid, self.m, self.b)

            for candidate in self.nodes:
                if candidate is node:
                    continue

                candidate_digits = _digits(candidate.nid, self.m, self.b)
                row = 0
                while (
                    row < rows
                    and candidate_digits[row] == node_digits[row]
                ):
                    row += 1

                if row >= rows:
                    continue

                column = candidate_digits[row]
                existing = node.routing[row][column]
                candidate_score = (
                    _ring_dist(candidate.nid, node.nid, self.mod),
                    candidate.nid,
                )

                if existing is None:
                    node.routing[row][column] = candidate
                    continue

                existing_score = (
                    _ring_dist(existing.nid, node.nid, self.mod),
                    existing.nid,
                )
                if candidate_score < existing_score:
                    node.routing[row][column] = candidate

    def random_node(self) -> PastryNode:
        if not self.nodes:
            raise RuntimeError("Cannot select a node from an empty overlay.")
        return self.rng.choice(self.nodes)

    def bulk_load(self, items: Iterable[Tuple[str, dict]]) -> None:
        for title, record in items:
            self.random_node().insert(title, record)

    def _rebalance_all_data(
        self,
        *,
        start: Optional[PastryNode] = None,
    ) -> int:
        if not self.nodes:
            return 0

        start = start or self.nodes[0]
        if start not in self.nodes:
            raise ValueError("The start node does not belong to this overlay.")

        moves: List[Tuple[PastryNode, PastryNode, str]] = []
        for source in self.nodes:
            for title in list(source.data):
                destination, _ = start.route(key_id(title, self.m))
                if destination is not source:
                    moves.append((source, destination, title))

        moved_titles = 0
        for source, destination, title in moves:
            bucket = source.data.pop(title, None)
            if bucket:
                destination.data.setdefault(title, []).extend(bucket)
                moved_titles += 1

        return moved_titles

    def _snapshot_state(self) -> StateSnapshot:
        snapshot: StateSnapshot = {}
        for node in self.nodes:
            smaller = tuple(neighbor.nid for neighbor in node.leaf_smaller)
            larger = tuple(neighbor.nid for neighbor in node.leaf_larger)
            routing = tuple(
                cell.nid if cell is not None else -1
                for row in node.routing
                for cell in row
            )
            snapshot[node.nid] = (smaller, larger, routing)
        return snapshot

    @staticmethod
    def _count_state_changes(
        before: StateSnapshot,
        after: StateSnapshot,
    ) -> int:
        changes = 0

        for nid in before.keys() & after.keys():
            before_smaller, before_larger, before_routing = before[nid]
            after_smaller, after_larger, after_routing = after[nid]

            changes += PastryOverlay._count_sequence_changes(
                before_smaller,
                after_smaller,
            )
            changes += PastryOverlay._count_sequence_changes(
                before_larger,
                after_larger,
            )
            changes += PastryOverlay._count_sequence_changes(
                before_routing,
                after_routing,
            )

        for nid in after.keys() - before.keys():
            smaller, larger, routing = after[nid]
            changes += len(smaller) + len(larger)
            changes += sum(entry != -1 for entry in routing)

        return changes

    @staticmethod
    def _count_sequence_changes(
        before: Tuple[int, ...],
        after: Tuple[int, ...],
    ) -> int:
        length = max(len(before), len(after))
        return sum(
            (before[index] if index < len(before) else -1)
            != (after[index] if index < len(after) else -1)
            for index in range(length)
        )

    def join_metrics(
        self,
        bootstrap: Optional[PastryNode] = None,
    ) -> Tuple[int, int, int, float]:
        """Add one node and return routing, maintenance, total, and time metrics."""
        if not self.nodes:
            self.build(1)
            return 0, 0, 0, 0.0
        if len(self.nodes) >= self.mod:
            raise RuntimeError("The Pastry identifier space is full.")

        bootstrap = bootstrap or self.random_node()
        if bootstrap not in self.nodes:
            raise ValueError("The bootstrap node does not belong to this overlay.")

        name, nid = self._unique_id(f"node{len(self.nodes)}")
        new_node = PastryNode(
            name=name,
            nid=nid,
            m=self.m,
            b=self.b,
            L=self.L,
        )

        before = self._snapshot_state()
        started_at = time.perf_counter()

        _, routing_hops = bootstrap.route(nid)
        self.nodes.append(new_node)
        self.nodes.sort(key=lambda node: node.nid)
        self._rebuild_state_all()

        after = self._snapshot_state()
        moved_titles = self._rebalance_all_data(start=bootstrap)
        maintenance_messages = (
            self._count_state_changes(before, after) + moved_titles
        )
        total_messages = routing_hops + maintenance_messages
        elapsed_ms = (time.perf_counter() - started_at) * 1000.0

        return routing_hops, maintenance_messages, total_messages, elapsed_ms

    def join(self, bootstrap: Optional[PastryNode] = None) -> int:
        _, _, total_messages, _ = self.join_metrics(bootstrap=bootstrap)
        return total_messages

    def leave_metrics(
        self,
        node: Optional[PastryNode] = None,
        *,
        notifier: Optional[PastryNode] = None,
    ) -> Tuple[int, int, int, float]:
        """Remove one node and return routing, maintenance, total, and time metrics."""
        if len(self.nodes) <= 1:
            return 0, 0, 0, 0.0

        node = node or self.random_node()
        if node not in self.nodes:
            raise ValueError("The departing node does not belong to this overlay.")

        notifier = notifier or self.random_node()
        if notifier not in self.nodes:
            raise ValueError("The notifier node does not belong to this overlay.")
        if notifier is node:
            notifier = next(candidate for candidate in self.nodes if candidate is not node)

        before = self._snapshot_state()
        started_at = time.perf_counter()

        _, routing_hops = notifier.route(node.nid)

        target = next(
            (
                candidate
                for candidate in node.leaf_larger + node.leaf_smaller
                if candidate is not node
            ),
            None,
        )
        moved_before_removal = 0
        if target is not None:
            moved_before_removal = len(node.data)
            for title, bucket in list(node.data.items()):
                target.data.setdefault(title, []).extend(bucket)
            node.data.clear()

        self.nodes.remove(node)
        self.nodes.sort(key=lambda candidate: candidate.nid)
        self._rebuild_state_all()

        after = self._snapshot_state()
        moved_after_removal = self._rebalance_all_data(start=notifier)
        maintenance_messages = (
            self._count_state_changes(before, after)
            + moved_before_removal
            + moved_after_removal
        )
        total_messages = routing_hops + maintenance_messages
        elapsed_ms = (time.perf_counter() - started_at) * 1000.0

        return routing_hops, maintenance_messages, total_messages, elapsed_ms

    def leave(
        self,
        node: Optional[PastryNode] = None,
        *,
        notifier: Optional[PastryNode] = None,
    ) -> int:
        _, _, total_messages, _ = self.leave_metrics(
            node=node,
            notifier=notifier,
        )
        return total_messages
