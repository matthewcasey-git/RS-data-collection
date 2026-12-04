"""Plot a phase-noise CSV created by pna_recorder.py."""

from __future__ import annotations

import argparse
import csv
from pathlib import Path

import matplotlib.pyplot as plt
import matplotlib
import numpy as np

import pna_settings as settings


def plot_pna_data(
    csv_path: str | Path,
    *,
    save_path: str | Path | None = None,
    show: bool = True,
    min_offset_hz: float | None = None,
    max_offset_hz: float | None = None,
) -> None:
    """Plot measured phase-noise points within the configured offset range."""
    if min_offset_hz is None:
        min_offset_hz = settings.MIN_OFFSET_HZ
    if max_offset_hz is None:
        max_offset_hz = settings.MAX_OFFSET_HZ
    if min_offset_hz <= 0 or max_offset_hz <= min_offset_hz:
        raise ValueError("Plot limits must satisfy 0 < min_offset_hz < max_offset_hz")

    offsets: list[float] = []
    levels: list[float] = []
    with Path(csv_path).open(newline="", encoding="utf-8") as file:
        for row in csv.DictReader(file):
            offset = float(row["offset_frequency_hz"])
            if min_offset_hz <= offset <= max_offset_hz:
                offsets.append(offset)
                levels.append(float(row["phase_noise_dbc_per_hz"]))
    if not offsets:
        raise ValueError(
            f"No phase-noise samples found in {csv_path} within "
            f"{min_offset_hz:g} to {max_offset_hz:g} Hz"
        )

    # Match the compact axes, restrained grid, and typography used by the VNA
    # plots. Draw the measured trace as a fine line without point markers.
    matplotlib.rc("font", **{"family": "sans-serif", "sans-serif": ["Calibri", "DejaVu Sans"], "size": 10})
    matplotlib.rc("xtick", direction="in", top=True)
    matplotlib.rc("ytick", direction="in", right=True)
    matplotlib.rc("axes", labelpad=0.5)
    plt.rcParams["figure.dpi"] = 100
    plt.rcParams["image.cmap"] = "coolwarm"

    fig, ax = plt.subplots(figsize=(12, 7.5))
    color = plt.get_cmap("coolwarm")(0.12)
    ax.semilogx(offsets, levels, color=color, linewidth=1.1)
    ax.set_xlim(min_offset_hz, max_offset_hz)
    low, high = min(levels), max(levels)
    padding = max(2.0, (high - low) * 0.06)
    ax.set_ylim(low - padding, high + padding)
    ax.set_xlabel("Offset frequency (Hz)")
    ax.set_ylabel("Phase noise (dBc/Hz)")
    ax.set_title(Path(csv_path).stem, fontsize=10)
    ax.grid(True, which="major", alpha=0.2, linewidth=0.5)
    ax.grid(True, which="minor", alpha=0.1, linewidth=0.4)
    ax.tick_params(which="both", direction="in", top=True, right=True)
    fig.tight_layout(pad=1.0)
    if save_path is not None:
        fig.savefig(save_path, dpi=150, bbox_inches="tight")
    if show:
        plt.show()
    else:
        plt.close(fig)


def plot_pna_folder(
    folder: str | Path,
    *,
    save_path: str | Path | None = None,
    show: bool = True,
) -> None:
    """Overlay all named phase-noise capture CSVs in a folder."""
    folder = Path(folder)
    files = sorted(folder.glob("*.csv"))
    if not files:
        raise ValueError(f"No PNA capture CSV files found in {folder}")

    captures: list[tuple[str, list[float], list[float]]] = []
    for path in files:
        offsets: list[float] = []
        levels: list[float] = []
        with path.open(newline="", encoding="utf-8") as file:
            reader = csv.DictReader(file)
            required = {"offset_frequency_hz", "phase_noise_dbc_per_hz"}
            if not reader.fieldnames or not required.issubset(reader.fieldnames):
                continue
            for row in reader:
                offset = float(row["offset_frequency_hz"])
                if offset > 0:
                    offsets.append(offset)
                    levels.append(float(row["phase_noise_dbc_per_hz"]))
        if offsets:
            captures.append((path.stem, offsets, levels))
    if not captures:
        raise ValueError(f"No valid PNA capture CSV files found in {folder}")

    matplotlib.rc("font", **{"family": "sans-serif", "sans-serif": ["Calibri", "DejaVu Sans"], "size": 10})
    matplotlib.rc("xtick", direction="in", top=True)
    matplotlib.rc("ytick", direction="in", right=True)
    matplotlib.rc("axes", labelpad=0.5)
    plt.rcParams["figure.dpi"] = 100
    colors = plt.get_cmap("coolwarm")(
        np.linspace(0.05, 0.95, max(len(captures), 2))
    )
    fig, ax = plt.subplots(figsize=(12, 7.5))
    all_offsets = [offset for _, offsets, _ in captures for offset in offsets]
    all_levels = [level for _, _, levels in captures for level in levels]
    for index, (name, offsets, levels) in enumerate(captures):
        ax.semilogx(offsets, levels, color=colors[index], linewidth=1.1, label=name)

    minimum, maximum = min(all_offsets), max(all_offsets)
    if minimum == maximum:
        minimum, maximum = minimum / 1.1, maximum * 1.1
    low, high = min(all_levels), max(all_levels)
    padding = max(2.0, (high - low) * 0.06)
    ax.set_xlim(minimum, maximum)
    ax.set_ylim(low - padding, high + padding)
    ax.set_xlabel("Offset frequency (Hz)")
    ax.set_ylabel("Phase noise (dBc/Hz)")
    ax.set_title(f"Phase-noise comparison ({len(captures)} captures)", fontsize=10)
    ax.grid(True, which="major", alpha=0.2, linewidth=0.5)
    ax.grid(True, which="minor", alpha=0.1, linewidth=0.4)
    ax.tick_params(which="both", direction="in", top=True, right=True)
    ax.legend(title="Capture", fontsize=8, frameon=False, loc="best")
    fig.tight_layout(pad=1.0)
    if save_path is not None:
        fig.savefig(save_path, dpi=150, bbox_inches="tight")
    if show:
        plt.show()
    else:
        plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path, help="Phase-noise CSV to plot")
    parser.add_argument("--save", type=Path, help="Optional PNG output path")
    parser.add_argument("--min-offset", type=float, default=settings.MIN_OFFSET_HZ, help="Minimum plotted offset in Hz")
    parser.add_argument("--max-offset", type=float, default=settings.MAX_OFFSET_HZ, help="Maximum plotted offset in Hz")
    parser.add_argument("--no-show", action="store_true", help="Save without opening a window")
    parser.add_argument("--compare-folder", action="store_true", help="Overlay named captures from a folder")
    args = parser.parse_args()
    if args.compare_folder:
        plot_pna_folder(args.csv, save_path=args.save, show=not args.no_show)
        return
    plot_pna_data(
        args.csv,
        save_path=args.save,
        show=not args.no_show,
        min_offset_hz=args.min_offset,
        max_offset_hz=args.max_offset,
    )


if __name__ == "__main__":
    main()
