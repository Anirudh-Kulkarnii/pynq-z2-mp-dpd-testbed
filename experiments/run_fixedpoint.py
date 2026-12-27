"""E12: word-length sweep of the bit-true datapath on the closed DPD->PA chain (software; shows how far the datapath can be narrowed)."""
import sys, csv, numpy as np; sys.path.insert(0, ".")
from simulation.config_loader import load_system
from simulation import signal_gen as sg, metrics as mt
from simulation.pa_models import build_pa
from algorithms.ila import run_ila, evaluate
from algorithms import fixedpoint as F
cfg = load_system(); wf = sg.generate(cfg["waveform"], cfg["seeds"]["train"]); wv = sg.generate(cfg["waveform"], cfg["selection"]["validation_seed"]); ORD, M = (1, 3, 5, 7), 5
rows = []
for pa_name in ("pa_saleh", "pa_gmp"):
    pa = build_pa(f"config/{pa_name}.yaml"); res = run_ila(pa, wf, cfg); mf, _, _ = evaluate(pa, wv, cfg, res["coeffs"])
    rows.append(dict(pa=pa_name, variant="float64", coef_w="-", basis_w="-", acpr=mf["acpr_worst_dbc"], evm=mf["evm_pct"], nmse=mf["nmse_db"], sat=0))
    for cf in (17, 15, 13, 11, 9, 7):
        for bf in (17, 15):
            fx = dict(F.FX, coef_frac=cf, coef_w=cf + 3, basis_frac=bf, basis_w=bf + 1); u, sat = F.dpd_fixed(wv.x, res["coeffs"], ORD, M, fx)
            m = mt.all_metrics(pa(u), wv, cfg["metrics"]); rows.append(dict(pa=pa_name, variant="fixed", coef_w=cf + 3, basis_w=bf + 1, acpr=m["acpr_worst_dbc"], evm=m["evm_pct"], nmse=m["nmse_db"], sat=sum(sat.values())))
            print(f"{pa_name} coef_w={cf+3:2d} basis_w={bf+1:2d} ACPR {m['acpr_worst_dbc']:.1f} EVM {m['evm_pct']:.3f} NMSE {m['nmse_db']:.1f} sat {sum(sat.values())}", flush=True)
with open("results/fixedpoint_sweep.csv", "w", newline="") as f: w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
print([ (r["pa"], round(r["acpr"],1)) for r in rows if r["variant"] == "float64"])
