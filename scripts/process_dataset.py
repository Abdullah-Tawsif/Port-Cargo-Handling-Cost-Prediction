"""Validate and prepare the raw cargo-cost CSV without fitting any preprocessing."""

import csv
import math
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
RAW_PATH = ROOT / "dataset" / "raw" / "cargo_cost_dataset.csv"
OUTPUT_PATH = ROOT / "dataset" / "processed" / "cargo_cost_processed.csv"

TARGET_COLUMN = "total_handling_cost_bdt"
TEXT_COLUMNS = {
    "cargo_type",
    "cargo_subtype",
    "quantity_unit",
    "operation_type",
    "handling_method",
    "handling_arrangement",
    "shift_type",
}
DROP_COLUMNS = {
    "record_id",
    "synthetic_disruption_factor",
    "other_direct_expenses_bdt",
    "estimated_labour_cost_bdt",
    "estimated_machinery_cost_bdt",
    "estimated_gear_cost_bdt",
    "estimated_fuel_cost_bdt",
    "estimated_electricity_cost_bdt",
}
REEFER_SUBTYPE = "Reefer container"
REEFER_UNIT = "reefer_containers"
OPTIONAL_NUMERIC_COLUMN = "reefer_temperature_c"
REEFER_INDICATOR_COLUMN = "reefer_temperature_applicable"


def process_dataset() -> tuple[int, int]:
    if not RAW_PATH.is_file():
        raise FileNotFoundError(f"Raw dataset not found: {RAW_PATH}")

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with RAW_PATH.open(newline="", encoding="utf-8-sig") as source:
        reader = csv.DictReader(source)
        if reader.fieldnames is None:
            raise ValueError("Raw dataset has no header row.")
        fieldnames = reader.fieldnames
        if len(fieldnames) != len(set(fieldnames)):
            raise ValueError("Raw dataset contains duplicate column names.")

        required_columns = {
            "record_id",
            "cargo_subtype",
            "cargo_quantity",
            "quantity_unit",
            OPTIONAL_NUMERIC_COLUMN,
            TARGET_COLUMN,
            "synthetic_disruption_factor",
            *DROP_COLUMNS,
        }
        missing_columns = required_columns.difference(fieldnames)
        if missing_columns:
            raise ValueError(f"Raw dataset is missing columns: {sorted(missing_columns)}")
        if REEFER_INDICATOR_COLUMN in fieldnames:
            raise ValueError(f"Raw dataset already contains {REEFER_INDICATOR_COLUMN}.")

        output_fields = [name for name in fieldnames if name not in DROP_COLUMNS]
        temp_index = output_fields.index(OPTIONAL_NUMERIC_COLUMN)
        output_fields.insert(temp_index + 1, REEFER_INDICATOR_COLUMN)
        seen_ids: set[str] = set()
        row_count = 0

        with OUTPUT_PATH.open("w", newline="", encoding="utf-8") as destination:
            writer = csv.DictWriter(
                destination, fieldnames=output_fields, lineterminator="\n"
            )
            writer.writeheader()

            for line_number, raw_row in enumerate(reader, start=2):
                if None in raw_row:
                    raise ValueError(f"Unexpected extra values on CSV line {line_number}.")

                row = {
                    name: (raw_row.get(name) or "").strip()
                    for name in fieldnames
                }
                if any(not value for name, value in row.items() if name != OPTIONAL_NUMERIC_COLUMN):
                    raise ValueError(f"Missing required value on CSV line {line_number}.")
                if row["record_id"] in seen_ids:
                    raise ValueError(f"Duplicate record_id on CSV line {line_number}.")
                seen_ids.add(row["record_id"])

                is_reefer = row["cargo_subtype"] == REEFER_SUBTYPE
                if (row["quantity_unit"] == REEFER_UNIT) != is_reefer:
                    raise ValueError(f"Reefer subtype/unit mismatch on CSV line {line_number}.")
                if is_reefer != bool(row[OPTIONAL_NUMERIC_COLUMN]):
                    raise ValueError(
                        f"Reefer temperature applicability mismatch on CSV line {line_number}."
                    )

                processed_row: dict[str, str] = {}
                for name in fieldnames:
                    if name in DROP_COLUMNS:
                        continue
                    value = row[name]
                    if name in TEXT_COLUMNS:
                        processed_row[name] = value
                        continue
                    if not value and name == OPTIONAL_NUMERIC_COLUMN:
                        processed_row[name] = ""
                        continue
                    try:
                        numeric_value = float(value)
                    except ValueError as error:
                        raise ValueError(
                            f"Expected a number in {name!r} on CSV line {line_number}."
                        ) from error
                    if not math.isfinite(numeric_value):
                        raise ValueError(
                            f"Non-finite number in {name!r} on CSV line {line_number}."
                        )
                    if name in {"cargo_quantity", TARGET_COLUMN} and numeric_value <= 0:
                        raise ValueError(
                            f"Expected a positive value in {name!r} on CSV line {line_number}."
                        )
                    processed_row[name] = value

                processed_row[REEFER_INDICATOR_COLUMN] = "1" if is_reefer else "0"
                writer.writerow(processed_row)
                row_count += 1

    if row_count == 0:
        raise ValueError("Raw dataset contains no data rows.")

    print(f"Processed {row_count} rows into {OUTPUT_PATH}")
    print(f"Output columns: {len(output_fields)}")
    return row_count, len(output_fields)


if __name__ == "__main__":
    process_dataset()
