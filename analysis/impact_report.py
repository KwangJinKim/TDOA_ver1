"""Re-analyse a saved impact record: onset, peaks, clipping and longest flat run (limit/slew artefact check).

usage: python analysis/impact_report.py data/wait_150746.npz
"""
import numpy as np, sys
f = sys.argv[1]; z = np.load(f); SENS = 0.231
print(f"{'ch':>3} {'base DC V':>9} {'onset ms':>9} {'peak + g':>9} {'peak - g':>9} {'pk-pk g':>8} {'t_peak ms':>9} {'min V':>6} {'max V':>6} {'clipped':>8} {'flat-run max us':>15}")
for c in (1, 2, 3, 4):
    tt, v = z[f"t{c}"], z[f"v{c}"]
    base = v[tt < -15e-3].mean(); nz = v[tt < -15e-3].std()
    g = (v - base) / SENS
    on = np.where(np.abs(v - base) > max(10 * nz, 0.05))[0]; onset = tt[on[0]] * 1e3 if len(on) else np.nan
    ip = np.argmax(g); im = np.argmin(g)
    clip = np.any((v < 0.15) | (v > 4.78))   # real J2 rails ~0 V / 4.82 V
    # longest run of (almost) constant samples during the event -> slew/limit artefact check
    dv = np.abs(np.diff(v)); flat = dv < 2e-4; best = run = 0
    m = (tt[1:] > onset * 1e-3) & (tt[1:] < onset * 1e-3 + 10e-3) if len(on) else np.zeros_like(flat)
    for x in flat & m:
        run = run + 1 if x else 0; best = max(best, run)
    print(f"{c:>3} {base:>9.3f} {onset:>9.2f} {g[ip]:>9.2f} {g[im]:>9.2f} {g[ip]-g[im]:>8.2f} {tt[ip]*1e3:>9.2f} {v.min():>6.3f} {v.max():>6.3f} "
          f"{'YES' if clip else 'no':>8} {best*(tt[1]-tt[0])*1e6:>15.1f}")
