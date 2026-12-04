"""Plot sweeps saved by vna_recorder.py."""

from __future__ import annotations

import argparse
import csv
from collections import defaultdict
from pathlib import Path

import matplotlib.pyplot as plt
import matplotlib
from matplotlib.collections import LineCollection
from matplotlib.colors import Normalize
from matplotlib.patches import Circle
import numpy as np
import re


def _select_collection_timestamp(
    timestamps: list[str], measurement_index: int | None
) -> str:
    """Select one timestamp using a one-based integer index."""
    if measurement_index is None:
        if len(timestamps) == 1:
            measurement_index = 1
        else:
            print("Available data collections:")
            for index, value in enumerate(timestamps, start=1):
                print(f"  {index}: {value}")
            choice = input("Enter collection index: ").strip()
            if not choice.isdigit():
                raise ValueError("Enter the integer index shown beside the collection.")
            measurement_index = int(choice)
    if not 1 <= measurement_index <= len(timestamps):
        raise ValueError(
            f"Collection index must be between 1 and {len(timestamps)}."
        )
    return timestamps[measurement_index - 1]


def plot_vna_data(
    csv_path: str | Path,
    value: str = "magnitude",
    frequency_unit: str = "MHz",
    output: str | Path | None = None,
    show: bool = True,
    s_parameter: str | None = None,
    phase_unit: str = "degrees",
    max_sweeps: int | None = 12,
    selection: str = "evenly_spaced",
    plot_title: str | None = None,
) -> None:
    """Plot all timestamped VNA sweeps using a cool-to-warm color scale.

    ``value`` can be ``magnitude``, ``magnitude_db``, ``phase``,
    ``unwrapped_phase``, ``real``, or ``imaginary``.
    """
    path = Path(csv_path)
    if s_parameter is not None:
        parameter = s_parameter.upper()
        if parameter not in {"S11", "S12", "S21", "S22"}:
            raise ValueError("s_parameter must be S11, S12, S21, or S22")
        if path.is_dir():
            path = path / f"{parameter}.csv"
        elif not path.exists():
            path = path.with_name(f"{path.stem}_{parameter}{path.suffix or '.csv'}")
    scale = {"Hz": 1.0, "kHz": 1e3, "MHz": 1e6, "GHz": 1e9}
    if frequency_unit not in scale:
        raise ValueError("frequency_unit must be Hz, kHz, MHz, or GHz")
    if phase_unit not in {"degrees", "radians"}:
        raise ValueError("phase_unit must be degrees or radians")

    sweeps: dict[str, list[tuple[float, float, float]]] = defaultdict(list)
    with path.open(newline="", encoding="utf-8") as csv_file:
        reader = csv.DictReader(csv_file)
        required = {"timestamp_utc", "frequency_hz", "real", "imaginary"}
        if not reader.fieldnames or not required.issubset(reader.fieldnames):
            raise ValueError(f"{path} is missing required columns: {', '.join(sorted(required))}")
        for row in reader:
            sweeps[row["timestamp_utc"]].append(
                (float(row["frequency_hz"]), float(row["real"]), float(row["imaginary"]))
            )
    if not sweeps:
        raise ValueError(f"No measurements found in {path}")

    timestamps = sorted(sweeps)
    if max_sweeps is not None:
        if max_sweeps < 1:
            raise ValueError("max_sweeps must be positive")
        if len(timestamps) > max_sweeps:
            if selection == "latest":
                timestamps = timestamps[-max_sweeps:]
            elif selection == "evenly_spaced":
                indices = np.linspace(0, len(timestamps) - 1, max_sweeps).round().astype(int)
                timestamps = [timestamps[i] for i in indices]
            else:
                raise ValueError("selection must be evenly_spaced or latest")
    cmap = plt.get_cmap("coolwarm")
    # Match the compact, publication-style axes from the supplied example.
    matplotlib.rc("font", **{"family": "sans-serif", "sans-serif": ["Calibri", "DejaVu Sans"], "size": 10})
    matplotlib.rc("xtick", direction="in", top=True)
    matplotlib.rc("ytick", direction="in", right=True)
    matplotlib.rc("axes", labelpad=0.5)
    plt.rcParams["figure.dpi"] = 100
    plt.rcParams["image.cmap"] = "coolwarm"
    figwidth = 12
    figh = 7.5
    colors = cmap(np.linspace(0.05, 0.95, max(len(timestamps), 2)))
    fig, ax = plt.subplots(figsize=(figwidth, figh))

    for index, timestamp in enumerate(timestamps):
        points = np.asarray(sweeps[timestamp], dtype=float)
        frequency = points[:, 0] / scale[frequency_unit]
        real, imaginary = points[:, 1], points[:, 2]
        if value == "magnitude":
            y = np.hypot(real, imaginary)
            ylabel = "Magnitude"
        elif value == "magnitude_db":
            y = 20 * np.log10(np.maximum(np.hypot(real, imaginary), np.finfo(float).tiny))
            ylabel = "Magnitude (dB)"
        elif value in {"phase", "unwrapped_phase"}:
            y = np.angle(real + 1j * imaginary)
            if value == "unwrapped_phase":
                y = np.unwrap(y)
            if phase_unit == "degrees":
                y = np.degrees(y)
                ylabel = "Phase (degrees)" if value == "phase" else "Unwrapped phase (degrees)"
            else:
                ylabel = "Phase (radians)" if value == "phase" else "Unwrapped phase (radians)"
        elif value == "real":
            y, ylabel = real, "Real"
        elif value == "imaginary":
            y, ylabel = imaginary, "Imaginary"
        else:
            raise ValueError("value must be magnitude, magnitude_db, real, or imaginary")
        label = timestamp.replace("T", " ")[:19]
        ax.plot(frequency, y, color=colors[index], linewidth=1.1, label=label)

    ax.set_xlabel(f"Frequency ({frequency_unit})")
    ax.set_ylabel(ylabel)
    if plot_title:
        display_title = plot_title
    elif len(timestamps) == 1:
        capture_name = path.stem
        if s_parameter and capture_name.upper().endswith(f"_{s_parameter.upper()}"):
            capture_name = capture_name[: -(len(s_parameter) + 1)]
        display_title = f"{capture_name} — {s_parameter.upper()}" if s_parameter else capture_name
    else:
        parameter_label = f"{s_parameter.upper()} " if s_parameter else "VNA trace "
        display_title = f"{parameter_label}over time ({len(timestamps)} sweeps)"
    ax.set_title(display_title, fontsize=10)
    ax.grid(True, alpha=0.2, linewidth=0.5)
    ax.tick_params(which="both", direction="in", top=True, right=True)
    if timestamps:
        ax.legend(title="UTC", fontsize=6, title_fontsize=7, frameon=False,
                  loc="best", ncol=1 if len(timestamps) < 8 else 2)

    fig.tight_layout()
    if output is not None:
        fig.savefig(output, dpi=150, bbox_inches="tight")
    if show:
        plt.show()
    else:
        plt.close(fig)


