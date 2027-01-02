
import argparse
import json
from datetime import date
from pathlib import Path

from app.services.aoi_parser import parse_aoi
from app.services.sentinel_catalogue import search_sentinel2


def main():
    parser = argparse.ArgumentParser(
        description="Search the CDSE Sentinel-2 L2A catalogue."
    )

    parser.add_argument("--aoi", required=True, help="AOI file path")
    parser.add_argument("--start", required=True, help="Start date YYYY-MM-DD")
    parser.add_argument("--end", required=True, help="End date YYYY-MM-DD")
    parser.add_argument("--output", help="JSON output path")
    parser.add_argument("--max-items", type=int, default=100)

    args = parser.parse_args()

    start_date = date.fromisoformat(args.start)
    end_date = date.fromisoformat(args.end)

    parsed_aoi = parse_aoi(args.aoi)

    result = search_sentinel2(
        aoi_geometry=parsed_aoi.geometry,
        start_date=start_date,
        end_date=end_date,
        max_items=args.max_items,
    )

    output_path = Path(
        args.output or (
            f"data/catalogue_results/"
            f"sentinel2_{args.start}_{args.end}.json"
        )
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)

    with output_path.open("w", encoding="utf-8") as file:
        json.dump(result, file, indent=2, ensure_ascii=False)

    print(f"Products found: {result['result_count']}")
    print(f"Results saved to: {output_path}")


if __name__ == "__main__":
    main()
