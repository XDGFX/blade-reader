# Changes for the next revision

What rev C should change from rev B, and what can be done on an installed rev B meanwhile. Each
item links its issue; a decision taken moves into `docs/design.md`.

## The board's supply current under each sensor

**Status:** suspected, not yet confirmed. Raised 2026-12-07.

**Symptom.** Way 5 on yoke A (Kitchen Lights) reads about 40 mA, 1.2 W at 27 V, with only
unterminated wires on it. The 5–6 Dec validation log on `d29874b` gives a mean of 0.040 A with a
5 mA sd over 24 h. The reading doesn't follow the odd arm's shift (r = 0.18) or the board's
temperature (r = 0.07, over about 10 °C). It came back unchanged after a fresh zero taken after a
reboot.

**Suspected cause.** Every way feeds VSUP through its own SS210, tapped on the line side. The tap
is before the sensor, so the supply current is never in the sensor's primary. The diode,
though, stands outboard of the load's IP pins, and the line copper reaches it by a strip 0.8 mm
wide under the sensor's body, beside the IP pins (Copper, `docs/design.md`). The CC6905 measures
the field at its die, and a current running under the package in the primary's direction adds
to it. The design flagged this as unmeasured.

The board draws about 1 W, roughly 35–40 mA at 27 V, which matches way 5. The diodes don't share
evenly. A diode's current changes about tenfold every 60 mV, so the way with the highest anode
voltage carries most of the supply. That's usually a fitted way with no load, since it has no
drop across its fuse. The split also depends on each fuse's resistance and on the diodes' own
spread of tens of mV, and the board can measure neither, so firmware can't predict each way's
share. A way only zeros while dead, when it carries none of the supply, so the zero doesn't
remove it. The radio-related zero shift (5–17 mA on the even arm, Known errors in
`docs/reference/firmware.md`) may be the same effect, since transmitting changes the draw.

**To confirm.** Pull way 5's fuse on yoke A for about 2 minutes. If this is the cause, ways 7, 8
and 11 rise by about 40 mA between them while it's out. If they don't move, it isn't the supply
current.

**Rev C.** Keep the supply's feed out from under the sensor. Either put the SS210 on the line
side of the sensor, at the finger's root or on the chin, or route its feed away from the
package. The neck at the finger's root is already tight with the divider and caps, so this
reopens the Copper row. Recheck the line's path resistance after the change.

**Installed rev B.** Two options:

- **Fit an offset.** Leave the board alone. Once the coupling is measured, correct the total
  current by the coupling times the board's draw. Each way's share stays unknown.
- **Feed the supply on its own.** Take off the twelve way SS210s and feed TP5 (VSUP) from the
  panel's positive feed through a lead with its own fuse and one SS210. Then nothing runs under
  a sensor but its own way's current. It costs a lead and a fuse at the install. It also undoes
  the Power row: the board no longer runs from whichever way is live. The lead's diode still
  blocks reverse polarity. This needs Cal's explicit decision.

## A reference for the shift every sensor shares

**Status:** open, [#156](https://github.com/XDGFX/blade-reader/issues/156); trial on rev B in
[#157](https://github.com/XDGFX/blade-reader/issues/157).

Every sensor on a yoke reads a shift of about ±1 mV that moves through the day, most likely
the ADC's reference ([shift](research/shift.md)). The firmware corrects it from the dead ways
([#155](https://github.com/XDGFX/blade-reader/issues/155)), but a panel with every way fitted
has none.

**Rev C, one of:**

1. **A precision voltage on an ADC pin**, near 1.65 V, read every sweep. It tracks the ADC's
   reference but not a shift in the sensors.
2. **A reference sensor**, a CC6905 with no current through it, on a spare mux channel (mux 1's
   Y0 or Y15). It catches the shift whatever the cause, and the sensors' temperature drift too.
   It costs area on the chin. The sensor is already on the board, so it adds no extended fee.

#157's trial decides between them. If a shunt reference on GPIO0 steps with the dead ways,
option 1 is enough. If not, rev C needs option 2.

**Installed rev B.** #157's bodge: a shunt reference of about 1.2 V fed from TP4 (3V3), returned
to TP6 (GND), with a flying lead to GPIO0's castellated pad.
