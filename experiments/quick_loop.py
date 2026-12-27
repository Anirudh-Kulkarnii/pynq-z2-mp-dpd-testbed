import sys, numpy as np; sys.path.insert(0, ".")
from simulation.config_loader import load_system
from simulation import signal_gen as sg, metrics as mt
from simulation.feedback import FeedbackPath
from simulation.pa_models import build_pa
from simulation.closed_loop import ClosedLoop
from algorithms.models import MPModel
cfg = load_system(); wf = sg.generate(cfg["waveform"], cfg["seeds"]["train"]); pa = build_pa("config/pa_saleh.yaml")
fb = FeedbackPath(7.3, 37, 0.8, 60, seed=3003); loop = ClosedLoop(MPModel((1,3,5,7),5), cfg, fb)
for k in range(6):
    u, y, yh, meas = loop.capture(pa, wf); t = mt.all_metrics(y, wf, cfg["metrics"])
    print(k, f"truth ACPR {t['acpr_worst_dbc']:.1f} EVM {t['evm_pct']:.3f} NMSE {t['nmse_db']:.1f} | measured NMSE {meas['nmse_db']:.1f} d={meas['delay']:.3f} ph={meas['phase_deg']:.1f}")
    r = loop.update(u, yh, wf)
    if not r["accepted"]: print("rejected", r["reasons"]); break
