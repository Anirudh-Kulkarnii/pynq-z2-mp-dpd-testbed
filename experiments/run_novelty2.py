"""Novelty 2: automatic delay/phase alignment. (a) estimator accuracy sweep, (b) closed-loop ACPR with alignment vs WITHOUT alignment (controller assumes zero delay/phase)."""
import sys, csv, numpy as np; sys.path.insert(0, ".")
from simulation.config_loader import load_system
from simulation import signal_gen as sg, metrics as mt
from simulation.feedback import FeedbackPath
from simulation.pa_models import build_pa
from simulation.closed_loop import ClosedLoop
from algorithms.alignment import align
from algorithms.models import MPModel
from algorithms.mp_dpd import ls_extract
cfg = load_system(); wf = sg.generate(cfg["waveform"], cfg["seeds"]["train"]); pa = build_pa("config/pa_saleh.yaml"); yy = pa(wf.x); rng = np.random.default_rng(11); rows = []
for snr in (60, 40, 30, 20):
    errs_d, errs_p = [], []
    for _ in range(20):
        d, ph = rng.uniform(-20, 20), rng.uniform(-180, 180); est = align(yy, FeedbackPath(d, ph, rng.uniform(0.3, 1.2), snr, seed=int(rng.integers(1e6)))(yy))[1]
        errs_d.append(abs(est["delay"] - d)); errs_p.append(abs((est["phase_deg"] - ph + 180) % 360 - 180))
    rows.append(dict(kind="estimator", snr_db=snr, max_delay_err=max(errs_d), rms_delay_err=float(np.sqrt(np.mean(np.square(errs_d)))), max_phase_err_deg=max(errs_p))); print(rows[-1])
def loop_unaligned(d, ph):
    fb = FeedbackPath(d, ph, 0.8, 60, seed=3003); mdl = MPModel((1, 3, 5, 7), 5); c = mdl.identity(); y_fb = fb(pa(mdl.apply(wf.x, c))); g_t = cfg["dpd"]["target_peak_fraction"] * np.max(np.abs(y_fb)) / np.max(np.abs(wf.x))
    for _ in range(4):
        u = mdl.apply(wf.x, c); y_fb = fb(pa(u)); A = mdl.basis(y_fb / g_t); c, _ = ls_extract(A[100:-100], u[100:-100]); 
    return mt.all_metrics(pa(mdl.apply(wf.x, c)), wf, cfg["metrics"])
for d, ph in ((0.0, 0.0), (0.3, 0), (2.0, 0), (7.3, 37), (-3.8, -120)):
    loop = ClosedLoop(MPModel((1, 3, 5, 7), 5), cfg, FeedbackPath(d, ph, 0.8, 60, seed=3003))
    for _ in range(5):
        u, y, yh, _m = loop.capture(pa, wf); loop.update(u, yh, wf)
    ta = mt.all_metrics(pa(loop.model.apply(wf.x, loop.c)), wf, cfg["metrics"]); tu = loop_unaligned(d, ph)
    rows.append(dict(kind="closed_loop", delay=d, phase_deg=ph, acpr_aligned=ta["acpr_worst_dbc"], acpr_unaligned=tu["acpr_worst_dbc"], evm_aligned=ta["evm_pct"], evm_unaligned=tu["evm_pct"]))
    print(f"d={d:5.1f} ph={ph:5.0f}: ACPR aligned {ta['acpr_worst_dbc']:.1f}  unaligned {tu['acpr_worst_dbc']:.1f}  | EVM aligned {ta['evm_pct']:.3f}% unaligned {tu['evm_pct']:.2f}%")
keys = sorted({k for r in rows for k in r}); 
with open("results/novelty2_alignment.csv", "w", newline="") as f: w = csv.DictWriter(f, fieldnames=keys); w.writeheader(); w.writerows(rows)
