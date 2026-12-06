# The shift every sensor on a yoke shares

What moved way 5 on yoke A by tens of mA with nothing connected, and how a correction from the
dead ways was chosen ([#155](https://github.com/XDGFX/blade-reader/issues/155)).

## Data

- `data/yoke-a-raw-2026-12-03.txt.gz`: yoke A, 3 Dec 22:15 to 4 Dec 22:15 AEDT, one line per
  10 s. Fields: epoch seconds, sweeps averaged, the twelve ways' sense lines in mV at the ADC pin
  (the even arm's still divided by 0.820), the even arm's Vbe, then the odd and even arms'
  GND-tied mux channels. Taken from a debug build that logged these means as `RAW` lines.
- Ways 5, 7, 8 and 11 were live all day; the rest were dead. Way 5 is fused with nothing
  connected.
- `data/yokes-ab-raw-2026-12-05.txt.gz`: both yokes on main at `d29874b`, 5 Dec 11:21 to
  6 Dec 11:21 AEDT, from the validation run before `v0.7.0`. Each line starts with the yoke, A or
  B, then the day and time in AEST (the recorder's clock) and epoch seconds. Each `RAW` line holds the same fields as above, then `SH`
  and the odd and even arms' shift in mV, then `CUR` and the twelve ways' published currents.
  The `zeroed` lines are each zero as it was taken. With the shift taken off, it gave the
  crosstalk fractions in the firmware reference's known errors.
- `data/common_mode.py` replays the first file:
  `uv run --with pandas --with numpy python -I docs/research/data/common_mode.py docs/research/data/yoke-a-raw-2026-12-03.txt.gz`.

## Findings

- **Every way moves together.** In the day's six biggest two-minute steps, way 5, way 11 and
  all eight dead ways moved the same way in Vout, by 0.3–1.0 mV, on both arms. The arms read
  current with opposite signs, so in Home Assistant the odd ways rise as the even ways fall.
- **Probably the ADC.** A step's size grows with the voltage read: about 0.1–0.3 mV on the GND
  channels, 0.2–0.5 mV on the diode at 0.59 V and 0.5–0.9 mV on the sense lines at about
  1.65 V. That fits the ADC's reference moving by about 0.05 % plus a small offset. The even arm
  moves a little less than that predicts, so this is likely, not proven.
- **The GND channels can't stand in.** They move 15–30 % as much, and over the day correlate
  with way 5 at r = −0.52.
- **Temperature, crosstalk and the battery and solar currents don't explain it.**

## Choosing the correction

Each dead way in turn stands for a live way with no load. The other dead ways predict its shift
and the replay scores what is left.

| Scheme | Way 5, sd | Dead ways, sd |
|---|---|---|
| None, as the firmware was | 13.9 mA | 4.8–12.8 mA |
| Median of the arm's other dead ways, each re-zeroed hourly | 18.7 mA | worse |
| Median of the arm's other dead ways, each keeping its first zero | 5.5 mA | 1.8–7.0 mA |
| Both arms pooled, even arm scaled ×1.5 | 6.1 mA | about the same |

- **Re-zeroing the references makes it worse.** Each re-zero carries the shift's level forward
  with that zero's noise, and over 24 re-zeros the level walks about as far as the shift
  itself. A reference keeps the zero it joined with.
- **Each arm on its own is as good as pooling** and needs no scale between the arms.
- **The scale stays at 1.** Way 5 moves about 1.14 times the odd arm's median, but the factor
  differs by way, and at 1 every way already improves two to four times.

The replay starts every way at the same moment, so it can't show what a reboot does. On yoke A,
the first build anchored the shift at 0 at boot and left way 5 about 45 mA out, the shift it had
moved since its zero. The firmware now carries the level over a reboot through the stored zeros
(`docs/reference/firmware.md`, Current).
