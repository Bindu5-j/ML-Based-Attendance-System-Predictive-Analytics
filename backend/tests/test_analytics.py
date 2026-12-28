"""Unit tests for pattern analysis, the synthetic dataset and the model comparison.

Run from the backend folder:   python -m unittest tests.test_analytics -v
"""
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import tests  # noqa: E402,F401  (temporary database etc. before the app is imported)

from app.services import analytics, model_lab, patterns, synthetic  # noqa: E402

MON = date(2026, 1, 5)  # a Monday


def week_records(weeks, absent_if):
    """Mon/Wed/Fri classes of two subjects for `weeks` weeks; absent_if(date, code) decides absences."""
    out = []
    for w in range(weeks):
        for wd in (0, 2, 4):
            d = MON + timedelta(days=7 * w + wd)
            for code in ("S1", "S2"):
                out.append((d, code, "Subject " + code, "absent" if absent_if(d, code) else "present"))
    return out


def kinds(res):
    return {(f["type"], f.get("weekday"), f.get("subject_code")) for f in res["findings"]}


class Patterns(unittest.TestCase):
    def test_regular_student_has_no_findings(self):
        self.assertEqual(patterns.analyse(week_records(4, lambda d, c: False))["findings"], [])

    def test_monday_pattern(self):
        res = patterns.analyse(week_records(4, lambda d, c: d.weekday() == 0))
        self.assertIn(("weekday", 0, None), kinds(res))
        f = next(f for f in res["findings"] if f["type"] == "weekday")
        self.assertEqual(f["strength"], "strong")
        self.assertIn("8 of 8 Monday classes (100%)", f["detail"])

    def test_subject_pattern(self):
        res = patterns.analyse(week_records(4, lambda d, c: c == "S2" and d.weekday() != 4))
        self.assertIn(("subject", None, "S2"), kinds(res))
        self.assertNotIn("weekday", {k[0] for k in kinds(res)})

    def test_subject_taught_on_one_day_is_not_a_weekday_pattern(self):
        recs = [(d, c, n, st) for d, c, n, st in week_records(4, lambda d, c: False) if not (c == "S2" and d.weekday() != 0)]
        recs = [(d, c, n, "absent" if c == "S2" else st) for d, c, n, st in recs]  # S2 only on Mondays, always missed
        found = kinds(patterns.analyse(recs))
        self.assertIn(("subject", None, "S2"), found)
        self.assertNotIn("weekday", {k[0] for k in found})

    def test_too_few_classes_is_not_a_pattern(self):
        res = patterns.analyse(week_records(1, lambda d, c: d.weekday() == 0))  # only 2 Monday classes
        self.assertNotIn("weekday", {k[0] for k in kinds(res)})

    def test_chance_excess_is_not_a_pattern(self):
        # one class a day; 4 of 10 Fridays missed vs 4 of 40 other days: 40% and 30 points more, but with
        # 10 Fridays that happens by chance about 1 time in 40 -> not reported (needs p < 0.01)
        recs = []
        for w in range(10):
            for wd in range(5):
                d = MON + timedelta(days=7 * w + wd)
                miss = (wd == 4 and w < 4) or (wd == 1 and w < 4)
                recs.append((d, "S1", "Subject S1", "absent" if miss else "present"))
        self.assertGreater(patterns.chance(4, 10, 0.1), 0.01)
        self.assertEqual(patterns.analyse(recs)["findings"], [])

    def test_chance(self):
        self.assertAlmostEqual(patterns.chance(0, 5, 0.3), 1.0)
        self.assertAlmostEqual(patterns.chance(3, 3, 0.5), 0.125)
        self.assertLess(patterns.chance(8, 10, 0.1), 1e-6)

    def test_single_class_days_are_not_whole_days(self):
        recs = [(MON + timedelta(days=i), "S1", "Subject S1", "absent" if i % 3 == 0 else "present") for i in range(30)]
        self.assertNotIn("repeated", {f["type"] for f in patterns.analyse(recs)["findings"]})

    def test_excused_absences_are_ignored(self):
        recs = [(d, c, n, "excused" if s == "absent" else s) for d, c, n, s in
                week_records(4, lambda d, c: d.weekday() == 0)]
        self.assertEqual(patterns.analyse(recs)["findings"], [])

    def test_whole_days_and_streak(self):
        res = patterns.analyse(week_records(4, lambda d, c: d >= MON + timedelta(days=16)))
        self.assertIn("repeated", {k[0] for k in kinds(res)})
        streak = next(f for f in res["findings"] if f["type"] == "streak")
        self.assertEqual(streak["title"], "Absent for the last 10 classes in a row")  # Wed+Fri of week 3, all of week 4

    def test_weekday_gap_feature(self):
        items = [(0, "absent")] * 4 + [(2, "present")] * 4
        self.assertAlmostEqual(patterns.weekday_gap(items), 0.5)
        self.assertEqual(patterns.weekday_gap([(0, "present")] * 6), 0.0)
        self.assertEqual(patterns.weekday_gap([]), 0.0)


