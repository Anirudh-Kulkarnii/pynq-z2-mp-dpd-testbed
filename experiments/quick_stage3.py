import sys, numpy as np; sys.path.insert(0, ".")
from simulation.config_loader import load_system
from simulation import signal_gen as sg
from simulation.pa_models import build_pa
from algorithms.ila import run_ila, evaluate
from algorithms.fixedpoint import dpd_fixed
from simulation import metrics as mt
cfg = load_system(); wf = sg.generate(cfg["waveform"], cfg["seeds"]["train"])
for name in ("pa_saleh", "pa_gmp"):
    pa = build_pa(f"config/{name}.yaml"); r = run_ila(pa, wf, cfg); m, u, y = evaluate(pa, wf, cfg, r["coeffs"])
    print(name, {k: round(float(v), 3) for k, v in m.items() if k in ("acpr_db","acpr_lo_db","acpr_hi_db","evm_pct","nmse_db","peak_ratio")}, "iters", len(r["history"]))
    if name == "pa_saleh":
        uf, sat = dpd_fixed(wf.x, r["coeffs"], (1,3,5,7), 5); mf = mt.all_metrics(pa(uf), wf, cfg["metrics"]); print(" fixed:", {k: round(float(v),3) for k,v in mf.items()}, sat)
