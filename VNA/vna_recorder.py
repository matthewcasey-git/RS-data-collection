"""Periodically record a Rohde & Schwarz VNA trace to CSV."""

from __future__ import annotations

import argparse
import csv
import ipaddress
import re
import time
from datetime import datetime, timezone
from pathlib import Path

from RsInstrument import RsInstrument
from RsInstrument import ResourceError


def visa_resource(address: str) -> str:
    """Accept a bare IPv4 address or an existing VISA resource string."""
    try:
        ipaddress.ip_address(address)
    except ValueError:
        return address
    return f"TCPIP::{address}::INSTR"


def capture_name(value: str) -> str:
    """Make a user-entered capture label safe for a Windows filename."""
    value = re.sub(r'[<>:"/\\|?*]', "_", value.strip()).rstrip(" .")
    if not value or value in {".", ".."}:
        raise ValueError("Enter a non-empty measurement name.")
    return value


class VnaRecorder:
    """Read an existing VNA trace and save timestamped samples as CSV."""

    def __init__(
        self,
        resource: str,
        trace: int = 1,
        center_hz: float | None = None,
        span_hz: float | None = None,
        points: int | None = None,
        if_bandwidth_hz: float | None = None,
        power_dbm: float | None = None,
        s_parameters: tuple[str, ...] = ("S11",),
    ):
        if trace < 1:
            raise ValueError("trace must be at least 1")
        if (center_hz is None) != (span_hz is None):
            raise ValueError("center frequency and span must be provided together")
        if center_hz is not None and (center_hz <= 0 or span_hz is None or span_hz <= 0):
            raise ValueError("center frequency and span must be positive")
        if points is not None and points < 2:
            raise ValueError("points must be at least 2")
        if if_bandwidth_hz is not None and if_bandwidth_hz <= 0:
            raise ValueError("IF bandwidth must be positive")
        if power_dbm is not None and not -100 <= power_dbm <= 20:
            raise ValueError("power must be between -100 and 20 dBm")
        if trace != 1:
            raise ValueError("--trace is obsolete; select parameters with --s-parameters")
        allowed_s_parameters = {"S11", "S12", "S21", "S22"}
        normalized = tuple(parameter.upper() for parameter in s_parameters)
        if not normalized or any(parameter not in allowed_s_parameters for parameter in normalized):
            raise ValueError("S-parameters must be selected from S11, S12, S21, and S22")
        if len(set(normalized)) != len(normalized):
            raise ValueError("S-parameter selection contains duplicates")
        self.instrument = RsInstrument(visa_resource(resource))
        self.trace = trace
        self.center_hz = center_hz
        self.span_hz = span_hz
        self.points = points
        self.if_bandwidth_hz = if_bandwidth_hz
        self.power_dbm = power_dbm
        self.s_parameters = normalized
        self.trace_names: dict[str, str] = {}

    def configure(self) -> None:
        """Apply requested sweep settings once before recording."""
        instr = self.instrument
        if self.center_hz is not None and self.span_hz is not None:
            instr.write_float("SENSe:FREQuency:CENTer ", self.center_hz)
            instr.write_float("SENSe:FREQuency:SPAN ", self.span_hz)
        if self.points is not None:
            instr.write_int("SENSe:SWEep:POINts ", self.points)
        if self.if_bandwidth_hz is not None:
            instr.write_float("SENSe:BWIDth:RESolution ", self.if_bandwidth_hz)
        if self.power_dbm is not None:
            instr.write_float("SOURce:POWer ", self.power_dbm)

        # Use predictable trace names. SDEFine creates the trace when missing
        # and updates its measurement parameter when the name already exists.
        for parameter in self.s_parameters:
            trace_name = f"OX_{parameter}"
            instr.write(
                f'CALCulate:PARameter:SDEFine "{trace_name}", "{parameter}"'
            )
            self.trace_names[parameter] = trace_name

    def read_trace(self, parameter: str) -> tuple[list[float], list[float], list[float]]:
        """Return frequency (Hz), real and imaginary trace values."""
        instr = self.instrument
        trace_name = self.trace_names[parameter]
        instr.write(f"CALCulate:PARameter:SELect '{trace_name}'")
        # Ensure a single sweep is enabled, then trigger and wait for it.
        instr.write("INITiate:CONTinuous OFF")
        instr.write("TRIGger:SEQuence:SOURce IMMediate")
        instr.write_with_opc("INIT;*OPC")
        frequencies = instr.query_bin_or_ascii_float_list("CALCulate:DATA:STIMulus?")
        sdata = instr.query_bin_or_ascii_float_list("CALCulate:DATA? SDATA")

        if len(sdata) % 2:
            raise ValueError("VNA returned an odd number of SDATA values")
        real = sdata[0::2]
        imag = sdata[1::2]
        if len(frequencies) != len(real):
            raise ValueError(
                f"Frequency axis has {len(frequencies)} points but trace has {len(real)}"
            )
        return frequencies, real, imag

    def close(self) -> None:
        """Return the VNA to local control, then close the VISA session."""
        try:
            # RsInstrument sends the appropriate VISA go-to-local message for
            # the active connection (including LAN/VXI-11).
            self.instrument.go_to_local()
            print("Returned VNA to local control.")
        except Exception as exc:
            # Always release the session, even if the local-control request
            # fails (for example, after the instrument/network has disconnected).
            print(f"Warning: could not explicitly return VNA to local control: {exc}")
        finally:
            self.instrument.close()


