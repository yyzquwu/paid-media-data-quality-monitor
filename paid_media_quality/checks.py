from __future__ import annotations

import csv
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from statistics import mean
from typing import Iterable


REQUIRED_COLUMNS = {
    "date",
    "campaign_id",
    "campaign_name",
    "platform",
    "spend",
    "impressions",
    "clicks",
    "conversions",
}


@dataclass(frozen=True)
class ValidationConfig:
    max_age_days: int = 3
    spike_multiplier: float = 3.0
    spike_lookback_days: int = 7
    minimum_spike_baseline: float = 100.0


@dataclass(frozen=True)
class Issue:
    severity: str
    check: str
    message: str
    row_number: int | None = None
    campaign_id: str | None = None
    platform: str | None = None
    report_date: date | None = None


@dataclass(frozen=True)
class ParsedRow:
    row_number: int
    raw: dict[str, str]
    report_date: date | None
    campaign_id: str
    campaign_name: str
    platform: str
    spend: float | None
    impressions: int | None
    clicks: int | None
    conversions: int | None


def validate_csv(path: str | Path, config: ValidationConfig | None = None) -> tuple[list[Issue], int]:
    """Validate a paid media CSV and return issues plus scanned row count."""
    config = config or ValidationConfig()
    csv_path = Path(path)

    with csv_path.open(newline="", encoding="utf-8") as file:
        reader = csv.DictReader(file)
        missing_columns = REQUIRED_COLUMNS - set(reader.fieldnames or [])
        if missing_columns:
            issues = [
                Issue(
                    severity="error",
                    check="missing_columns",
                    message=f"CSV is missing required columns: {', '.join(sorted(missing_columns))}.",
                )
            ]
            return issues, 0

        rows = [_parse_row(row, row_number=index) for index, row in enumerate(reader, start=2)]

    issues = []
    issues.extend(_row_level_checks(rows))
    issues.extend(_duplicate_grain_checks(rows))
    issues.extend(_stale_data_checks(rows, config))
    issues.extend(_spend_spike_checks(rows, config))
    return sorted(issues, key=_issue_sort_key), len(rows)


def summarize_issues(issues: Iterable[Issue]) -> Counter:
    return Counter(issue.severity for issue in issues)


def _parse_row(row: dict[str, str], row_number: int) -> ParsedRow:
    return ParsedRow(
        row_number=row_number,
        raw=row,
        report_date=_parse_date(row.get("date", "")),
        campaign_id=(row.get("campaign_id") or "").strip(),
        campaign_name=(row.get("campaign_name") or "").strip(),
        platform=(row.get("platform") or "").strip(),
        spend=_parse_float(row.get("spend", "")),
        impressions=_parse_int(row.get("impressions", "")),
        clicks=_parse_int(row.get("clicks", "")),
        conversions=_parse_int(row.get("conversions", "")),
    )


def _row_level_checks(rows: list[ParsedRow]) -> list[Issue]:
    issues = []
    for row in rows:
        if row.report_date is None:
            issues.append(
                Issue(
                    severity="error",
                    check="missing_or_invalid_date",
                    message="Date is required and must use YYYY-MM-DD format.",
                    row_number=row.row_number,
                    campaign_id=row.campaign_id or None,
                    platform=row.platform or None,
                )
            )

        if row.spend is None:
            issues.append(_metric_issue(row, "invalid_spend", "Spend must be numeric."))
        elif row.spend < 0:
            issues.append(_metric_issue(row, "negative_spend", "Spend cannot be negative."))

        if row.impressions is None:
            issues.append(_metric_issue(row, "invalid_impressions", "Impressions must be an integer."))
        elif row.spend is not None and row.spend > 0 and row.impressions == 0:
            issues.append(
                _metric_issue(
                    row,
                    "zero_impressions_with_spend",
                    "Spend was recorded while impressions were zero.",
                )
            )

        if row.clicks is None:
            issues.append(_metric_issue(row, "invalid_clicks", "Clicks must be an integer."))
        elif row.impressions is not None and row.clicks > row.impressions:
            issues.append(_metric_issue(row, "clicks_exceed_impressions", "Clicks cannot exceed impressions."))

        if row.conversions is None:
            issues.append(_metric_issue(row, "invalid_conversions", "Conversions must be an integer."))
        elif row.clicks is not None and row.conversions > row.clicks:
            issues.append(_metric_issue(row, "conversions_exceed_clicks", "Conversions cannot exceed clicks."))

    return issues


