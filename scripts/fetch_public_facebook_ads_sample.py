from __future__ import annotations

import csv
from datetime import date, timedelta
from pathlib import Path
from urllib.request import urlopen


SOURCE_URL = (
    "https://huggingface.co/spaces/Fah/gradio-prediction-conversionrate/"
    "raw/main/KAG_conversion_data.csv"
)
ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "data" / "public_facebook_ads_sample.csv"


def main() -> None:
    with urlopen(SOURCE_URL, timeout=30) as response:
        decoded = response.read().decode("utf-8").splitlines()

    rows = list(csv.DictReader(decoded))

    with OUTPUT.open("w", newline="", encoding="utf-8") as handle:
        fieldnames = [
            "date",
            "campaign_id",
            "campaign_name",
            "platform",
            "spend",
            "impressions",
            "clicks",
            "conversions",
        ]
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()

        base_date = date(2026, 4, 1)
        for index, row in enumerate(rows[:150]):
            report_date = base_date + timedelta(days=index % 30)
            writer.writerow(
                {
                    "date": report_date.isoformat(),
                    "campaign_id": f"META-PUBLIC-{row['xyz_campaign_id']}",
                    "campaign_name": f"Streaming Acquisition {row['xyz_campaign_id']}",
                    "platform": "Meta",
                    "spend": row["Spent"],
                    "impressions": row["Impressions"],
                    "clicks": row["Clicks"],
                    "conversions": row["Total_Conversion"],
                }
            )

    print(f"Wrote validator-ready public Facebook ads sample to {OUTPUT}")


if __name__ == "__main__":
    main()

