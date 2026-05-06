from __future__ import annotations

import argparse
import sys
from pathlib import Path

from paid_media_quality.checks import Issue, ValidationConfig, summarize_issues, validate_csv


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Validate paid media campaign CSVs for common reporting quality issues."
    )
    parser.add_argument("csv_path", type=Path, help="Path to the paid media CSV file.")
    parser.add_argument("--max-age-days", type=int, default=3, help="Warn when latest data is older than this.")
    parser.add_argument(
        "--spike-multiplier",
        type=float,
        default=3.0,
        help="Warn when spend is this many times higher than recent campaign/platform average.",
    )
    parser.add_argument(
        "--spike-lookback-days",
        type=int,
        default=7,
        help="Number of prior days to use for spend spike baselines.",
    )
    parser.add_argument(
        "--minimum-spike-baseline",
        type=float,
        default=100.0,
        help="Minimum recent average spend required before spike detection is applied.",
    )
    parser.add_argument(
        "--fail-on",
        choices=["error", "warning"],
        default="warning",
        help="Exit non-zero on errors only, or on errors and warnings.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    config = ValidationConfig(
        max_age_days=args.max_age_days,
        spike_multiplier=args.spike_multiplier,
        spike_lookback_days=args.spike_lookback_days,
        minimum_spike_baseline=args.minimum_spike_baseline,
    )

    try:
        issues, row_count = validate_csv(args.csv_path, config)
    except FileNotFoundError:
        print(f"CSV file not found: {args.csv_path}", file=sys.stderr)
        return 2

    print_report(issues, row_count)
    return _exit_code(issues, args.fail_on)


def print_report(issues: list[Issue], row_count: int) -> None:
    summary = summarize_issues(issues)

    print("Paid Media Data Quality Report")
    print(f"Rows scanned: {row_count}")
    print(f"Issues found: {len(issues)}")

    if summary:
        print("\nSeverity summary:")
        for severity in ("error", "warning"):
            if summary[severity]:
                print(f"  {severity}: {summary[severity]}")

    if issues:
        print("\nIssues:")
        for issue in issues:
            row_label = f" row {issue.row_number}" if issue.row_number else ""
            print(f"[{issue.severity}] {issue.check}{row_label}: {issue.message}")
    else:
        print("\nNo issues found.")


def _exit_code(issues: list[Issue], fail_on: str) -> int:
    if fail_on == "error":
        return 1 if any(issue.severity == "error" for issue in issues) else 0
    return 1 if issues else 0


if __name__ == "__main__":
    raise SystemExit(main())