def record(
    recorder: VnaRecorder,
    output: Path,
    interval: float = 60.0,
    duration: float = 12 * 60 * 60,
) -> None:
    """Append one row per frequency point for each periodic sweep."""
    if interval <= 0 or duration <= 0:
        raise ValueError("interval and duration must be positive")

    output.parent.mkdir(parents=True, exist_ok=True)
    outputs = {
        parameter: output.with_name(f"{output.stem}_{parameter}{output.suffix or '.csv'}")
        for parameter in recorder.s_parameters
    }
    for path in outputs.values():
        path.parent.mkdir(parents=True, exist_ok=True)
    start = time.monotonic()
    next_sample = start

    files = {parameter: path.open("a", newline="", encoding="utf-8") for parameter, path in outputs.items()}
    writers = {parameter: csv.writer(file) for parameter, file in files.items()}
    for parameter, path in outputs.items():
        if path.stat().st_size == 0:
            writers[parameter].writerow(["timestamp_utc", "frequency_hz", "real", "imaginary"])
    try:
        while True:
            now = time.monotonic()
            if now - start >= duration:
                break

            timestamp = datetime.now(timezone.utc).isoformat()
            for parameter in recorder.s_parameters:
                frequencies, real, imag = recorder.read_trace(parameter)
                writers[parameter].writerows(
                    (timestamp, freq, re, im)
                    for freq, re, im in zip(frequencies, real, imag)
                )
                files[parameter].flush()
                print(f"Saved {parameter}: {len(frequencies)} points at {timestamp}")

            next_sample += interval
            now = time.monotonic()
            if next_sample <= now:
                next_sample = now + interval
            remaining = min(next_sample - now, start + duration - now)
            if remaining > 0:
                time.sleep(remaining)
    finally:
        for file in files.values():
            file.close()


def record_single_capture(
    recorder: VnaRecorder, output_folder: Path, name: str
) -> None:
    """Take one sweep per selected parameter and save named CSV captures."""
    output_folder.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone.utc).isoformat()
    outputs = {
        parameter: output_folder / f"{name}_{parameter}.csv"
        for parameter in recorder.s_parameters
    }
    existing = [
        candidate
        for path in outputs.values()
        for candidate in (path, path.with_suffix(".png"))
        if candidate.exists()
    ]
    if existing:
        raise FileExistsError(
            "A capture with this name already exists: "
            + ", ".join(str(path) for path in existing)
            + ". Choose a different name to keep both measurements."
        )

    for parameter, path in outputs.items():
        frequencies, real, imag = recorder.read_trace(parameter)
        with path.open("x", newline="", encoding="utf-8") as file:
            writer = csv.writer(file)
            writer.writerow(["timestamp_utc", "frequency_hz", "real", "imaginary"])
            writer.writerows(
                (timestamp, frequency, real_value, imag_value)
                for frequency, real_value, imag_value in zip(frequencies, real, imag)
            )
        print(f"Saved {parameter} capture '{name}': {len(frequencies)} points to {path}")
        from plot_vna_data import plot_vna_data

        plot_vna_data(
            path,
            value="magnitude_db",
            frequency_unit="GHz",
            output=path.with_suffix(".png"),
            show=False,
            s_parameter=parameter,
        )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("resource", help="VNA IP address (e.g. 192.168.1.25) or VISA resource")
    parser.add_argument("output", type=Path, help="CSV output file, or capture folder with --single")
    parser.add_argument("--interval", type=float, default=60.0, help="Seconds between sweeps (default: 60)")
    parser.add_argument("--duration", type=float, default=12 * 60 * 60, help="Recording duration in seconds (default: 12 hours)")
    parser.add_argument("--trace", type=int, default=1, help="Trace number to record (default: 1)")
    parser.add_argument(
        "--s-parameters",
        default="S11",
        help="Comma-separated list from S11,S12,S21,S22 (default: S11)",
    )
    parser.add_argument("--center", type=float, help="Sweep center frequency in Hz")
    parser.add_argument("--span", type=float, help="Sweep frequency span in Hz")
    parser.add_argument("--points", type=int, help="Number of frequency points")
    parser.add_argument("--if-bandwidth", type=float, help="IF bandwidth in Hz (lower is slower, often less noisy)")
    parser.add_argument("--power", type=float, help="VNA source power in dBm")
    parser.add_argument("--single", action="store_true", help="Take one sweep per selected S-parameter")
    parser.add_argument("--name", help="Name for this single capture; prompts if omitted")
    parser.add_argument(
        "--collection-folder",
        type=Path,
        help="Folder for named single captures (default: parent folder of output path)",
    )
    args = parser.parse_args()
    if (args.center is None) != (args.span is None):
        parser.error("--center and --span must be supplied together")
    s_parameters = tuple(value.strip().upper() for value in args.s_parameters.split(",") if value.strip())
    name = None
    if args.single:
        try:
            name = capture_name(args.name or input("Name for this VNA capture: "))
        except ValueError as exc:
            parser.error(str(exc))

    try:
        recorder = VnaRecorder(
            args.resource,
            args.trace,
            args.center,
            args.span,
            args.points,
            args.if_bandwidth,
            args.power,
            s_parameters=s_parameters,
        )
    except ResourceError as exc:
        resource = visa_resource(args.resource)
        parser.error(
            f"could not connect to {resource}: {exc}. Check the VNA's actual IP address, "
            "that the VNA and computer are on a reachable network, and that VISA LAN "
            "remote control is enabled."
        )
    try:
        print(f"Connected to {recorder.instrument.idn_string}")
        recorder.configure()
        if args.single:
            if args.collection_folder is not None:
                folder = args.collection_folder
            elif args.output.is_dir() or not args.output.suffix:
                folder = args.output
            else:
                folder = args.output.parent
            record_single_capture(recorder, folder, name)
        else:
            record(recorder, args.output, args.interval, args.duration)
    finally:
        recorder.close()


if __name__ == "__main__":
    main()
