"""Subtract a complex VNA background trace and plot the result.

Example:
    python background_subtract.py measurement_S11.csv background_S11.csv

The complex background (real and imaginary parts) is interpolated onto the
measurement frequency points when the two frequency axes do not match.
"""

from __future__ import annotations

import argparse
import csv
import re
from collections import defaultdict
from pathlib import Path

import numpy as np


def safe_name(value: str) -> str:
    value = re.sub(r'[<>:"/\\|?*]', "_", value.strip()).rstrip(" .")
    if not value or value in {".", ".."}:
        raise ValueError("Output name must not be empty.")
    return value


def load_captures(path: Path) -> dict[str, np.ndarray]:
    """Read a VNA CSV into timestamp -> frequency/real/imaginary arrays."""
    captures: dict[str, list[tuple[float, float, float]]] = defaultdict(list)
    with path.open(newline="", encoding="utf-8") as file:
        reader = csv.DictReader(file)
        required = {"timestamp_utc", "frequency_hz", "real", "imaginary"}
        if not reader.fieldnames or not required.issubset(reader.fieldnames):
            raise ValueError(
                f"{path} must contain these columns: "
                "timestamp_utc, frequency_hz, real, imaginary"
            )
        for row in reader:
            captures[row["timestamp_utc"]].append(
                (
                    float(row["frequency_hz"]),
                    float(row["real"]),
                    float(row["imaginary"]),
                )
            )
    if not captures:
        raise ValueError(f"No VNA measurements found in {path}")
    return {
        timestamp: np.asarray(points, dtype=float)
        for timestamp, points in captures.items()
    }


def select_capture(
    captures: dict[str, np.ndarray], index: int | None, label: str
) -> tuple[str, np.ndarray]:
    timestamps = sorted(captures)
    if index is None and len(timestamps) > 1:
        print(f"Available {label} captures:")
        for number, timestamp in enumerate(timestamps, start=1):
            print(f"  {number}: {timestamp}")
        answer = input(f"Enter the integer index for the {label}: ").strip()
        if not answer.isdigit():
            raise ValueError("Enter one of the integer indices shown in the list.")
        index = int(answer)
    elif index is None:
        index = 1
    if not 1 <= index <= len(timestamps):
        raise ValueError(f"{label} index must be between 1 and {len(timestamps)}.")
    timestamp = timestamps[index - 1]
    points = captures[timestamp]
    points = points[np.argsort(points[:, 0], kind="stable")]
    frequencies = points[:, 0]
    if np.any(frequencies <= 0):
        raise ValueError(f"{label} contains non-positive frequency values.")
    if np.any(np.diff(frequencies) <= 0):
        raise ValueError(f"{label} has duplicate frequency points.")
    return timestamp, points


def infer_s_parameter(measurement: Path, background: Path, explicit: str | None) -> str:
    allowed = {"S11", "S12", "S21", "S22"}
    if explicit:
        parameter = explicit.upper()
        if parameter not in allowed:
            raise ValueError("S-parameter must be S11, S12, S21, or S22")
        return parameter

    def from_stem(path: Path) -> str | None:
        match = re.search(r"_(S\d\d)$", path.stem, re.IGNORECASE)
        return match.group(1).upper() if match else None

    measurement_parameter = from_stem(measurement)
    background_parameter = from_stem(background)
    if measurement_parameter and background_parameter and measurement_parameter != background_parameter:
        raise ValueError(
            f"Files have different S-parameter suffixes: {measurement_parameter} and "
            f"{background_parameter}. Select matching files or provide --s-parameter."
        )
    return measurement_parameter or background_parameter or "S11"


def capture_label(path: Path) -> str:
    return re.sub(r"_S\d\d$", "", path.stem, flags=re.IGNORECASE)


