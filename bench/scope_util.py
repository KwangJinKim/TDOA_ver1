"""Small MSO64 utilities.

usage: python bench/scope_util.py idn             # *IDN?
       python bench/scope_util.py clear           # device clear after an aborted transfer
       python bench/scope_util.py probes          # probe type / attenuation / termination per channel
       python bench/scope_util.py stack|overlay   # one graticule per channel, or all overlaid
       python bench/scope_util.py zoom <s/div> <centre_s>   e.g. zoom 50e-6 100e-6
       python bench/scope_util.py unzoom
       python bench/scope_util.py run             # back to continuous acquisition
"""
import sys
from instruments import Scope

cmd = sys.argv[1] if len(sys.argv) > 1 else "idn"
s = Scope(timeout_ms=20000)
if cmd == "idn":
    print(s.q("*IDN?"))
elif cmd == "clear":
    print("IDN:", s.clear())
elif cmd == "probes":
    for c in (1, 2, 3, 4):
        print(f"CH{c}: type {s.q(f'CH{c}:PRObe:ID:TYPe?')} | gain {s.q(f'CH{c}:PRObe:GAIN?')} | term {s.q(f'CH{c}:TERmination?')}")
elif cmd in ("stack", "overlay"):
    s.w("DISplay:WAVEView1:VIEWStyle " + ("STACKed" if cmd == "stack" else "OVErlay"))
    print("view", s.q("DISplay:WAVEView1:VIEWStyle?"))
elif cmd == "zoom":
    sc, ctr = float(sys.argv[2]), float(sys.argv[3])
    rec = 10 * float(s.q("HORizontal:SCAle?")); hpos = float(s.q("HORizontal:POSition?"))
    s.w("DISplay:WAVEView1:ZOOM:ZOOM1:STATe ON")
    s.w(f"DISplay:WAVEView1:ZOOM:ZOOM1:HORizontal:WINSCALe {sc}")
    s.w(f"DISplay:WAVEView1:ZOOM:ZOOM1:HORizontal:POSition {hpos + ctr / rec * 100}")
    print("zoom", s.q("DISplay:WAVEView1:ZOOM:ZOOM1:HORizontal:WINSCALe?"), "s/div @", s.q("DISplay:WAVEView1:ZOOM:ZOOM1:HORizontal:POSition?"), "%")
elif cmd == "unzoom":
    s.w("DISplay:WAVEView1:ZOOM:ZOOM1:STATe OFF"); print("zoom off")
elif cmd == "run":
    s.run(); print("running")
else:
    sys.exit(__doc__)
