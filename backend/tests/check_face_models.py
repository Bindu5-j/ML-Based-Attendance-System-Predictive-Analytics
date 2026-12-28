"""Check the REAL face models on your own photos (nothing is stored or uploaded).

1. Make a folder with one sub-folder per person (use volunteers who agreed), 3+ photos each:
       face_check/
           person_a/  1.jpg 2.jpg 3.jpg
           person_b/  1.jpg 2.jpg 3.jpg
2. Run from the backend folder:
       python tests/check_face_models.py face_check

It prints how similar photos of the SAME person are (should be above the threshold) and how similar
DIFFERENT people are (should be below it), and how many comparisons each threshold gets right.
Delete the photos afterwards.
"""
import itertools
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import cv2  # noqa: E402
import numpy as np  # noqa: E402

from app.services.face_engine import FaceEngine  # noqa: E402

THRESHOLD = 0.363


def main(folder: str):
    engine = FaceEngine()
    print("Face engine:", engine.status)
    if not engine.available:
        sys.exit(1)
    people: dict[str, list] = {}
    for person_dir in sorted(p for p in Path(folder).iterdir() if p.is_dir()):
        for img_path in sorted(person_dir.iterdir()):
            img = cv2.imread(str(img_path))
            if img is None:
                continue
            faces = engine.analyze(img, min_face_size=40)
            usable = [f for f in faces if f["embedding"] is not None]
            if len(usable) != 1:
                print(f"  skip {img_path.name}: {len(faces)} face(s) found"
                      + (f" ({faces[0]['problem']})" if faces and faces[0]["problem"] else ""))
                continue
            people.setdefault(person_dir.name, []).append(usable[0]["embedding"])
    for name, embs in people.items():
        print(f"{name}: {len(embs)} usable photo(s)")
    if len(people) < 2:
        sys.exit("Need photos of at least 2 people.")

    same = [float(a @ b) for embs in people.values() for a, b in itertools.combinations(embs, 2)]
    diff = [float(a @ b) for (_, e1), (_, e2) in itertools.combinations(people.items(), 2) for a in e1 for b in e2]
    print(f"\nSame person      : {len(same)} pairs, min {min(same):.3f}, mean {np.mean(same):.3f}")
    print(f"Different people : {len(diff)} pairs, max {max(diff):.3f}, mean {np.mean(diff):.3f}")
    for t in (0.30, THRESHOLD, 0.40, 0.45, 0.50):
        ok_same = sum(s >= t for s in same) / len(same) * 100
        ok_diff = sum(d < t for d in diff) / len(diff) * 100
        mark = "  <- default" if t == THRESHOLD else ""
        print(f"threshold {t:.3f}: same-person accepted {ok_same:5.1f}%   different-person rejected {ok_diff:5.1f}%{mark}")
    print("\nThese numbers describe YOUR small photo set only - they are not a general accuracy figure.")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
