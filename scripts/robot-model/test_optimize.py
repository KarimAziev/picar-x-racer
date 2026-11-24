"""Geometric regression checks for bounded CAD simplification."""

import unittest

import numpy as np

from optimize import cluster_mesh


class ClusterMeshTest(unittest.TestCase):
    def test_distant_small_parts_keep_their_local_shape(self):
        triangle = np.array([[0, 0, 0], [0, 2, 0], [0, 0, 2]], dtype=float)
        points = np.concatenate([triangle, triangle + [500, 0, 0]])
        mesh = cluster_mesh(points, np.array([[0, 1, 2], [3, 4, 5]]), 0.65)
        self.assertEqual(len(mesh.faces), 2)
        self.assertLess(np.max(mesh.edges_unique_length), 3)
        np.testing.assert_allclose(mesh.bounds, [[0, 0, 0], [500, 2, 2]])

    def test_clustering_removes_degenerate_and_duplicate_faces(self):
        points = np.array([[0, 0, 0], [0.1, 0, 0], [2, 0, 0], [0, 2, 0]])
        mesh = cluster_mesh(points, np.array([[0, 1, 2], [0, 2, 3], [1, 2, 3]]), 0.65)
        self.assertEqual(len(mesh.faces), 1)
        self.assertGreater(mesh.area, 1)


if __name__ == "__main__":
    unittest.main()
