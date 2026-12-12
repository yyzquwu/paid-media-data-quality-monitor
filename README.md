# Paid media CSV quality monitor

I wrote this Python CLI to catch problems in daily campaign exports before they change the numbers in a dashboard. In the sample file, rows 2 and 3 repeat the same Meta campaign on the same day. Summing the file as delivered would add **$1,250** to reported spend.

## Try the sample

Use Python 3.10 or later from the repository root. The checks use only the standard library.

```sh
python -m paid_media_quality.cli data/sample_paid_media.csv
```

I put errors in the [16-row sample](data/sample_paid_media.csv) on purpose. Expect exit code **1** and messages like these.

```text
[error] duplicate_grain row 3: Duplicate campaign/date/platform row for STRM-001 on Meta at 2026-04-25 (first seen on row 2).
[error] negative_spend row 8: Spend cannot be negative. Campaign STRM-002 on TikTok.
```

Row numbers include the header. The freshness warning depends on today's date.

## Check your own export

Supply one row per date, campaign ID and platform. The first line should include all eight columns.

```csv
date,campaign_id,campaign_name,platform,spend,impressions,clicks,conversions
2026-04-25,STRM-001,Spring Originals Launch,Meta,1250.00,185000,2400,315
```

Use `YYYY-MM-DD` dates, numeric spend and integer counts. The duplicate check ignores case in campaign IDs and platform names.

| Severity | What triggers it |
| --- | --- |
| Error | Missing columns, invalid dates or metrics, duplicate keys, negative spend, positive spend with zero impressions, clicks above impressions or conversions above clicks |
| Warning | The file's latest valid date is more than three days old, or spend is at least three times the recent campaign average on that platform |

The spike check needs at least two earlier observations in the seven-day window and an average spend of at least 100. Freshness applies to the file as a whole. One current platform can mask a late feed from another. I’d also review the conversions rule before using this on exports that count multiple events per click or include view-through conversions.

## Use it in a scheduled job

The CLI fails on warnings by default. To keep warnings in the report and fail only on errors, use `--fail-on error`. This example also tightens the age and spend thresholds.

```sh
python -m paid_media_quality.cli data/sample_paid_media.csv \
  --fail-on error --max-age-days 2 \
  --spike-multiplier 2.5 --spike-lookback-days 7 --minimum-spike-baseline 100
```

Exit `0` means no issue reached the configured severity. Exit `1` means at least one did. A missing file or invalid CLI argument returns `2`.

## Data and tests

The main file is synthetic. The [second sample](data/public_facebook_ads_sample.csv) uses 150 records from a [public Facebook ads dataset](https://huggingface.co/spaces/Fah/gradio-prediction-conversionrate/raw/main/KAG_conversion_data.csv). The import script assigns dates and campaign names, so repeated campaign days and stale dates are possible.

```sh
# Refresh the public sample with network access
python scripts/fetch_public_facebook_ads_sample.py
python -m paid_media_quality.cli data/public_facebook_ads_sample.csv --fail-on error

# Run the tests offline
python -m unittest discover -s tests
```

The [validation rules](paid_media_quality/checks.py) and [CLI defaults](paid_media_quality/cli.py) live in separate modules so you can call `validate_csv` directly from Python.
