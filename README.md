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

The same function can be imported into a notebook or script:

```python
from plot_vna_data import plot_vna_data

plot_vna_data("data/vna.csv", value="magnitude_db", frequency_unit="GHz")
```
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

The same function can be imported into a notebook or script:

```python
from plot_vna_data import plot_vna_data

plot_vna_data("data/vna.csv", value="magnitude_db", frequency_unit="GHz")
```