def plot_vna_folder(
    folder: str | Path,
    s_parameter: str = "S11",
    value: str = "magnitude_db",
    frequency_unit: str = "GHz",
    output: str | Path | None = None,
    show: bool = True,
) -> None:
    """Overlay named single-capture CSVs from a folder on one frequency plot."""
    folder = Path(folder)
    parameter = s_parameter.upper()
    if parameter not in {"S11", "S12", "S21", "S22"}:
        raise ValueError("s_parameter must be S11, S12, S21, or S22")
    scale = {"Hz": 1.0, "kHz": 1e3, "MHz": 1e6, "GHz": 1e9}
    if frequency_unit not in scale:
        raise ValueError("frequency_unit must be Hz, kHz, MHz, or GHz")
    if value not in {"magnitude", "magnitude_db", "phase", "unwrapped_phase", "real", "imaginary"}:
        raise ValueError("Unsupported VNA plot value")

    files = sorted(folder.glob(f"*_{parameter}.csv"))
    if not files:
        raise ValueError(f"No *_{parameter}.csv capture files found in {folder}")
    series: list[tuple[str, np.ndarray]] = []
    for path in files:
        captures: dict[str, list[tuple[float, float, float]]] = defaultdict(list)
        with path.open(newline="", encoding="utf-8") as csv_file:
            reader = csv.DictReader(csv_file)
            required = {"timestamp_utc", "frequency_hz", "real", "imaginary"}
            if not reader.fieldnames or not required.issubset(reader.fieldnames):
                raise ValueError(f"{path} is missing VNA trace columns")
            for row in reader:
                captures[row["timestamp_utc"]].append(
                    (float(row["frequency_hz"]), float(row["real"]), float(row["imaginary"]))
                )
        base_label = path.stem[: -(len(parameter) + 1)]
        for timestamp, rows in sorted(captures.items()):
            label = base_label
            if len(captures) > 1:
                label = f"{label} ({timestamp.replace('T', ' ')[:19]})"
            series.append((label, np.asarray(rows, dtype=float)))
    if not series:
        raise ValueError(f"No measurements found in {folder}")

    matplotlib.rc("font", **{"family": "sans-serif", "sans-serif": ["Calibri", "DejaVu Sans"], "size": 10})
    matplotlib.rc("xtick", direction="in", top=True)
    matplotlib.rc("ytick", direction="in", right=True)
    matplotlib.rc("axes", labelpad=0.5)
    plt.rcParams["figure.dpi"] = 100
    cmap = plt.get_cmap("coolwarm")
    colors = cmap(np.linspace(0.05, 0.95, max(len(series), 2)))
    fig, ax = plt.subplots(figsize=(12, 7.5))

    for index, (label, points) in enumerate(series):
        points = points[np.argsort(points[:, 0], kind="stable")]
        frequency = points[:, 0] / scale[frequency_unit]
        real, imaginary = points[:, 1], points[:, 2]
        if value == "magnitude":
            y, ylabel = np.hypot(real, imaginary), "Magnitude"
        elif value == "magnitude_db":
            y = 20 * np.log10(np.maximum(np.hypot(real, imaginary), np.finfo(float).tiny))
            ylabel = "Magnitude (dB)"
        elif value in {"phase", "unwrapped_phase"}:
            y = np.angle(real + 1j * imaginary)
            if value == "unwrapped_phase":
                y = np.unwrap(y)
            y = np.degrees(y)
            ylabel = "Phase (degrees)" if value == "phase" else "Unwrapped phase (degrees)"
        elif value == "real":
            y, ylabel = real, "Real"
        else:
            y, ylabel = imaginary, "Imaginary"
        ax.plot(frequency, y, color=colors[index], linewidth=1.1, label=label)

    ax.set_xlabel(f"Frequency ({frequency_unit})")
    ax.set_ylabel(ylabel)
    ax.set_title(f"{parameter} comparison ({len(series)} captures)", fontsize=10)
    ax.grid(True, alpha=0.2, linewidth=0.5)
    ax.tick_params(which="both", direction="in", top=True, right=True)
    ax.legend(title="Capture", fontsize=8, frameon=False, loc="best")
    fig.tight_layout()
    if output is not None:
        fig.savefig(output, dpi=150, bbox_inches="tight")
    if show:
        plt.show()
    else:
        plt.close(fig)


