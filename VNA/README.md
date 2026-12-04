# R&S VNA periodic recorder

`vna_recorder.py` records the currently configured VNA trace periodically to a
CSV file. It does not configure a sweep: set up the measurement and trace on the
VNA first. The default trace is 1, the interval is 60 seconds, and the duration
is 12 hours.

Install `RsInstrument` and a compatible VISA implementation, then run:

```powershell
python vna_recorder.py 192.168.1.25 data\vna.csv
```

Options can change the trace, interval, and duration (duration is in seconds):

```powershell
python vna_recorder.py 192.168.1.25 data\vna.csv --interval 30 --duration 43200
```

Choose one or more S-parameters with `--s-parameters`. The recorder assigns
each requested parameter to a named ZVL trace (`OX_S11`, etc.) and saves each
parameter separately using the output path as a base name:

```powershell
python .\vna_recorder.py 10.255.6.21 data\measurement.csv --s-parameters S11,S21 --interval 10 --duration 43200
```

This produces `measurement_S11.csv` and `measurement_S21.csv`. The selected
trace setup on the ZVL is modified to create or redefine these named traces.

For a single sweep instead of a periodic recording, use `--single`. The
recorder asks for a capture name if `--name` is omitted and saves one named CSV
and magnitude plot per selected S-parameter directly in the parent folder of
the output path. This lets you choose a descriptive folder for each setup; an
optional `--collection-folder` can override that location:

```powershell
python .\vna_recorder.py 10.255.6.21 .\data\mw_resonance\s11_no_circulator --single --s-parameters S11 --name "resonator before tuning"
```

You can also set the sweep parameters. Frequencies and bandwidth are in Hz,
and source power is in dBm. Center and span must be given together. If omitted,
the VNA's current settings are kept.

```powershell
python .\vna_recorder.py 10.255.6.21 data\vna.csv --center 1.0e9 --span 2.0e8 --points 401 --if-bandwidth 1000 --power -10 --interval 10 --duration 43200
```

`--center` and `--span` set the frequency sweep. `--points` trades detail for
speed and file size. `--if-bandwidth` affects measurement noise and sweep time.
`--power` sets the source output level; use a level appropriate for the device
under test. These settings are applied once at the start of acquisition.

The CSV has one row per frequency point and sweep, with a UTC timestamp,
frequency in Hz, and the trace's real and imaginary values. The recorder uses
ZVL SCPI commands to select `Trc<n>`, select single sweep mode with immediate
triggering, initiate and synchronize one sweep, and read the stimulus axis and
complex trace. Ensure the selected trace exists in the active setup.

## Plot a recorded CSV

Install Matplotlib and NumPy if needed, then plot the default linear magnitude:

```powershell
python .\plot_vna_data.py data\vna.csv
```

The coolwarm colours progress from earlier (cool) to later (warm) sweeps. You
can plot dB magnitude, phase, unwrapped phase, real, or imaginary values and
optionally save an image. Phase is calculated from the saved real and imaginary
components:

```powershell
python .\plot_vna_data.py data\vna.csv --value magnitude_db --frequency-unit GHz --save data\vna.png
python .\plot_vna_data.py data\measurement.csv --s-parameter S21 --value phase
```

Phase is shown in degrees by default. Add `--phase-unit radians` to show
radians; use `--value unwrapped_phase` to unwrap phase jumps across frequency.

Plot one of the generated parameter files independently:

```powershell
python .\plot_vna_data.py data\measurement.csv --s-parameter S21 --value magnitude_db
```

The plot window is 12 by 7.5 inches. To keep long recordings readable, plots
show at most 12 sweeps by default, sampled evenly across the full recording
(cool colours are earlier, warm colours are later). Change the number or show
only the latest sweeps:

```powershell
python .\plot_vna_data.py data\measurement.csv --s-parameter S21 --max-sweeps 24
python .\plot_vna_data.py data\measurement.csv --s-parameter S21 --max-sweeps 8 --selection latest
```

Use `--max-sweeps 0` to plot every sweep.

## Plot a single collection on a Smith chart

Use the Smith chart option with a reflection parameter (`S11` or `S22`). The
trace path can be the unsuffixed recorder output base; the selected parameter
file is resolved automatically. Points and the connecting trace are coloured
from low to high frequency. If the CSV contains more than one collection, the
script prompts for a one-based integer index. You can also supply it directly
with `--measurement-index`:

