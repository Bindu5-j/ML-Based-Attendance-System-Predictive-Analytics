import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))

from app.services.passive_liveness import LivenessUnavailable, PassiveLiveness  # noqa: E402


def face(x, y=20, width=40, height=40, problem=None):
    return {"box": [x, y, width, height], "problem": problem}


class PassiveLivenessTests(unittest.TestCase):
    def test_faces_are_tracked_across_detector_order_changes(self):
        frames = [
            [face(10), face(100)],
            [face(102), face(12)],
            [face(14), face(104)],
            [face(106), face(16)],
            [face(18), face(108)],
        ]
        tracks = PassiveLiveness._track_faces(frames)
        self.assertEqual(tracks, [[0, 1, 0, 1, 0], [1, 0, 1, 0, 1]])

    def test_changed_face_count_and_ambiguous_tracking_fail_closed(self):
        self.assertIsNone(PassiveLiveness._track_faces([[face(10)], [face(10), face(100)]]))
        overlapping = [[face(10), face(10)], [face(10), face(10)]]
        self.assertIsNone(PassiveLiveness._track_faces(overlapping))

    def test_missing_model_is_unavailable_not_live(self):
        with tempfile.TemporaryDirectory() as directory:
            engine = PassiveLiveness(Path(directory) / "missing.onnx")
        self.assertFalse(engine.available)
        with self.assertRaises(LivenessUnavailable):
            engine.require()


if __name__ == "__main__":
    unittest.main()
