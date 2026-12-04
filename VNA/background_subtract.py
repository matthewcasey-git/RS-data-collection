"""Subtract a VNA background trace and plot the result.

Example:
    python background_subtract.py measurement_S11.csv background_S11.csv

The complex background (real and imaginary parts) is interpolated onto the
measurement frequency points when the two frequency axes do not match.
By default, complex division (measurement / background) is used. Select
``--method complex`` or ``--method magnitude`` for subtraction instead, and
choose ``--scale linear`` or ``--scale db`` for the plotted scalar result.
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
    method: str = "complex",
) -> tuple[str, np.ndarray, np.ndarray, np.ndarray, str]:
    """Return selected measurements and the requested operation at their frequencies."""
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

    if method in {"divide", "complex"}:
        background_real = np.interp(measurement_frequency, background_frequency, background[:, 1])
        background_imaginary = np.interp(measurement_frequency, background_frequency, background[:, 2])
        background_aligned = np.column_stack((background_real, background_imaginary))
        measured_complex = measurement[:, 1] + 1j * measurement[:, 2]
        background_complex = background_real + 1j * background_imaginary
        if method == "divide":
            zero_background = np.flatnonzero(np.abs(background_complex) == 0)
            if zero_background.size:
                frequency = measurement_frequency[zero_background[0]]
                raise ValueError(
                    f"Background S-parameter is zero at {frequency:g} Hz, so complex division is undefined."
                )
            ratio = measured_complex / background_complex
            subtracted = np.column_stack((ratio.real, ratio.imag))
        else:
            delta = measured_complex - background_complex
            subtracted = np.column_stack((delta.real, delta.imag))
    elif method == "magnitude":
        # Interpolate the scalar magnitude itself, so phase never enters the
        # subtraction. These are linear |S| ratios, not dB values.
        background_magnitude = np.hypot(background[:, 1], background[:, 2])
        aligned_magnitude = np.interp(
            measurement_frequency, background_frequency, background_magnitude
        )
        measurement_magnitude = np.hypot(measurement[:, 1], measurement[:, 2])
        background_aligned = np.column_stack((aligned_magnitude, np.zeros_like(aligned_magnitude)))
        subtracted = measurement_magnitude - aligned_magnitude
    else:
        raise ValueError("method must be 'divide', 'complex', or 'magnitude'")
    return measurement_timestamp, measurement, subtracted, background_aligned, background_path.stem


def plot_subtraction_trace(
    csv_path: Path,
    output: Path,
    plot_title: str,
    show: bool,
    method: str,
    scale: str,
) -> None:
    """Plot the selected subtraction result in linear units or dB."""
    import matplotlib
    import matplotlib.pyplot as plt

    with csv_path.open(newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    frequency_ghz = np.asarray([float(row["frequency_hz"]) for row in rows]) / 1e9
    if method == "divide":
        column = "ratio_magnitude_linear" if scale == "linear" else "ratio_magnitude_db"
        ylabel = (
            "Magnitude ratio, |measurement / background| (linear)"
            if scale == "linear"
            else "Magnitude ratio, 20 log10(|measurement / background|) (dB)"
        )
    elif method == "magnitude":
        column = "magnitude_difference_linear" if scale == "linear" else "magnitude_difference_db"
        ylabel = (
            "Magnitude difference, |measurement| − |background| (linear)"
            if scale == "linear"
            else "Magnitude difference, 20 log10(|measurement| / |background|) (dB)"
        )
    else:
        column = "complex_difference_magnitude_linear" if scale == "linear" else "complex_difference_magnitude_db"
        ylabel = (
            "Complex difference magnitude, |measurement − background| (linear)"
            if scale == "linear"
            else "Complex difference magnitude, 20 log10(|measurement − background|) (dB)"
        )
    difference = np.asarray([float(row[column]) for row in rows])

    matplotlib.rc("font", **{"family": "sans-serif", "sans-serif": ["Calibri", "DejaVu Sans"], "size": 10})
    matplotlib.rc("xtick", direction="in", top=True)
    matplotlib.rc("ytick", direction="in", right=True)
    matplotlib.rc("axes", labelpad=0.5)
    plt.rcParams["figure.dpi"] = 100
    fig, ax = plt.subplots(figsize=(12, 7.5))
    ax.plot(frequency_ghz, difference, color="#1769aa", linewidth=1.2)
    if method == "divide":
        ax.axhline(1 if scale == "linear" else 0, color="#555555", linewidth=0.8, alpha=0.7)
    elif method == "magnitude" or scale == "linear":
        ax.axhline(0, color="#555555", linewidth=0.8, alpha=0.7)
    ax.set_xlabel("Frequency (GHz)")
    ax.set_ylabel(ylabel)
    ax.set_title(plot_title, fontsize=10)
    ax.grid(True, alpha=0.2, linewidth=0.5)
    ax.tick_params(which="both", direction="in", top=True, right=True)
    fig.tight_layout()
    fig.savefig(output, dpi=150, bbox_inches="tight")
    if show:
        plt.show()
    else:
        plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("measurement", type=Path, help="VNA measurement CSV")
    parser.add_argument("background", type=Path, help="VNA background CSV")
    parser.add_argument("--name", help="Output name; defaults to <measurement>_minus_<background>")
    parser.add_argument("--output-folder", type=Path, help="Output folder (default: measurement folder/background_subtraction)")
    parser.add_argument("--s-parameter", choices=["S11", "S12", "S21", "S22"], help="Override S-parameter inferred from filenames")
    parser.add_argument("--measurement-index", type=int, help="One-based timestamp index if measurement CSV has multiple sweeps")
    parser.add_argument("--background-index", type=int, help="One-based timestamp index if background CSV has multiple sweeps")
    parser.add_argument(
        "--method", choices=["divide", "complex", "magnitude"], default="divide",
        help="Complex measurement/background ratio (default), complex subtraction, or magnitude subtraction",
    )
    parser.add_argument(
        "--scale", choices=["linear", "db"],
        help="Units for the plotted scalar result (defaults to db for divide/complex, linear for magnitude)",
    )
    parser.add_argument("--no-plot", action="store_true", help="Write the subtracted CSV without creating plots")
    parser.add_argument("--no-show", action="store_true", help="Save plots without opening plot windows")
    args = parser.parse_args()
    scale = args.scale or ("linear" if args.method == "magnitude" else "db")

    measurement_path = args.measurement.resolve()
    background_path = args.background.resolve()
    if not measurement_path.is_file():
        parser.error(f"Measurement file not found: {measurement_path}")
    if not background_path.is_file():
        parser.error(f"Background file not found: {background_path}")
    try:
        default_operation = "over" if args.method == "divide" else "minus"
        name = safe_name(
            args.name
            or f"{capture_label(measurement_path)}_{default_operation}_{capture_label(background_path)}"
        )
        parameter = infer_s_parameter(measurement_path, background_path, args.s_parameter)
        timestamp, measurement, subtracted, background_aligned, background_label = subtract_background(
            measurement_path,
            background_path,
            measurement_index=args.measurement_index,
            background_index=args.background_index,
            method=args.method,
        )
    except ValueError as exc:
        parser.error(str(exc))

    output_folder = args.output_folder or measurement_path.parent / "background_subtraction"
    output_folder.mkdir(parents=True, exist_ok=True)
    output_csv = output_folder / f"{name}_{parameter}_{args.method}_{scale}.csv"
    output_images = [output_folder / f"{name}_{parameter}_{args.method}_{scale}.png"]
    if args.method in {"divide", "complex"}:
        output_images.append(output_folder / f"{name}_{parameter}_{args.method}_argand.png")
    if output_csv.exists() or any(path.exists() for path in output_images):
        parser.error(f"Output already exists for {name!r} in {output_folder}; choose another --name.")

    with output_csv.open("x", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        if args.method == "divide":
            ratio_magnitude_linear = np.hypot(subtracted[:, 0], subtracted[:, 1])
            ratio_magnitude_db = 20 * np.log10(
                np.maximum(ratio_magnitude_linear, np.finfo(float).tiny)
            )
            writer.writerow([
                "timestamp_utc", "frequency_hz", "real", "imaginary",
                "measurement_real", "measurement_imaginary", "background_real",
                "background_imaginary", "ratio_magnitude_linear", "ratio_magnitude_db",
                "ratio_phase_degrees",
            ])
            writer.writerows(
                (
                    timestamp, point[0], ratio_real, ratio_imaginary,
                    point[1], point[2], bg_real, bg_imaginary,
                    ratio_magnitude, ratio_db, np.degrees(np.arctan2(ratio_imaginary, ratio_real)),
                )
                for point, (bg_real, bg_imaginary), (ratio_real, ratio_imaginary),
                ratio_magnitude, ratio_db in zip(
                    measurement, background_aligned, subtracted,
                    ratio_magnitude_linear, ratio_magnitude_db,
                )
            )
        elif args.method == "magnitude":
            writer.writerow([
                "timestamp_utc", "frequency_hz", "measurement_magnitude_linear",
                "background_magnitude_linear", "magnitude_difference_linear",
                "magnitude_difference_db",
            ])
            measurement_magnitude = np.hypot(measurement[:, 1], measurement[:, 2])
            background_magnitude = background_aligned[:, 0]
            magnitude_difference_db = 20 * np.log10(
                np.maximum(measurement_magnitude, np.finfo(float).tiny)
            ) - 20 * np.log10(np.maximum(background_magnitude, np.finfo(float).tiny))
            writer.writerows(
                (
                    timestamp, point[0], measured_mag, bg_mag, delta_linear, delta_db
                )
                for point, measured_mag, bg_mag, delta_linear, delta_db in zip(
                    measurement, measurement_magnitude, background_magnitude,
                    subtracted, magnitude_difference_db,
                )
            )
        else:
            delta_magnitude_linear = np.hypot(subtracted[:, 0], subtracted[:, 1])
            delta_magnitude_db = 20 * np.log10(
                np.maximum(delta_magnitude_linear, np.finfo(float).tiny)
            )
            writer.writerow(
                [
                    "timestamp_utc", "frequency_hz", "real", "imaginary",
                    "measurement_real", "measurement_imaginary", "background_real",
                    "background_imaginary", "complex_difference_magnitude_linear",
                    "complex_difference_magnitude_db",
                ]
            )
            writer.writerows(
                (
                    timestamp, frequency, delta_real, delta_imaginary,
                    measurement_real, measurement_imaginary,
                    measurement_real - delta_real, measurement_imaginary - delta_imaginary,
                    magnitude_linear, magnitude_db,
                )
                for (frequency, measurement_real, measurement_imaginary),
                (delta_real, delta_imaginary), magnitude_linear, magnitude_db in zip(
                    measurement, subtracted, delta_magnitude_linear, delta_magnitude_db
                )
            )
    operation_label = {
        "divide": "complex division",
        "complex": "complex subtraction",
        "magnitude": "magnitude subtraction",
    }[args.method]
    print(f"Saved {operation_label} ({scale} plot units, {len(measurement)} points) to {output_csv}")
    print(f"Background: {background_label}")

    if not args.no_plot:
        operation = (
            f"complex ratio (measurement / background), {scale}"
            if args.method == "divide"
            else f"{operation_label}, {scale}"
        )
        if args.method == "complex":
            operation += " magnitude"
        plot_title = (
            f"{name} — {parameter} {operation}\n"
            f"Measurement: {measurement_path.name} | Background: {background_path.name}"
        )
        plot_subtraction_trace(
            output_csv, output_images[0], plot_title, not args.no_show,
            args.method, scale,
        )
        print(f"Saved {scale} subtraction plot to {output_images[0]}")
        if args.method in {"divide", "complex"}:
            from plot_vna_data import plot_vna_argand

            plot_vna_argand(
                output_csv, s_parameter=parameter, measurement_index=1,
                output=output_images[1], show=not args.no_show,
                frequency_unit="GHz", plot_title=plot_title,
            )
            print(f"Saved Argand plot to {output_images[1]}")


if __name__ == "__main__":
    main()
