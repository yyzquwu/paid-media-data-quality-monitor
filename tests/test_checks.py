import tempfile
import unittest
from pathlib import Path

from paid_media_quality.checks import ValidationConfig, validate_csv


class PaidMediaQualityChecksTest(unittest.TestCase):
    project_root = Path(__file__).parents[1]

    def test_sample_file_flags_expected_quality_issues(self):
        sample_path = self.project_root / "data" / "sample_paid_media.csv"
        issues, row_count = validate_csv(
            sample_path,
            ValidationConfig(max_age_days=1, spike_multiplier=3.0, spike_lookback_days=7),
        )

        checks = {issue.check for issue in issues}

        self.assertEqual(row_count, 16)
        self.assertIn("duplicate_grain", checks)
        self.assertIn("negative_spend", checks)
        self.assertIn("zero_impressions_with_spend", checks)
        self.assertIn("missing_or_invalid_date", checks)
        self.assertIn("stale_data", checks)
        self.assertIn("spend_spike", checks)

    def test_clean_recent_file_passes(self):
        path = self.project_root / "data" / "clean_paid_media.csv"
        issues, row_count = validate_csv(path, ValidationConfig(max_age_days=9999))

        self.assertEqual(row_count, 2)
        self.assertEqual(issues, [])

    def test_missing_columns_short_circuits_with_schema_error(self):
        path = self.project_root / "data" / "bad_schema_paid_media.csv"
        issues, row_count = validate_csv(path)

        self.assertEqual(row_count, 0)
        self.assertEqual(len(issues), 1)
        self.assertEqual(issues[0].check, "missing_columns")

    def test_metric_relationships_are_validated(self):
        with tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False) as handle:
            handle.write(
                "date,campaign_id,campaign_name,platform,spend,impressions,clicks,conversions\n"
                "2026-05-01,STRM-999,Metric Relationship Test,Meta,100.00,10,15,20\n"
            )
            path = Path(handle.name)

        try:
            issues, row_count = validate_csv(path, ValidationConfig(max_age_days=10))
        finally:
            path.unlink(missing_ok=True)

        checks = {issue.check for issue in issues}

        self.assertEqual(row_count, 1)
        self.assertIn("clicks_exceed_impressions", checks)
        self.assertIn("conversions_exceed_clicks", checks)


if __name__ == "__main__":
    unittest.main()
