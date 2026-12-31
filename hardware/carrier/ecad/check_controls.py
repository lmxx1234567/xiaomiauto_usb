"""Electrical screens, not physical GPIO/EMC/optics/boot qualification."""
rail_max=3.3*1.05
rail_min=3.3*.95
# Reference module presence contact is grounded via R19; two carrier resistors
# limit CM4 presence current and leave gate firmly low only if fitted.
gate_max=5.735*(1020/(98000+1020))
present_current=5.735/(98000+980)
print(f"Presence gate max {gate_max:.4f} V; test contact current < {present_current*1e6:.1f} uA.")
assert gate_max<.1
# Switch SKRPANE010: 1 V/10uA minimum, 500mohm initial contact resistance.
pressed_max=rail_max*(1020+.5)/(9800+1020+.5)
contact_current=rail_min/(10200+1020+.5)
output_short=rail_max/980
print(f"Button pressed {pressed_max:.3f}V worst-case resistor ratio; contact current > {contact_current*1e3:.3f}mA; accidental GPIO-output short < {output_short*1e3:.3f}mA.")
assert contact_current>10e-6 and pressed_max<.4
# Input high/low thresholds and internal pull bias need module validation.
# At 5mA the chosen LEDs specify VF 1.7..2.3 V; extrapolated typical
# estimate below 5mA is not guaranteed. The short bound is independent of VF.
led_nominal=(3.3-2.0)/1000
print(f"Indicator nominal {led_nominal*1e3:.2f}mA assuming 2V drop; absolute resistor short screen {output_short*1e3:.3f}mA per output. Confirm drive/brightness with light pipes.")
