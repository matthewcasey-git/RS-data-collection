"""Acquire a configured R&S phase-noise trace and save CSV plus PNG."""

from __future__ import annotations

import argparse
import csv
import ipaddress
import re
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from RsInstrument import RsInstrument

import pna_settings as settings


def visa_resource(address: str, protocol: str = "INSTR") -> str:
    """Build an R&S VISA TCPIP resource from an IP or full VISA address."""
    if "::" in address:
        return address
    ipaddress.ip_address(address)
    if protocol.lower() == "hislip0":
        return f"TCPIP::{address}::hislip0"
    return f"TCPIP::{address}::{protocol}"


def parse_exported_trace(data: bytes, trace_number: int) -> tuple[list[float], list[float]]:
    """Parse FSWP ASCII export rows, tolerating firmware-specific headers."""
    text = data.decode("utf-8-sig", errors="replace")
    rows = text.splitlines()
    trace_marker = re.compile(r"^\s*Trace\s*;?\s*(\d+)(?:\s*;|\s*$)", re.IGNORECASE)
    markers = [
        (i, int(match.group(1)))
        for i, row in enumerate(rows)
        if (match := trace_marker.match(row))
    ]
    start = next((i for i, number in markers if number == trace_number), None)
    if markers and start is None:
        available = ", ".join(str(number) for _, number in markers)
        raise ValueError(
            f"Export contains trace section(s) {available}, not Trace {trace_number}."
        )

    offsets: list[float] = []
    levels: list[float] = []
    # Standard exports identify a trace section explicitly. Some firmware or
    # export configurations omit that label, so in that case scan for numeric
    # X/Y rows across the file; header rows have textual first columns.
    data_rows = rows[start + 1 :] if start is not None else rows
    for row in data_rows:
        if offsets and trace_marker.match(row):
            break
        fields = [field.strip().strip('"') for field in re.split(r"[;\t,]", row)]
        if len(fields) >= 2:
            try:
                x_value, y_value = float(fields[0]), float(fields[1])
            except ValueError:
                continue
            offsets.append(x_value)
            levels.append(y_value)

    if not offsets:
        raise ValueError(
            f"No numeric X/Y rows found for Trace {trace_number}; export has "
            f"{len(data)} bytes and begins {text[:180]!r}."
        )
    return offsets, levels


def capture_name(value: str) -> str:
    """Make a user-entered capture label safe for a Windows filename."""
    value = re.sub(r'[<>:"/\\|?*]', "_", value.strip()).rstrip(" .")
    if not value or value in {".", ".."}:
        raise ValueError("Enter a non-empty measurement name.")
    return value


def read_trace_via_ascii_export(
    instrument: RsInstrument, trace: str
) -> tuple[list[float], list[float]]:
    """Export the trace on the instrument, transfer its file, then remove it."""
    trace_number = int(trace.removeprefix("TRACE"))
    # R&S documents MMEM:STOR<n>:TRAC as the phase-noise ASCII export route.
    # A unique name avoids collisions with user files in the instrument's
    # current directory. MMEM:DATA? transfers the file as an IEEE block.
    instrument.write_str("FORM:DEXP:FORM CSV")
    filename = f"pna_trace_{uuid.uuid4().hex}.csv"
    instrument.write_str(f"MMEM:STOR1:TRAC {trace_number},'{filename}'")
    try:
        file_data = instrument.query_bin_block(f"MMEM:DATA? '{filename}'")
        try:
            return parse_exported_trace(file_data, trace_number)
        except ValueError as exc:
            debug_dir = Path(__file__).resolve().parent / settings.OUTPUT_DIRECTORY
            debug_dir.mkdir(parents=True, exist_ok=True)
            debug_path = debug_dir / f"pna_export_debug_{uuid.uuid4().hex}.txt"
            debug_path.write_bytes(file_data)
            raise ValueError(f"{exc} Raw export saved to {debug_path}.") from exc
    finally:
        try:
            instrument.write_str(f"MMEM:DEL:IMMediate '{filename}'")
        except Exception:
            # A failed cleanup should not hide the original transfer/parse error.
            pass


