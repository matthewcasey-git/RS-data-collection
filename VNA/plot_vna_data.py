"""Plot sweeps saved by vna_recorder.py."""

from __future__ import annotations

import argparse
import csv
from collections import defaultdict
from pathlib import Path

import matplotlib.pyplot as plt
import matplotlib
import numpy as np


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
    title = f"{s_parameter.upper()} " if s_parameter else "VNA trace "
    ax.set_title(f"{title}over time ({len(timestamps)} sweeps)", fontsize=10)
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
    args = parser.parse_args()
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
