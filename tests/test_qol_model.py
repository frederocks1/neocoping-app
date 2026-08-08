import unittest

import numpy as np

from python.qol_model import DEFAULT_LEVELS, predict_qol, threshold_scores
from scripts.export_lookup import compute_probs_for_point


class QolModelTests(unittest.TestCase):
    def setUp(self):
        self.draws = {
            "c": np.array([np.linspace(-3.0, 3.0, 12), np.linspace(-2.8, 3.2, 12)]),
            "jj_centered": np.arange(1, 13) - 6.5,
            "beta_baseline": np.array([0.13, 0.14]),
            "beta_perceived": np.array([-0.006, -0.005]),
            "beta_tnm": np.array([-0.11, -0.10]),
            "beta_chemo": np.array([[0.82, 0.65, 0.49], [0.80, 0.63, 0.47]]),
            "beta_axillary": np.array([-0.32, -0.30]),
            "beta_surgery_common": np.array([-0.94, -0.90]),
            "beta_age_common": np.array([0.012, 0.011]),
            "gamma_surgery_slope": np.array([-0.079, -0.075]),
            "gamma_age_slope": np.array([-0.0043, -0.0041]),
        }
        self.patient = {
            "age": 55,
            "baseline_ghs": 70,
            "perceived_recurrence_risk": 40,
            "chemo_idx": 3,
            "surgery_mast": 1,
            "tnm_stage": 2,
            "axillary_full": 1,
        }

    def test_prediction_matches_existing_exporter(self):
        result = predict_qol(self.draws, **self.patient)
        existing = compute_probs_for_point(
            self.draws,
            age=55,
            baseline=70,
            perceived=40,
            chemo_idx=3,
            surgery_mast=1,
            tnm=2,
            axillary_full=1,
        )

        np.testing.assert_allclose(result["qol_distribution"], existing["qol_distribution"], atol=5e-6)
        self.assertAlmostEqual(result["median"], existing["median"], places=2)
        np.testing.assert_allclose(result["credible_interval"], existing["credible_interval"], atol=0.01)
        self.assertAlmostEqual(float(np.sum(result["qol_distribution"])), 1.0)
        self.assertEqual(len(result["qol_distribution"]), len(DEFAULT_LEVELS))

    def test_every_patient_variable_changes_the_score(self):
        _, baseline_scores = threshold_scores(self.draws, **self.patient)
        alternatives = {
            "age": 60,
            "baseline_ghs": 60,
            "perceived_recurrence_risk": 60,
            "chemo_idx": 2,
            "surgery_mast": 0,
            "tnm_stage": 3,
            "axillary_full": 0,
        }
        for variable, value in alternatives.items():
            changed = {**self.patient, variable: value}
            _, changed_scores = threshold_scores(self.draws, **changed)
            with self.subTest(variable=variable):
                self.assertFalse(np.allclose(baseline_scores, changed_scores))


if __name__ == "__main__":
    unittest.main()