def start_and_wait_for_measurement(instrument: RsInstrument) -> None:
    """Start one sweep and poll the OPC event without a long blocking read."""
    # Clear a stale operation-complete event, then set the standard OPC event
    # bit when the newly started measurement has completed.
    instrument.query_str("*ESR?")
    instrument.write_str("*ESE 1")
    instrument.write_str("INIT:IMM")
    instrument.write_str("*OPC")

    deadline = time.monotonic() + settings.MEASUREMENT_TIMEOUT_SECONDS
    while True:
        event_status = int(instrument.query_str("*ESR?"))
        if event_status & 1:
            return
        if time.monotonic() >= deadline:
            raise TimeoutError(
                "The analyser did not complete the phase-noise measurement within "
                f"{settings.MEASUREMENT_TIMEOUT_SECONDS:g} s. Check its trigger and "
                "measurement status."
            )
        time.sleep(settings.POLL_INTERVAL_SECONDS)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--name", help="Name for this phase-noise capture; prompts if omitted")
    parser.add_argument(
        "--output-folder",
        type=Path,
        help="Folder for the named CSV and plot (default: PNA data folder)",
    )
    args = parser.parse_args()
    try:
        name = capture_name(args.name or input("Name for this PNA capture: "))
    except ValueError as exc:
        parser.error(str(exc))

    output_dir = args.output_folder or (Path(__file__).resolve().parent / settings.OUTPUT_DIRECTORY)
    output_dir.mkdir(parents=True, exist_ok=True)
    csv_path = output_dir / f"{name}.csv"
    if csv_path.exists() or csv_path.with_suffix(".png").exists():
        parser.error(
            f"A capture named {name!r} already exists in {output_dir}; choose a different name."
        )

    trace = settings.TRACE.upper()
    if trace not in {f"TRACE{i}" for i in range(1, 7)}:
        raise ValueError("TRACE must be TRACE1 through TRACE6")
    if settings.MIN_OFFSET_HZ <= 0 or settings.MAX_OFFSET_HZ <= settings.MIN_OFFSET_HZ:
        raise ValueError("Offset limits must satisfy 0 < MIN_OFFSET_HZ < MAX_OFFSET_HZ")
    if not 0.1 <= settings.RBW_PERCENT <= 30.0:
        raise ValueError("RBW_PERCENT must be between 0.1 and 30 for standard RBWs")
    if settings.XCORR_FACTOR <= 0:
        raise ValueError("XCORR_FACTOR must be positive")

    resource = visa_resource(settings.PNA_IP, settings.VISA_PROTOCOL)
    instrument = RsInstrument(resource, id_query=True, reset=False)
    # Keep each VISA operation short so Ctrl+C can be handled between polls.
    instrument.visa_timeout = settings.VISA_TIMEOUT_MS
    try:
        print(f"Connected to {instrument.idn_string}")
        # The FSWP may have several application channels open (for example
        # Phase Noise and Spectrum). Select the phase-noise channel explicitly
        # before applying settings or asking for its trace.
        instrument.write_str("INST:SEL PNO")
        for command in settings.SCPI_SETUP_COMMANDS:
            instrument.write_str(command)

        # FSWP phase-noise scan range is specified as offsets from the carrier.
        # NORMal mode applies the RBW percentage and XCORR factor per half decade.
        instrument.write_str(f"SENS:FREQ:STAR {settings.MIN_OFFSET_HZ:g}")
        instrument.write_str(f"SENS:FREQ:STOP {settings.MAX_OFFSET_HZ:g}")
        instrument.write_str("SENS:SWE:MODE NORM")
        instrument.write_str(f"SENS:LIST:BWID:RAT {settings.RBW_PERCENT:g}")
        instrument.write_str(f"SENS:SWE:XFAC {settings.XCORR_FACTOR:g}")

        # The FSWP reports its current estimated phase-noise measurement time in seconds.
        try:
            estimated_seconds = float(instrument.query_str("SENS:SWE:TIME?"))
        except (ValueError, TypeError):
            print("Estimated measurement time is unavailable for these settings.")
        else:
            print(f"Estimated measurement time: {estimated_seconds:.1f} s")
            threshold = settings.ESTIMATED_TIME_WARNING_SECONDS
            if estimated_seconds > threshold:
                print(
                    "WARNING: estimated measurement time exceeds "
                    f"{threshold:.0f} s ({threshold / 60:g} min)."
                )
                if settings.START_NEW_MEASUREMENT:
                    input("Press Enter to start the measurement, or Ctrl+C to cancel: ")

        if settings.START_NEW_MEASUREMENT:
            # Avoid continuous acquisition so the trace is queried only after
            # the single requested measurement has completed.
            instrument.write_str("INIT:CONT OFF")
            print("Starting measurement and waiting for completion...")
            start_and_wait_for_measurement(instrument)
            print("Measurement complete; reading trace...")

        # This FSWP firmware reports "Function not available" for direct
        # TRACe:DATA queries. Export the selected trace to an instrument-side
        # ASCII file, then transfer that file over the existing VISA session.
        try:
            offsets_hz, phase_noise_dbc_hz = read_trace_via_ascii_export(
                instrument, trace
            )
        except Exception as exc:
            raise RuntimeError(
                f"Could not export/read {trace} using the FSWP ASCII trace export "
                "(MMEM:STOR1:TRAC / MMEM:DATA?). Confirm the Phase Noise trace is "
                "available and the instrument has writable internal storage. "
                "Check the SCPI error queue with SYST:ERR? and the model with *IDN?."
            ) from exc

        # The ASCII export can include unrelated numeric rows from other
        # result tables. Keep only samples inside the requested measurement
        # offset range before writing or plotting this acquisition.
        in_range = [
            (offset, level)
            for offset, level in zip(offsets_hz, phase_noise_dbc_hz)
            if settings.MIN_OFFSET_HZ <= offset <= settings.MAX_OFFSET_HZ
        ]
        if not in_range:
            raise ValueError(
                "The exported trace has no points inside the configured range "
                f"{settings.MIN_OFFSET_HZ:g} to {settings.MAX_OFFSET_HZ:g} Hz."
            )
        offsets_hz, phase_noise_dbc_hz = map(list, zip(*in_range))

        if len(offsets_hz) != len(phase_noise_dbc_hz):
            raise ValueError(
                f"Trace X and Y arrays differ in length: {len(offsets_hz)} "
                f"offsets and {len(phase_noise_dbc_hz)} levels."
            )
        if any(offset <= 0 for offset in offsets_hz):
            raise ValueError("Trace contains non-positive offset frequencies.")
    finally:
        instrument.close()

    timestamp = datetime.now(timezone.utc)
    with csv_path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(
            ["timestamp_utc", "offset_frequency_hz", "phase_noise_dbc_per_hz"]
        )
        writer.writerows(
            (timestamp.isoformat(), offset, level)
            for offset, level in zip(offsets_hz, phase_noise_dbc_hz)
        )

    from plot_pna_data import plot_pna_data

    png_path = csv_path.with_suffix(".png")
    plot_pna_data(csv_path, save_path=png_path, show=True)
    print(f"Saved {len(offsets_hz)} points to {csv_path}")
    print(f"Saved plot to {png_path}")


if __name__ == "__main__":
    main()