```powershell
python .\plot_vna_data.py data\measurement.csv --smith-chart --s-parameter S11 --save data\smith_s11.png
python .\plot_vna_data.py data\measurement.csv --smith-chart --s-parameter S11 --measurement-index 2
```

The Smith chart uses the measured complex reflection coefficient, Γ. A trace
approaching the chart centre indicates a better match to the VNA reference
impedance at that frequency. The plot uses the bundled `will_smith_chart.png`
photo as a faint background; keep that image beside `plot_vna_data.py`.

## Plot a single collection on an Argand diagram

Use `--argand` to plot the selected S-parameter's real part against its
imaginary part, with the trace and points coloured by frequency. This works
with reflection or transmission data. If there are multiple timestamped
collections, enter the integer index shown in the prompt or pass
`--measurement-index`:

```powershell
python .\plot_vna_data.py data\measurement.csv --argand --s-parameter S11 --save data\argand_s11.png
python .\plot_vna_data.py data\measurement.csv --argand --s-parameter S11 --measurement-index 2
```

Overlay the named single captures in a folder, with the capture names shown in
the legend:

```powershell
python .\plot_vna_data.py .\data\mw_resonance\s11_no_circulator --compare-folder --s-parameter S11 --value magnitude_db
```

## Subtract a VNA background

`background_subtract.py` subtracts a background trace from a measurement trace.
The default operation is complex division: `S_measurement / S_background` at
each frequency. The background is interpolated onto the measurement frequency
points when needed. This complex ratio describes both the magnitude change and
the phase change in S11 (or the selected S-parameter); an Argand plot of the
ratio is saved as well. A ratio of `1 + 0j` means no change from background;
a ratio magnitude of 1 (0 dB) means the magnitude is unchanged, though the
phase may still differ.

Choose the operation with `--method divide`, `--method complex`, or
`--method magnitude`. `complex` subtracts the complex S-parameter values, while
`magnitude` subtracts scalar magnitudes without using phase. Choose the
frequency plot scale with `--scale linear` or `--scale db`. If omitted,
division and complex subtraction default to dB magnitude, while magnitude
subtraction defaults to linear.

For complex division, the frequency plot shows `|S_measurement / S_background|`
in linear units or `20 log10(|S_measurement / S_background|)` in dB. For
complex subtraction, it shows the magnitude of the complex residual in the
selected scale. For magnitude subtraction, linear scale plots the signed
`|measurement| - |background|`; dB scale plots
`20 log10(|measurement| / |background|)`. Magnitude mode does not create an
Argand plot.

Plot titles include the measurement and background filenames and identify the
subtraction method. If either file contains multiple
timestamped sweeps, it prompts for an integer index; use `--measurement-index`
and `--background-index` to select them directly.

```powershell
python .\background_subtract.py .\data\mw_resonance\s11_no_circulator\measurement_S11.csv .\data\mw_resonance\s11_no_circulator\background_S11.csv
```

Examples for the default division and the alternative subtraction modes:

```powershell
python .\background_subtract.py .\data\mw_resonance\s11_no_circulator\measurement_S11.csv .\data\mw_resonance\s11_no_circulator\background_S11.csv
python .\background_subtract.py .\data\mw_resonance\s11_no_circulator\measurement_S11.csv .\data\mw_resonance\s11_no_circulator\background_S11.csv --method divide --scale linear
python .\background_subtract.py .\data\mw_resonance\s11_no_circulator\measurement_S11.csv .\data\mw_resonance\s11_no_circulator\background_S11.csv --method magnitude --scale linear
python .\background_subtract.py .\data\mw_resonance\s11_no_circulator\measurement_S11.csv .\data\mw_resonance\s11_no_circulator\background_S11.csv --method magnitude --scale db
```

Use `--no-show` to save the plots without opening windows, `--no-plot` to write
only the subtracted CSV, or `--output-folder` to choose a different destination.

The same function can be imported into a notebook or script:

```python
from plot_vna_data import plot_vna_data

plot_vna_data("data/vna.csv", value="magnitude_db", frequency_unit="GHz")
```
