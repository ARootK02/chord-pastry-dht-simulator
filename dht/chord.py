from __future__ import annotations

from dataclasses import dataclass, field
import random
import time
from typing import Dict, Iterable, List, Optional, Tuple

from .hash_utils import key_id, node_id
from .ring_math import in_interval


@dataclass
class ChordNode:
    """A node in a simulated Chord identifier ring."""

    name: str
    nid: int
    m: int
    successor: Optional["ChordNode"] = None
    predecessor: Optional["ChordNode"] = None
    fingers: List[Optional["ChordNode"]] = field(default_factory=list)
    data: Dict[str, List[dict]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.fingers:
            self.fingers = [None] * self.m

    @property
    def mod(self) -> int:
        return 1 << self.m

    def is_responsible_for(self, kid: int) -> bool:
        """Return whether this node owns the given key identifier."""
        if self.predecessor is None:
            return True
        return in_interval(
            kid,
            self.predecessor.nid,
            self.nid,
            self.mod,
            inclusive_left=False,
            inclusive_right=True,
        )

    def closest_preceding_finger(self, kid: int) -> "ChordNode":
        """Return the closest finger that strictly precedes the key."""
        for index in range(self.m - 1, -1, -1):
            finger = self.fingers[index]
            if finger is None:
                continue
            if in_interval(
                finger.nid,
                self.nid,
                kid,
                self.mod,
                inclusive_left=False,
                inclusive_right=False,
            ):
                return finger
        return self

    def route_to_responsible(self, kid: int) -> Tuple["ChordNode", int]:
        """Route to the owner of a key ID and return the hop count."""
        current = self
        hops = 0

        for _ in range(10_000):
            if current.is_responsible_for(kid):
                return current, hops

            next_node = current.closest_preceding_finger(kid)
            if next_node is current:
                next_node = current.successor
            if next_node is None:
                raise RuntimeError("Chord routing reached a node without a successor.")

            current = next_node
            hops += 1

        raise RuntimeError("Chord routing exceeded the safety limit.")

    def lookup(self, title: str) -> Tuple[Optional[dict], int]:
        owner, hops = self.route_to_responsible(key_id(title, self.m))
        bucket = owner.data.get(title)
        return (bucket[0] if bucket else None), hops

    def insert(self, title: str, record: dict) -> int:
        owner, hops = self.route_to_responsible(key_id(title, self.m))
        owner.data.setdefault(title, []).append(record)
        return hops

    def delete(self, title: str) -> int:
        owner, hops = self.route_to_responsible(key_id(title, self.m))
        owner.data.pop(title, None)
        return hops

    def update(self, title: str, record: dict) -> int:
        owner, hops = self.route_to_responsible(key_id(title, self.m))
        owner.data[title] = [record]
        return hops


class ChordOverlay:
    """Manage the nodes and membership operations of a Chord overlay."""

    def __init__(self, *, m: int = 16, seed: int = 0):
        if m <= 0:
            raise ValueError("m must be a positive integer.")

        self.m = m
        self.mod = 1 << m
        self.rng = random.Random(seed)
        self.nodes: List[ChordNode] = []

    def _unique_id(self, base_name: str) -> Tuple[str, int]:
        suffix = 0
        while True:
            name = f"{base_name}-{suffix}"
            nid = node_id(name, self.m)
            if all(node.nid != nid for node in self.nodes):
                return name, nid
            suffix += 1

    def build(self, n: int) -> None:
        """Build a ring of n uniquely identified nodes."""
        if n <= 0:
            raise ValueError("The overlay must contain at least one node.")
        if n > self.mod:
            raise ValueError(
                f"Cannot place {n} unique nodes in a {self.mod}-identifier space."
            )

        self.nodes = []
        for index in range(n):
            name, nid = self._unique_id(f"node{index}")
            self.nodes.append(ChordNode(name=name, nid=nid, m=self.m))

        self.nodes.sort(key=lambda node: node.nid)
        self._relink_ring()
        self._rebuild_all_fingers()

    def _relink_ring(self) -> None:
        if not self.nodes:
            return

        node_count = len(self.nodes)
        for index, node in enumerate(self.nodes):
            node.successor = self.nodes[(index + 1) % node_count]
            node.predecessor = self.nodes[(index - 1) % node_count]

    def successor_of(self, identifier: int) -> ChordNode:
        """Return the first node clockwise at or after an identifier."""
        if not self.nodes:
            raise RuntimeError("Cannot find a successor in an empty overlay.")

        identifier %= self.mod
        low, high = 0, len(self.nodes)
        while low < high:
            middle = (low + high) // 2
            if self.nodes[middle].nid >= identifier:
                high = middle
            else:
                low = middle + 1
        return self.nodes[low % len(self.nodes)]

    def _rebuild_all_fingers(self) -> None:
        for node in self.nodes:
            for index in range(self.m):
                start = (node.nid + (1 << index)) % self.mod
                node.fingers[index] = self.successor_of(start)

    def random_node(self) -> ChordNode:
        if not self.nodes:
            raise RuntimeError("Cannot select a node from an empty overlay.")
        return self.rng.choice(self.nodes)

    def bulk_load(self, items: Iterable[Tuple[str, dict]]) -> None:
        for title, record in items:
            self.random_node().insert(title, record)

    def _transfer_keys_to_new_node(self, new_node: ChordNode) -> int:
        successor = new_node.successor
        predecessor = new_node.predecessor
        if successor is None or predecessor is None:
            return 0

        titles_to_move = [
            title
            for title in successor.data
            if in_interval(
                key_id(title, self.m),
                predecessor.nid,
                new_node.nid,
                self.mod,
                inclusive_left=False,
                inclusive_right=True,
            )
        ]

        for title in titles_to_move:
            new_node.data[title] = successor.data.pop(title)

        return len(titles_to_move)

    def _snapshot_state(self) -> Dict[int, Tuple[int, int, Tuple[int, ...]]]:
        snapshot: Dict[int, Tuple[int, int, Tuple[int, ...]]] = {}
        for node in self.nodes:
            successor_id = node.successor.nid if node.successor is not None else -1
            predecessor_id = (
                node.predecessor.nid if node.predecessor is not None else -1
            )
            finger_ids = tuple(
                finger.nid if finger is not None else -1 for finger in node.fingers
            )
            snapshot[node.nid] = (successor_id, predecessor_id, finger_ids)
        return snapshot

    @staticmethod
    def _count_state_changes(
        before: Dict[int, Tuple[int, int, Tuple[int, ...]]],
        after: Dict[int, Tuple[int, int, Tuple[int, ...]]],
    ) -> int:
        changes = 0

        for nid in before.keys() & after.keys():
            before_successor, before_predecessor, before_fingers = before[nid]
            after_successor, after_predecessor, after_fingers = after[nid]

            changes += int(before_successor != after_successor)
            changes += int(before_predecessor != after_predecessor)
            changes += sum(
                before_finger != after_finger
                for before_finger, after_finger in zip(
                    before_fingers,
                    after_fingers,
                )
            )

        for nid in after.keys() - before.keys():
            successor, predecessor, fingers = after[nid]
            changes += int(successor != -1)
            changes += int(predecessor != -1)
            changes += sum(finger != -1 for finger in fingers)

        return changes

    def join_metrics(
        self,
        bootstrap: Optional[ChordNode] = None,
    ) -> Tuple[int, int, int, float]:
        """Add one node and return routing, maintenance, total, and time metrics."""
        if not self.nodes:
            self.build(1)
            return 0, 0, 0, 0.0
        if len(self.nodes) >= self.mod:
            raise RuntimeError("The Chord identifier space is full.")

        bootstrap = bootstrap or self.random_node()
        if bootstrap not in self.nodes:
            raise ValueError("The bootstrap node does not belong to this overlay.")

        name, nid = self._unique_id(f"node{len(self.nodes)}")
        new_node = ChordNode(name=name, nid=nid, m=self.m)
        before = self._snapshot_state()
        started_at = time.perf_counter()

        successor, routing_hops = bootstrap.route_to_responsible(nid)
        self.nodes.insert(self.nodes.index(successor), new_node)
        self._relink_ring()
        self._rebuild_all_fingers()
        moved_titles = self._transfer_keys_to_new_node(new_node)

        maintenance_messages = (
            self._count_state_changes(before, self._snapshot_state()) + moved_titles
        )
        total_messages = routing_hops + maintenance_messages
        elapsed_ms = (time.perf_counter() - started_at) * 1000.0

        return routing_hops, maintenance_messages, total_messages, elapsed_ms

    def join(self, bootstrap: Optional[ChordNode] = None) -> int:
        _, _, total_messages, _ = self.join_metrics(bootstrap=bootstrap)
        return total_messages

    def leave_metrics(
        self,
        node: Optional[ChordNode] = None,
        *,
        notifier: Optional[ChordNode] = None,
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
        _, routing_hops = notifier.route_to_responsible(node.nid)

        moved_titles = 0
        successor = node.successor
        if successor is not None:
            moved_titles = len(node.data)
            for title, bucket in node.data.items():
                successor.data.setdefault(title, []).extend(bucket)
            node.data.clear()

        self.nodes.remove(node)
        self._relink_ring()
        self._rebuild_all_fingers()

        maintenance_messages = (
            self._count_state_changes(before, self._snapshot_state()) + moved_titles
        )
        total_messages = routing_hops + maintenance_messages
        elapsed_ms = (time.perf_counter() - started_at) * 1000.0

        return routing_hops, maintenance_messages, total_messages, elapsed_ms

    def leave(
        self,
        node: Optional[ChordNode] = None,
        *,
        notifier: Optional[ChordNode] = None,
    ) -> int:
        _, _, total_messages, _ = self.leave_metrics(
            node=node,
            notifier=notifier,
        )
        return total_messages