def _duplicate_grain_checks(rows: list[ParsedRow]) -> list[Issue]:
    seen: dict[tuple[date, str, str], ParsedRow] = {}
    issues = []

    for row in rows:
        if not row.report_date or not row.campaign_id or not row.platform:
            continue

        grain = (row.report_date, row.campaign_id.lower(), row.platform.lower())
        if grain in seen:
            first_row = seen[grain]
            issues.append(
                Issue(
                    severity="error",
                    check="duplicate_grain",
                    message=(
                        "Duplicate campaign/date/platform row for "
                        f"{row.campaign_id} on {row.platform} at {row.report_date.isoformat()} "
                        f"(first seen on row {first_row.row_number})."
                    ),
                    row_number=row.row_number,
                    campaign_id=row.campaign_id,
                    platform=row.platform,
                    report_date=row.report_date,
                )
            )
        else:
            seen[grain] = row

    return issues


def _stale_data_checks(rows: list[ParsedRow], config: ValidationConfig) -> list[Issue]:
    valid_dates = [row.report_date for row in rows if row.report_date is not None]
    if not valid_dates:
        return []

    latest_date = max(valid_dates)
    today = date.today()
    age_days = (today - latest_date).days

    if age_days <= config.max_age_days:
        return []

    return [
        Issue(
            severity="warning",
            check="stale_data",
            message=(
                f"Latest report date is {latest_date.isoformat()}, which is {age_days} days old. "
                f"Expected data within {config.max_age_days} days."
            ),
            report_date=latest_date,
        )
    ]


def _spend_spike_checks(rows: list[ParsedRow], config: ValidationConfig) -> list[Issue]:
    issues = []
    grouped: dict[tuple[str, str], list[ParsedRow]] = defaultdict(list)

    for row in rows:
        if row.report_date and row.spend is not None and row.spend >= 0 and row.campaign_id and row.platform:
            grouped[(row.campaign_id.lower(), row.platform.lower())].append(row)

    for campaign_platform_rows in grouped.values():
        ordered_rows = sorted(campaign_platform_rows, key=lambda item: (item.report_date, item.row_number))
        for index, row in enumerate(ordered_rows):
            lookback_start = row.report_date.toordinal() - config.spike_lookback_days
            prior_spend = [
                previous.spend
                for previous in ordered_rows[:index]
                if previous.report_date.toordinal() >= lookback_start and previous.spend is not None
            ]

            if len(prior_spend) < 2:
                continue

            baseline = mean(prior_spend)
            if baseline < config.minimum_spike_baseline:
                continue

            if row.spend and row.spend >= baseline * config.spike_multiplier:
                issues.append(
                    Issue(
                        severity="warning",
                        check="spend_spike",
                        message=(
                            f"Spend of {row.spend:.2f} is at least {config.spike_multiplier:.1f}x "
                            f"the recent average of {baseline:.2f} for this campaign/platform."
                        ),
                        row_number=row.row_number,
                        campaign_id=row.campaign_id,
                        platform=row.platform,
                        report_date=row.report_date,
                    )
                )

    return issues


def _metric_issue(row: ParsedRow, check: str, message: str) -> Issue:
    return Issue(
        severity="error",
        check=check,
        message=f"{message} Campaign {row.campaign_id or '<missing>'} on {row.platform or '<missing>'}.",
        row_number=row.row_number,
        campaign_id=row.campaign_id or None,
        platform=row.platform or None,
        report_date=row.report_date,
    )


def _parse_date(value: str) -> date | None:
    value = value.strip()
    if not value:
        return None

    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        return None


def _parse_float(value: str) -> float | None:
    try:
        return float(value.strip())
    except (AttributeError, ValueError):
        return None


def _parse_int(value: str) -> int | None:
    try:
        parsed = float(value.strip())
    except (AttributeError, ValueError):
        return None

    if not parsed.is_integer():
        return None
    return int(parsed)


def _issue_sort_key(issue: Issue) -> tuple[int, int, str]:
    severity_rank = {"error": 0, "warning": 1}
    return (severity_rank.get(issue.severity, 9), issue.row_number or 0, issue.check)
