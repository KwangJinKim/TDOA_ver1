"""Which scope channel carries the AFG tone?  Fits the tone on CH1-4 (AC, 0.2 V/div).

usage: python bench/find_tone.py [freq_Hz=1000] [afg_set_vpp=0.2]
Used to check cabling: AFG direct into a channel reads ~1.0x, through a good AFE board ~2.35-2.39x.
"""
import sys, time
from instruments import Scope, sine_fit

f0 = float(sys.argv[1]) if len(sys.argv) > 1 else 1000
vset = float(sys.argv[2]) if len(sys.argv) > 2 else 0.2
s = Scope(); chs = (1, 2, 3, 4); orig = s.save_ch(chs)
try:
    for c in chs:
        s.w(f"CH{c}:COUPling AC; :CH{c}:SCAle 0.2; :CH{c}:OFFSet 0; :CH{c}:POSition 0; :DISplay:GLObal:CH{c}:STATE ON")
    s.w("TRIGger:A:MODe AUTO"); time.sleep(2); s.single()
    for c in chs:
        t, v, _ = s.read(c); A, _ = sine_fit(v, t[1] - t[0], f0)
        print(f"CH{c}: {f0/1e3:g} kHz {A*1e3:8.2f} mVpp  (x{A/vset:.3f} of AFG setting)")
finally:
    s.restore_ch(orig); s.run()