def subtract_background(
    measurement_path: Path,
    background_path: Path,
    *,
    measurement_index: int | None = None,
    background_index: int | None = None,
) -> tuple[str, np.ndarray, np.ndarray, str]:
    """Return measurement points and complex-subtracted values at its frequencies."""
    measurement_timestamp, measurement = select_capture(
        load_captures(measurement_path), measurement_index, "measurement"
    )
    _, background = select_capture(
        load_captures(background_path), background_index, "background"
    )

    measurement_frequency = measurement[:, 0]
    background_frequency = background[:, 0]
    if (
        measurement_frequency[0] < background_frequency[0]
        or measurement_frequency[-1] > background_frequency[-1]
    ):
        raise ValueError(
            "The background frequency range must cover the full measurement range. "
            f"Measurement: {measurement_frequency[0]:g}–{measurement_frequency[-1]:g} Hz; "
            f"background: {background_frequency[0]:g}–{background_frequency[-1]:g} Hz."
        )

    background_real = np.interp(measurement_frequency, background_frequency, background[:, 1])
    background_imaginary = np.interp(measurement_frequency, background_frequency, background[:, 2])
    subtracted = np.column_stack(
        (measurement[:, 1] - background_real, measurement[:, 2] - background_imaginary)
    )
    return measurement_timestamp, measurement, subtracted, background_path.stem


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("measurement", type=Path, help="VNA measurement CSV to subtract from")
    parser.add_argument("background", type=Path, help="VNA background CSV")
    parser.add_argument("--name", help="Output name; defaults to <measurement>_minus_<background>")
    parser.add_argument("--output-folder", type=Path, help="Output folder (default: measurement folder/background_subtraction)")
    parser.add_argument("--s-parameter", choices=["S11", "S12", "S21", "S22"], help="Override S-parameter inferred from filenames")
    parser.add_argument("--measurement-index", type=int, help="One-based timestamp index if measurement CSV has multiple sweeps")
    parser.add_argument("--background-index", type=int, help="One-based timestamp index if background CSV has multiple sweeps")
    parser.add_argument("--no-plot", action="store_true", help="Write the subtracted CSV without creating plots")
    parser.add_argument("--no-show", action="store_true", help="Save plots without opening plot windows")
    args = parser.parse_args()

    measurement_path = args.measurement.resolve()
    background_path = args.background.resolve()
    if not measurement_path.is_file():
        parser.error(f"Measurement file not found: {measurement_path}")
    if not background_path.is_file():
        parser.error(f"Background file not found: {background_path}")
    try:
        name = safe_name(
            args.name
            or f"{capture_label(measurement_path)}_minus_{capture_label(background_path)}"
        )
        parameter = infer_s_parameter(measurement_path, background_path, args.s_parameter)
        timestamp, measurement, subtracted, background_label = subtract_background(
            measurement_path,
            background_path,
            measurement_index=args.measurement_index,
            background_index=args.background_index,
        )
    except ValueError as exc:
        parser.error(str(exc))

    output_folder = args.output_folder or measurement_path.parent / "background_subtraction"
    output_folder.mkdir(parents=True, exist_ok=True)
    output_csv = output_folder / f"{name}_{parameter}.csv"
    output_images = [
        output_folder / f"{name}_{parameter}_magnitude_db.png",
        output_folder / f"{name}_{parameter}_argand.png",
    ]
    if output_csv.exists() or any(path.exists() for path in output_images):
        parser.error(f"Output already exists for {name!r} in {output_folder}; choose another --name.")

    with output_csv.open("x", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(
            [
                "timestamp_utc",
                "frequency_hz",
                "real",
                "imaginary",
                "measurement_real",
                "measurement_imaginary",
                "background_real",
                "background_imaginary",
            ]
        )
        writer.writerows(
            (
                timestamp,
                frequency,
                delta_real,
                delta_imaginary,
                measurement_real,
                measurement_imaginary,
                measurement_real - delta_real,
                measurement_imaginary - delta_imaginary,
            )
            for (frequency, measurement_real, measurement_imaginary),
            (delta_real, delta_imaginary) in zip(measurement, subtracted)
        )
    print(f"Saved complex-subtracted trace ({len(measurement)} points) to {output_csv}")
    print(f"Background: {background_label}")

    if not args.no_plot:
        from plot_vna_data import plot_vna_argand, plot_vna_data

        plot_title = (
            f"{name} — {parameter} complex background subtraction\n"
            f"Measurement: {measurement_path.name} | Background: {background_path.name}"
        )
        plot_vna_data(
            output_csv,
            value="magnitude_db",
            frequency_unit="GHz",
            output=output_images[0],
            show=not args.no_show,
            s_parameter=parameter,
            plot_title=plot_title,
        )
        plot_vna_argand(
            output_csv,
            s_parameter=parameter,
            measurement_index=1,
            output=output_images[1],
            show=not args.no_show,
            frequency_unit="GHz",
            plot_title=plot_title,
        )
        print(f"Saved magnitude plot to {output_images[0]}")
        print(f"Saved Argand plot to {output_images[1]}")


if __name__ == "__main__":
    main()
