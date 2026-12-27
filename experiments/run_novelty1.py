"""Drift scenario: PA parameters drift (beta_a up, alpha_phi up) over 60 blocks; compare never / every-block / drift-aware / periodic(10)."""
import sys, json, numpy as np; sys.path.insert(0, ".")
from simulation.config_loader import load_system, load_yaml
from simulation import signal_gen as sg, metrics as mt
from simulation.feedback import FeedbackPath
from simulation.pa_models import build_pa
from simulation.closed_loop import ClosedLoop
from algorithms.models import MPModel
from algorithms.adaptive_control import DriftMonitor, predict_error_db, policy_fire
cfg = load_system(); pa_cfg = load_yaml("config/pa_saleh.yaml"); NB = 60
def pa_at(k):
    f = max(0, k - 15) / (NB - 15); return build_pa(pa_cfg, beta_a=pa_cfg["beta_a"] * (1 + 0.5 * f), alpha_phi=pa_cfg["alpha_phi"] * (1 + 0.5 * f))
def run(policy):
    loop = ClosedLoop(MPModel((1, 3, 5, 7), 5), cfg, FeedbackPath(7.3, 37, 0.8, 60, seed=3003)); mon = DriftMonitor(cfg["drift"]); rows = []
    for k in range(NB):
        wf = sg.generate(cfg["waveform"], 5000 + k); pa = pa_at(k); u, y, yh, meas = loop.capture(pa, wf); t = mt.all_metrics(y, wf, cfg["metrics"])
        pred = predict_error_db(loop.model, loop.c, wf.x, yh, loop.g_t, u); ind, dev = mon.indicators(meas["nmse_db"], pred, wf.x, yh, loop.g_t)
        if k < 3: fire = True                      # initial training for every policy
        elif policy == "never": fire = False
        elif policy == "every": fire = True
        elif policy == "periodic10": fire = k % 10 == 0
        else: fire = policy_fire(ind)
        if fire: r = loop.update(u, yh, wf)
        rows.append(dict(block=k, policy=policy, fired=bool(fire), acpr=t["acpr_worst_dbc"], evm=t["evm_pct"], nmse=t["nmse_db"], **{f"ind_{a}": b for a, b in ind.items()}))
    return rows
res = {p: run(p) for p in ("never", "every", "periodic10", "drift_aware")}
import csv, os; os.makedirs("results", exist_ok=True)
with open("results/novelty1_drift.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(res["never"][0].keys())); w.writeheader(); [w.writerow(r) for rows in res.values() for r in rows]
for p, rows in res.items():
    a = np.array([r["acpr"] for r in rows]); print(f"{p:12s} updates={sum(r['fired'] for r in rows):2d}  final ACPR={a[-1]:.1f}  worst ACPR after block 20={a[20:].max():.1f}  mean={a[10:].mean():.1f}")