def plot_vna_smith_chart(
    csv_path: str | Path,
    s_parameter: str | None = None,
    measurement_index: int | None = None,
    output: str | Path | None = None,
    show: bool = True,
    frequency_unit: str = "GHz",
    plot_title: str | None = None,
) -> None:
    """Plot one S11/S22 collection on a Smith chart, coloured by frequency.

    If the CSV contains several timestamped sweeps and ``measurement_index``
    is not supplied, a numbered terminal menu lets the user choose one.
    """
    path = Path(csv_path)
    if s_parameter is None:
        match = re.search(r"_(S\d\d)$", path.stem, re.IGNORECASE)
        s_parameter = match.group(1).upper() if match else "S11"
    s_parameter = s_parameter.upper()
    if s_parameter not in {"S11", "S22"}:
        raise ValueError("A Smith chart requires a reflection parameter: S11 or S22")

    # Recorder output uses <base>_<S-parameter>.csv. Accept a directory, that
    # exact file, or the unsuffixed output base as input.
    if path.is_dir():
        path = path / f"{s_parameter}.csv"
    elif not path.exists():
        base = path.with_suffix("") if path.suffix.lower() == ".csv" else path
        path = base.with_name(f"{base.name}_{s_parameter}.csv")
    elif path.stem.upper().endswith(("_S11", "_S22")):
        base = path.with_name(path.stem[:-4])
        requested_path = base.with_name(f"{base.name}_{s_parameter}{path.suffix}")
        if requested_path.exists():
            path = requested_path

    scale = {"Hz": 1.0, "kHz": 1e3, "MHz": 1e6, "GHz": 1e9}
    if frequency_unit not in scale:
        raise ValueError("frequency_unit must be Hz, kHz, MHz, or GHz")

    sweeps: dict[str, list[tuple[float, float, float]]] = defaultdict(list)
    with path.open(newline="", encoding="utf-8") as csv_file:
        reader = csv.DictReader(csv_file)
        required = {"timestamp_utc", "frequency_hz", "real", "imaginary"}
        if not reader.fieldnames or not required.issubset(reader.fieldnames):
            raise ValueError(f"{path} is missing required columns: {', '.join(sorted(required))}")
        for row in reader:
            sweeps[row["timestamp_utc"]].append(
                (float(row["frequency_hz"]), float(row["real"]), float(row["imaginary"]))
            )
    timestamps = sorted(sweeps)
    if not timestamps:
        raise ValueError(f"No measurements found in {path}")

    timestamp = _select_collection_timestamp(timestamps, measurement_index)

    points = np.asarray(sweeps[timestamp], dtype=float)
    points = points[np.argsort(points[:, 0], kind="stable")]
    frequency_hz = points[:, 0]
    gamma = points[:, 1] + 1j * points[:, 2]
    if len(gamma) == 0:
        raise ValueError(f"Collection {timestamp!r} contains no trace points")

    matplotlib.rc("font", **{"family": "sans-serif", "sans-serif": ["Calibri", "DejaVu Sans"], "size": 10})
    matplotlib.rc("xtick", direction="in", top=True)
    matplotlib.rc("ytick", direction="in", right=True)
    matplotlib.rc("axes", labelpad=0.5)
    plt.rcParams["figure.dpi"] = 100
    plt.rcParams["image.cmap"] = "coolwarm"

    fig, ax = plt.subplots(figsize=(9, 8))
    boundary = Circle((0, 0), 1.0, facecolor="none", edgecolor="black", linewidth=1.0, zorder=3)
    ax.add_patch(boundary)

    background_path = Path(__file__).with_name("will_smith_chart.png")
    if not background_path.is_file():
        raise FileNotFoundError(f"Smith-chart background image is missing: {background_path}")
    photo = plt.imread(background_path)
    image_height, image_width = photo.shape[:2]
    # Crop the printed circular chart from the portrait page, then make the
    # corners transparent so only the photo inside the Smith chart remains.
    crop = photo[
        int(image_height * 0.10):int(image_height * 0.78),
        int(image_width * 0.05):int(image_width * 0.95),
    ].copy()
    crop_height, crop_width = crop.shape[:2]
    yy, xx = np.ogrid[:crop_height, :crop_width]
    radius = min(crop_width, crop_height) * 0.495
    distance = np.sqrt((xx - (crop_width - 1) / 2) ** 2 + (yy - (crop_height - 1) / 2) ** 2)
    photo_alpha = np.clip((radius - distance) / 2.0, 0.0, 1.0) * 0.58
    if crop.shape[2] == 3:
        crop = np.dstack((crop, photo_alpha))
    else:
        crop[:, :, 3] *= photo_alpha
    ax.imshow(
        crop,
        extent=(-1, 1, -1, 1),
        origin="upper",
        interpolation="bilinear",
        zorder=0,
    )

    grid_color = "#777777"
    for resistance in (0.2, 0.5, 1, 2, 5):
        center = resistance / (1 + resistance)
        radius = 1 / (1 + resistance)
        circle = Circle((center, 0), radius, fill=False, edgecolor=grid_color, linewidth=0.55, alpha=0.6)
        circle.set_clip_path(boundary)
        ax.add_patch(circle)
        left_edge = (resistance - 1) / (resistance + 1)
        ax.text(left_edge, 0.012, f"{resistance:g}", fontsize=7, color="#555555", ha="center", va="bottom")

    resistance_axis = np.linspace(0, 1000, 1200)
    for reactance in (-5, -2, -1, -0.5, -0.2, 0.2, 0.5, 1, 2, 5):
        impedance = resistance_axis + 1j * reactance
        arc = (impedance - 1) / (impedance + 1)
        ax.plot(arc.real, arc.imag, color=grid_color, linewidth=0.55, alpha=0.6, zorder=1)

    cmap = plt.get_cmap("coolwarm")
    normalization = Normalize(vmin=float(np.min(frequency_hz)), vmax=float(np.max(frequency_hz)))
    if len(gamma) > 1:
        segments = np.stack(
            [np.column_stack((gamma.real[:-1], gamma.imag[:-1])),
             np.column_stack((gamma.real[1:], gamma.imag[1:]))],
            axis=1,
        )
        segment_frequency = (frequency_hz[:-1] + frequency_hz[1:]) / 2
        colored_line = LineCollection(segments, cmap=cmap, norm=normalization, linewidths=1.2, zorder=2)
        colored_line.set_array(segment_frequency)
        ax.add_collection(colored_line)
    points_plot = ax.scatter(
        gamma.real, gamma.imag, c=frequency_hz, cmap=cmap, norm=normalization,
        s=9, edgecolors="none", zorder=2.5,
    )
    colorbar = fig.colorbar(points_plot, ax=ax, pad=0.08, fraction=0.05)
    colorbar.set_label(f"Frequency ({frequency_unit})")
    ticks = colorbar.get_ticks()
    colorbar.set_ticklabels([f"{tick / scale[frequency_unit]:g}" for tick in ticks])

    ax.set_aspect("equal", adjustable="box")
    ax.set_xlim(-1.04, 1.04)
    ax.set_ylim(-1.04, 1.04)
    ax.set_xticks([])
    ax.set_yticks([])
    ax.set_xlabel("Real(Γ)")
    ax.set_ylabel("Imaginary(Γ)")
    capture_name = path.stem
    if capture_name.upper().endswith(f"_{s_parameter}"):
        capture_name = capture_name[: -(len(s_parameter) + 1)]
    title = plot_title or f"{capture_name} — {s_parameter} Smith chart"
    ax.set_title(title, fontsize=10)
    ax.grid(False)
    fig.tight_layout()
    if output is not None:
        fig.savefig(output, dpi=150, bbox_inches="tight")
    if show:
        plt.show()
    else:
        plt.close(fig)


