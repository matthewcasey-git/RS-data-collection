"""Edit these settings, then run ``python pna_recorder.py``."""

# IP address found on the analyser. This was visible in the supplied screenshot.
PNA_IP = "10.179.22.182"

# R&S FSWP phase-noise trace to read. The analyser must already be in its
# phase-noise application with a valid measurement configured.
TRACE = "TRACE1"  # TRACE1 through TRACE6

# Phase-noise scan settings. These are offset frequencies from the carrier,
# not the carrier frequency itself. In automatic half-decade mode, RBW is set
# as a percentage of the start offset of each half decade; XCORR is a factor.
MIN_OFFSET_HZ = 0.001
MAX_OFFSET_HZ = 2_000_000.0
RBW_PERCENT = 1.0
XCORR_FACTOR = 10.0
ESTIMATED_TIME_WARNING_SECONDS = 60.0

# Output files are created in this folder. Each run gets a unique timestamp.
OUTPUT_DIRECTORY = "data"
FILE_STEM = "phase_noise"

# Start a fresh measurement before reading it. Set False to read the latest
# trace already displayed on the instrument.
START_NEW_MEASUREMENT = True

# VISA resource protocol: INSTR (VXI-11) is the normal R&S LAN choice.
# Change to "hislip0" only if your instrument is configured to require HiSLIP.
VISA_PROTOCOL = "INSTR"
VISA_TIMEOUT_MS = 5_000
MEASUREMENT_TIMEOUT_SECONDS = 300.0
POLL_INTERVAL_SECONDS = 0.2

# Optional instrument-specific SCPI writes, sent before acquisition.
# Leave empty to preserve the front-panel measurement configuration.
SCPI_SETUP_COMMANDS: tuple[str, ...] = ()
