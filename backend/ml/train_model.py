"""Compare four models and train the attendance-prediction model.

The API always works WITHOUT a trained model, using the transparent baseline in app/services/analytics.py.
A trained model only ADDS, next to the baseline:
  * a shortage probability  (the best of Logistic Regression, Decision Tree and Random Forest)
  * a predicted end-of-semester %  (Linear Regression)
and the API reports which data it was trained on so nobody mistakes a demo model for a validated one.

Data sources
  1. REAL history (default): subjects whose planned classes are all held. Snapshots after 5, 10, 15 ...
     classes are labelled with how the student actually FINISHED. Needs enough finished histories.
  2. --synthetic N : N simulated students with planted patterns (Monday absentee, Saturday absentee,
     one-subject avoider, declining, improving, irregular, sick spell, regular). Never stored in the
     database. The model is labelled "synthetic - demo only" everywhere it appears.

Run from the backend folder:
    python ml/train_model.py                          # real data
    python ml/train_model.py --synthetic 300          # demo model from simulated students
    python ml/train_model.py --synthetic 300 --export ml/data/synthetic_attendance.csv
The same comparison can be run from the website (Model comparison page, admin).
"""
import argparse
import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import settings  # noqa: E402
from app.services import model_lab, synthetic  # noqa: E402


def _table(meta: dict) -> None:
    print(f"\nData: {meta['data_source']}")
    print(f"Samples: {meta['samples']} snapshots ({meta['train_students']} training / {meta['test_students']} test "
          f"students), shortage share {meta['shortage_share']:.0%}, {meta['cv_folds']}-fold cross-validation\n")
    print(f"{'Model':22} {'CV F1':>7} {'Acc':>6} {'Prec':>6} {'Recall':>6} {'F1':>6} {'AUC':>6} {'MAE':>6}")
    fmt = lambda v: "   -  " if v is None else f"{v:6.3f}" if isinstance(v, float) and v <= 1 else f"{v:6}"  # noqa: E731
    for r in meta["results"]:
        mark = " <- chosen" if r["chosen"] else ""
        print(f"{r['name']:22} {fmt(r['cv_f1']):>7} {fmt(r['accuracy'])} {fmt(r['precision'])} {fmt(r['recall'])} "
              f"{fmt(r['f1'])} {fmt(r['roc_auc'])} {fmt(r['mae'])}{mark}")
    print("\n" + meta["reason"])
    print(meta["regressor_note"])
    for p in meta["by_profile"]:
        print(f"  {p['profile']:17} shortage {p['shortage_rate']:.0%}  flagged {p['flagged_by_model']:.0%}  "
              f"accuracy {p['accuracy']:.0%}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--synthetic", type=int, default=0, help="train on N simulated students (demo only)")
    ap.add_argument("--seed", type=int, default=7, help="random seed for the synthetic students")
    ap.add_argument("--threshold", type=float, default=None, help="attendance threshold (default: app setting)")
    ap.add_argument("--export", default=None, help="also write the synthetic records to this CSV file")
    ap.add_argument("--out", default=str(settings.RISK_MODEL_PATH))
    args = ap.parse_args()

    from app import models  # noqa: F401
    from app.database import Base, SessionLocal, engine
    from app.services import app_settings
    db = SessionLocal()
    try:
        if not args.synthetic:
            Base.metadata.create_all(engine)
        cfg = app_settings.typed(db) if not args.synthetic else {"attendance_threshold": 75.0, "excused_counts_as": "excluded"}
        threshold = args.threshold if args.threshold is not None else cfg["attendance_threshold"]
        if args.export:
            if not args.synthetic:
                sys.exit("--export only works with --synthetic (real records are never exported here).")
            data = synthetic.generate(args.synthetic, args.seed)
            out = Path(args.export)
            out.parent.mkdir(parents=True, exist_ok=True)
            with out.open("w", newline="", encoding="utf-8") as fh:
                w = csv.DictWriter(fh, fieldnames=["synthetic", "student", "profile", "date", "weekday", "subject", "status"])
                w.writeheader()
                w.writerows(synthetic.rows(data))
            print(f"Synthetic records written to {out} (every row is marked synthetic)")
        try:
            meta = model_lab.train("synthetic" if args.synthetic else "real", threshold, Path(args.out), db=db,
                                   n_students=args.synthetic or 0, seed=args.seed, mode=cfg["excused_counts_as"])
        except ValueError as e:
            sys.exit(f"{e}\nKeep using the baseline, or run with --synthetic 300 for a clearly-labelled demo model.")
    finally:
        db.close()
    _table(meta)
    print(f"\nSaved to {args.out}")


if __name__ == "__main__":
    main()