class SyntheticData(unittest.TestCase):
    def test_deterministic_and_labelled(self):
        a, b = synthetic.generate(30, seed=3), synthetic.generate(30, seed=3)
        self.assertEqual([s["statuses"] for s in a["students"]], [s["statuses"] for s in b["students"]])
        self.assertTrue(a["synthetic"])
        self.assertTrue(all(s["id"].startswith("SYN-") for s in a["students"]))
        self.assertTrue(all(r["synthetic"] for r in synthetic.rows(synthetic.generate(8))))
        self.assertEqual({s["profile"] for s in a["students"][:8]}, set(synthetic.PROFILES))

    def test_planted_patterns_are_found(self):
        data = synthetic.generate(160, seed=11)
        hits = {"monday_absentee": [], "weekend_absentee": [], "subject_avoider": [], "regular": []}
        for s in data["students"]:
            if s["profile"] not in hits:
                continue
            k = kinds(patterns.analyse(synthetic.records(data, s)))
            hits[s["profile"]].append({"monday_absentee": ("weekday", 0, None) in k,
                                       "weekend_absentee": ("weekday", 5, None) in k,
                                       "subject_avoider": ("subject", None, s["avoided_subject"]) in k,
                                       "regular": not k}[s["profile"]])
        for profile, found in hits.items():
            self.assertGreaterEqual(sum(found) / len(found), 0.9, profile)

    def test_calendar(self):
        cal = synthetic.calendar()
        self.assertEqual(len(cal), synthetic.WEEKS * 20)
        self.assertNotIn(6, {d.weekday() for d, _ in cal})  # no Sunday classes


class ModelComparison(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.path = Path(cls.tmp) / "model.joblib"
        cls.meta = model_lab.train("synthetic", 75.0, cls.path, n_students=80, seed=5)

    def test_all_models_compared_and_one_chosen(self):
        keys = [r["key"] for r in self.meta["results"]]
        self.assertEqual(keys, ["baseline", "linear_regression", "logistic_regression", "decision_tree", "random_forest"])
        chosen = [r for r in self.meta["results"] if r["chosen"]]
        self.assertEqual(len(chosen), 1)
        self.assertEqual(chosen[0]["key"], self.meta["chosen"])
        best_cv = max(r["cv_f1"] for r in self.meta["results"] if r["key"] in model_lab.CLASSIFIERS)
        self.assertEqual(chosen[0]["cv_f1"], best_cv)
        for r in self.meta["results"]:
            self.assertTrue(0 <= r["accuracy"] <= 1 and 0 <= r["f1"] <= 1)

    def test_students_are_not_split_across_train_and_test(self):
        self.assertEqual(self.meta["train_students"] + self.meta["test_students"], 80)
        self.assertEqual(self.meta["train_samples"] + self.meta["test_samples"], self.meta["samples"])

    def test_labelled_synthetic(self):
        self.assertTrue(self.meta["synthetic"])
        self.assertTrue(self.meta["data_source"].startswith("synthetic - demo only"))
        self.assertTrue(self.meta["by_profile"])
        self.assertLessEqual({p["profile"] for p in self.meta["by_profile"]}, set(synthetic.PROFILES))

    def test_model_learns_something(self):
        lin = next(r for r in self.meta["results"] if r["key"] == "linear_regression")
        self.assertLess(lin["mae"], 15)
        chosen = next(r for r in self.meta["results"] if r["chosen"])
        self.assertGreater(chosen["roc_auc"], 0.75)

    def test_saved_bundle_predicts(self):
        import joblib
        b = joblib.load(self.path)
        self.assertEqual(b["version"], 2)
        good = model_lab.features(95, 1.0, 0, 0.5, 0.0)
        bad = model_lab.features(55, 0.2, 4, 0.5, 0.3)
        p_good = b["classifier"].predict_proba([good])[0][1]
        p_bad = b["classifier"].predict_proba([bad])[0][1]
        self.assertLess(p_good, p_bad)
        self.assertLess(b["regressor"].predict([bad])[0], b["regressor"].predict([good])[0])

    def test_not_enough_data_is_refused(self):
        with self.assertRaises(ValueError):
            model_lab.train("synthetic", 75.0, Path(self.tmp) / "x.joblib", n_students=3)

    def test_old_model_files_still_work(self):
        import joblib
        from sklearn.linear_model import LogisticRegression
        old = LogisticRegression().fit([[0.9, 0.9, 0, 0.5], [0.5, 0.3, 0.4, 0.5]] * 5, [0, 1] * 5)
        path = Path(self.tmp) / "old.joblib"
        joblib.dump({"model": old, "meta": {"data_source": "historical"}}, path)
        orig = analytics.settings.RISK_MODEL_PATH
        try:
            analytics.settings.RISK_MODEL_PATH = path
            prob, pred = analytics._predict(analytics.load_bundle(), model_lab.features(60, 0.4, 2, 0.5, 0.1))
            self.assertTrue(0 <= prob <= 1)
            self.assertIsNone(pred)  # old files have no regressor
        finally:
            analytics.settings.RISK_MODEL_PATH = orig
            analytics._MODEL_CACHE.update(mtime=None, model=None, meta=None)


if __name__ == "__main__":
    unittest.main(verbosity=2)
