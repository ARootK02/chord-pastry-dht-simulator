from __future__ import annotations

import unittest

from dht.chord import ChordOverlay
from dht.hash_utils import key_id
from dht.pastry import PastryOverlay, _ring_dist


TEST_ITEMS = [
    ("The Matrix", {"title": "The Matrix", "popularity": 9.0}),
    ("Arrival", {"title": "Arrival", "popularity": 8.4}),
    ("Parasite", {"title": "Parasite", "popularity": 8.8}),
    ("Spirited Away", {"title": "Spirited Away", "popularity": 8.7}),
    ("Blade Runner", {"title": "Blade Runner", "popularity": 8.2}),
]


class ChordTests(unittest.TestCase):
    def test_ring_links_and_routing_owner(self) -> None:
        overlay = ChordOverlay(m=8, seed=11)
        overlay.build(16)

        for index, node in enumerate(overlay.nodes):
            self.assertIs(node.successor, overlay.nodes[(index + 1) % len(overlay.nodes)])
            self.assertIs(node.predecessor, overlay.nodes[(index - 1) % len(overlay.nodes)])

        for kid in range(overlay.mod):
            expected = overlay.successor_of(kid)
            for start in overlay.nodes:
                destination, hops = start.route_to_responsible(kid)
                self.assertIs(destination, expected)
                self.assertGreaterEqual(hops, 0)
                self.assertLess(hops, len(overlay.nodes))

    def test_crud_operations(self) -> None:
        overlay = ChordOverlay(m=8, seed=7)
        overlay.build(12)
        start = overlay.nodes[0]

        original = {"title": "Dune", "popularity": 8.5}
        updated = {"title": "Dune", "popularity": 9.1, "updated": True}

        start.insert("Dune", original)
        result, _ = overlay.nodes[4].lookup("Dune")
        self.assertEqual(result, original)

        overlay.nodes[6].update("Dune", updated)
        result, _ = overlay.nodes[9].lookup("Dune")
        self.assertEqual(result, updated)

        overlay.nodes[2].delete("Dune")
        result, _ = overlay.nodes[10].lookup("Dune")
        self.assertIsNone(result)

    def test_join_and_leave_preserve_loaded_data(self) -> None:
        overlay = ChordOverlay(m=10, seed=3)
        overlay.build(24)
        overlay.bulk_load(TEST_ITEMS)

        overlay.join(bootstrap=overlay.nodes[0])
        self.assertEqual(len(overlay.nodes), 25)
        self._assert_items_available(overlay)

        departing = overlay.nodes[8]
        notifier = overlay.nodes[0] if overlay.nodes[0] is not departing else overlay.nodes[1]
        overlay.leave(node=departing, notifier=notifier)
        self.assertEqual(len(overlay.nodes), 24)
        self._assert_items_available(overlay)

    def _assert_items_available(self, overlay: ChordOverlay) -> None:
        for title, record in TEST_ITEMS:
            for start in overlay.nodes:
                result, _ = start.lookup(title)
                self.assertEqual(result, record)


class PastryTests(unittest.TestCase):
    def test_small_network_routing_is_consistent_and_terminates(self) -> None:
        for network_size in (1, 2, 3, 5, 8, 16, 17, 20):
            with self.subTest(network_size=network_size):
                overlay = PastryOverlay(m=8, b=2, L=16, seed=5)
                overlay.build(network_size)

                for kid in range(overlay.mod):
                    expected = min(
                        overlay.nodes,
                        key=lambda node: (
                            _ring_dist(node.nid, kid, overlay.mod),
                            node.nid,
                        ),
                    )
                    for start in overlay.nodes:
                        destination, hops = start.route(kid)
                        self.assertIs(destination, expected)
                        self.assertGreaterEqual(hops, 0)
                        self.assertLessEqual(hops, len(overlay.nodes))

    def test_leaf_sets_do_not_contain_duplicates(self) -> None:
        for network_size in (2, 3, 8, 16, 17, 32):
            with self.subTest(network_size=network_size):
                overlay = PastryOverlay(m=8, b=2, L=16, seed=2)
                overlay.build(network_size)

                for node in overlay.nodes:
                    leaf_ids = [neighbor.nid for neighbor in node.leaf_smaller]
                    leaf_ids.extend(neighbor.nid for neighbor in node.leaf_larger)
                    self.assertNotIn(node.nid, leaf_ids)
                    self.assertEqual(len(leaf_ids), len(set(leaf_ids)))

    def test_crud_operations(self) -> None:
        overlay = PastryOverlay(m=8, b=2, L=16, seed=13)
        overlay.build(20)
        start = overlay.nodes[0]

        original = {"title": "Dune", "popularity": 8.5}
        updated = {"title": "Dune", "popularity": 9.1, "updated": True}

        start.insert("Dune", original)
        result, _ = overlay.nodes[5].lookup("Dune")
        self.assertEqual(result, original)

        overlay.nodes[9].update("Dune", updated)
        result, _ = overlay.nodes[12].lookup("Dune")
        self.assertEqual(result, updated)

        overlay.nodes[3].delete("Dune")
        result, _ = overlay.nodes[17].lookup("Dune")
        self.assertIsNone(result)

    def test_join_and_leave_preserve_loaded_data(self) -> None:
        overlay = PastryOverlay(m=10, b=2, L=16, seed=17)
        overlay.build(24)
        overlay.bulk_load(TEST_ITEMS)

        overlay.join(bootstrap=overlay.nodes[0])
        self.assertEqual(len(overlay.nodes), 25)
        self._assert_items_available(overlay)

        departing = overlay.nodes[8]
        notifier = overlay.nodes[0] if overlay.nodes[0] is not departing else overlay.nodes[1]
        overlay.leave(node=departing, notifier=notifier)
        self.assertEqual(len(overlay.nodes), 24)
        self._assert_items_available(overlay)

    def _assert_items_available(self, overlay: PastryOverlay) -> None:
        for title, record in TEST_ITEMS:
            expected_id = key_id(title, overlay.m)
            expected_owner = min(
                overlay.nodes,
                key=lambda node: (
                    _ring_dist(node.nid, expected_id, overlay.mod),
                    node.nid,
                ),
            )
            self.assertIn(title, expected_owner.data)

            for start in overlay.nodes:
                result, _ = start.lookup(title)
                self.assertEqual(result, record)


if __name__ == "__main__":
    unittest.main(verbosity=2)
