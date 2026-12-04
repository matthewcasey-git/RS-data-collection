# R&S Phase Noise Acquisition

This folder contains a one-shot recorder for a Rohde & Schwarz FSWP phase-noise
analyser. It reads the analyser's configured trace, saves the offset frequency
and phase-noise level to CSV, and saves/displays a plot. It sets the phase-noise
offset range, RBW ratio, and XCORR factor from `pna_settings.py`; other setup,
such as carrier frequency and input, remains configured on the analyser.

## Setup

1. On the analyser, select its phase-noise measurement application and configure
   the measurement as needed.
2. Edit `PNA_IP` in `pna_settings.py`. The screenshot supplied in this task showed
   `10.179.22.182`; verify that this is still the analyser's address.
3. From this folder, install dependencies in the Python environment you use:

   ```powershell
   python -m pip install -r requirements.txt
   ```

   `RsInstrument` may also need a VISA implementation. If connection reports no
   VISA library, install R&S VISA or NI-VISA, then retry.

## Run

```powershell
python .\pna_recorder.py
```

By default, the script starts one new measurement, polls for completion, exports
`TRACE1` through the FSWP's ASCII trace-file command, and creates a named
`.csv` and `.png` pair directly in `data` by default. It prompts for a capture
name; you can instead pass `--name "my capture"`. Use `--output-folder` to save
directly into an experiment folder you choose. The exported trace file is transferred over
the VISA connection and then deleted from the analyser. This export method is
used because this FSWP firmware rejects direct `TRACe:DATA?` queries.
If the exported file cannot be parsed, the recorder saves a local
`data/pna_export_debug_*.txt` copy and includes its path in the error for
inspection.

Edit `pna_settings.py` to configure:

- `MIN_OFFSET_HZ` and `MAX_OFFSET_HZ`: phase-noise offset range from the carrier.
- `RBW_PERCENT`: automatic RBW ratio, applied within each half decade. Standard
  RBWs accept 0.1 to 30 percent; lower values require ultra-small RBW support
  and are not enabled by this script.
- `XCORR_FACTOR`: cross-correlation factor used by the instrument's automatic
  half-decade configuration. Larger values can improve the noise floor while
  increasing measurement time.
- `ESTIMATED_TIME_WARNING_SECONDS`: print a warning if the analyser's estimated
  scan time exceeds this threshold (default: 60 seconds). The estimate is
  queried from `SENS:SWE:TIME?` after applying the scan settings and before
  starting the measurement. If a new measurement is enabled and this threshold
  is exceeded, the script waits for Enter before starting; Ctrl+C cancels it.
  The FSWP may report the estimate as unavailable when ultra-small RBWs are used.
- `TRACE`: select `TRACE1` through `TRACE6`.
- `START_NEW_MEASUREMENT`: set to `False` to read the latest displayed trace
  without triggering a new scan.
- `MEASUREMENT_TIMEOUT_SECONDS`: stop waiting and report an error if a scan
  takes longer than this value (default: 300 seconds).
- `POLL_INTERVAL_SECONDS`: how often the script checks for completion
  (default: 0.2 seconds). Press Ctrl+C to interrupt between checks.

The recorder explicitly selects the FSWP phase-noise channel, then sets the
analyser to automatic (`NORMal`) half-decade configuration. Configure the
carrier/input before running. Trace extraction uses the FSWP's documented
`MMEM:STOR<n>:TRAC` ASCII export and `MMEM:DATA?` file transfer commands.

To replot a saved file later:

```powershell
python .\plot_pna_data.py .\data\phase_noise_YYYYMMDDTHHMMSSZ.csv --save .\data\replot.png
```

To compare named phase-noise captures from the collection folder on one plot:

```powershell
python .\plot_pna_data.py .\data\mw_resonance --compare-folder --save .\data\mw_resonance\comparison.png
```

The offset, RBW-ratio, XCORR-factor, and trace commands target the R&S FSWP.
Other R&S phase-noise models may use different commands or result formats;
verify the model and its programming manual before using this recorder.