def plot_vna_argand(
    csv_path: str | Path,
    s_parameter: str | None = None,
    measurement_index: int | None = None,
    output: str | Path | None = None,
    show: bool = True,
    frequency_unit: str = "GHz",
    plot_title: str | None = None,
) -> None:
    """Plot one VNA collection on the complex plane, coloured by frequency."""
    path = Path(csv_path)
    if s_parameter is None:
        match = re.search(r"_(S\d\d)$", path.stem, re.IGNORECASE)
        s_parameter = match.group(1).upper() if match else "S11"
    s_parameter = s_parameter.upper()
    if s_parameter not in {"S11", "S12", "S21", "S22"}:
        raise ValueError("s_parameter must be S11, S12, S21, or S22")

    if path.is_dir():
        path = path / f"{s_parameter}.csv"
    elif not path.exists():
        base = path.with_suffix("") if path.suffix.lower() == ".csv" else path
        path = base.with_name(f"{base.name}_{s_parameter}.csv")
    elif path.stem.upper().endswith(("_S11", "_S12", "_S21", "_S22")):
        base = path.with_name(path.stem[:-4])
        requested_path = base.with_name(f"{base.name}_{s_parameter}{path.suffix}")
        if requested_path.exists():
            path = requested_path

    scale = {"Hz": 1.0, "kHz": 1e3, "MHz": 1e6, "GHz": 1e9}
    if frequency_unit not in scale:
        raise ValueError("frequency_unit must be Hz, kHz, MHz, or GHz")

    sweeps: dict[str, list[tuple[float, float, float]]] = defaultdict(list)
    with path.open(newline="", encoding="utf-8") as csv_file:
        reader = csv.DictReader(csv_file)
        required = {"timestamp_utc", "frequency_hz", "real", "imaginary"}
        if not reader.fieldnames or not required.issubset(reader.fieldnames):
            raise ValueError(f"{path} is missing required columns: {', '.join(sorted(required))}")
        for row in reader:
            sweeps[row["timestamp_utc"]].append(
                (float(row["frequency_hz"]), float(row["real"]), float(row["imaginary"]))
            )
    timestamps = sorted(sweeps)
    if not timestamps:
        raise ValueError(f"No measurements found in {path}")
    timestamp = _select_collection_timestamp(timestamps, measurement_index)

    points = np.asarray(sweeps[timestamp], dtype=float)
    points = points[np.argsort(points[:, 0], kind="stable")]
    frequency_hz = points[:, 0]
    real, imaginary = points[:, 1], points[:, 2]
    if not len(frequency_hz):
        raise ValueError(f"Collection {timestamp!r} contains no trace points")

    matplotlib.rc("font", **{"family": "sans-serif", "sans-serif": ["Calibri", "DejaVu Sans"], "size": 10})
    matplotlib.rc("xtick", direction="in", top=True)
    matplotlib.rc("ytick", direction="in", right=True)
    matplotlib.rc("axes", labelpad=0.5)
    plt.rcParams["figure.dpi"] = 100
    plt.rcParams["image.cmap"] = "coolwarm"

    fig, ax = plt.subplots(figsize=(9, 8))
    cmap = plt.get_cmap("coolwarm")
    normalization = Normalize(vmin=float(np.min(frequency_hz)), vmax=float(np.max(frequency_hz)))
    if len(frequency_hz) > 1:
        segments = np.stack(
            [np.column_stack((real[:-1], imaginary[:-1])),
             np.column_stack((real[1:], imaginary[1:]))],
            axis=1,
        )
        segment_frequency = (frequency_hz[:-1] + frequency_hz[1:]) / 2
        colored_line = LineCollection(segments, cmap=cmap, norm=normalization, linewidths=1.1, zorder=2)
        colored_line.set_array(segment_frequency)
        ax.add_collection(colored_line)
    points_plot = ax.scatter(
        real, imaginary, c=frequency_hz, cmap=cmap, norm=normalization,
        s=12, edgecolors="none", zorder=2.5,
    )
    colorbar = fig.colorbar(points_plot, ax=ax, pad=0.08, fraction=0.05)
    colorbar.set_label(f"Frequency ({frequency_unit})")
    ticks = colorbar.get_ticks()
    colorbar.set_ticklabels([f"{tick / scale[frequency_unit]:g}" for tick in ticks])

    x_span = max(float(np.ptp(real)), 1e-12)
    y_span = max(float(np.ptp(imaginary)), 1e-12)
    span = max(x_span, y_span)
    pad = span * 0.08
    x_center = (float(np.max(real)) + float(np.min(real))) / 2
    y_center = (float(np.max(imaginary)) + float(np.min(imaginary))) / 2
    ax.set_xlim(x_center - span / 2 - pad, x_center + span / 2 + pad)
    ax.set_ylim(y_center - span / 2 - pad, y_center + span / 2 + pad)
    ax.set_aspect("equal", adjustable="box")
    ax.axhline(0, color="#666666", linewidth=0.6, alpha=0.5, zorder=0)
    ax.axvline(0, color="#666666", linewidth=0.6, alpha=0.5, zorder=0)
    ax.set_xlabel(f"Re({s_parameter})")
    ax.set_ylabel(f"Im({s_parameter})")
    capture_name = path.stem
    if capture_name.upper().endswith(f"_{s_parameter}"):
        capture_name = capture_name[: -(len(s_parameter) + 1)]
    title = plot_title or f"{capture_name} — {s_parameter} Argand diagram"
    ax.set_title(title, fontsize=10)
    ax.grid(True, alpha=0.2, linewidth=0.5)
    ax.tick_params(which="both", direction="in", top=True, right=True)
    fig.tight_layout()
    if output is not None:
        fig.savefig(output, dpi=150, bbox_inches="tight")
    if show:
        plt.show()
    else:
        plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv_file", type=Path, help="Recorder CSV file")
    parser.add_argument(
        "--value", choices=["magnitude", "magnitude_db", "phase", "unwrapped_phase", "real", "imaginary"],
        default="magnitude", help="Trace quantity to plot (default: magnitude)",
    )
    parser.add_argument("--frequency-unit", choices=["Hz", "kHz", "MHz", "GHz"], default="MHz")
    parser.add_argument("--s-parameter", choices=["S11", "S12", "S21", "S22"], help="Parameter suffix when given a recorder base path")
    parser.add_argument("--phase-unit", choices=["degrees", "radians"], default="degrees")
    parser.add_argument("--max-sweeps", type=int, default=12, help="Maximum sweeps to plot (default: 12; use 0 for all)")
    parser.add_argument("--selection", choices=["evenly_spaced", "latest"], default="evenly_spaced", help="Which sweeps to keep when limiting")
    parser.add_argument("--save", type=Path, help="Optional image file, e.g. trace.png")
    parser.add_argument("--no-show", action="store_true", help="Save without opening a plot window")
    parser.add_argument("--smith-chart", action="store_true", help="Plot one S11/S22 collection on a Smith chart")
    parser.add_argument("--argand", action="store_true", help="Plot one collection on a frequency-coloured complex plane")
    parser.add_argument("--compare-folder", action="store_true", help="Overlay named single-capture CSVs from a folder")
    parser.add_argument("--measurement-index", type=int, help="One-based timestamp index; prompts if omitted and several collections exist")
    parser.add_argument("--smith-frequency-unit", choices=["Hz", "kHz", "MHz", "GHz"], default="GHz")
    parser.add_argument("--argand-frequency-unit", choices=["Hz", "kHz", "MHz", "GHz"], default="MHz")
    args = parser.parse_args()
    if sum((args.smith_chart, args.argand, args.compare_folder)) > 1:
        parser.error("choose only one of --smith-chart, --argand, or --compare-folder")
    if args.compare_folder:
        plot_vna_folder(
            args.csv_file,
            s_parameter=args.s_parameter or "S11",
            value=args.value,
            frequency_unit=args.frequency_unit,
            output=args.save,
            show=not args.no_show,
        )
        return
    if args.smith_chart:
        plot_vna_smith_chart(
            args.csv_file,
            s_parameter=args.s_parameter,
            measurement_index=args.measurement_index,
            output=args.save,
            show=not args.no_show,
            frequency_unit=args.smith_frequency_unit,
        )
        return
    if args.argand:
        plot_vna_argand(
            args.csv_file,
            s_parameter=args.s_parameter,
            measurement_index=args.measurement_index,
            output=args.save,
            show=not args.no_show,
            frequency_unit=args.argand_frequency_unit,
        )
        return
    plot_vna_data(
        args.csv_file,
        args.value,
        args.frequency_unit,
        args.save,
        not args.no_show,
        args.s_parameter,
        args.phase_unit,
        None if args.max_sweeps == 0 else args.max_sweeps,
        args.selection,
    )


if __name__ == "__main__":
    main()
