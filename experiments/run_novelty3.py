"""Novelty 3: complexity-aware MP/GMP selection. Selector = escalate cheapest->costliest, stop at first candidate meeting targets on FEEDBACK-MEASURED
validation metrics. Oracle = exhaustive evaluation of ALL candidates on TRUE PA-output validation metrics, cheapest passing. Cost = analytical DSP estimate."""
import sys, csv, os, numpy as np; sys.path.insert(0, ".")
from simulation.config_loader import load_system, load_yaml
from simulation import signal_gen as sg, metrics as mt
from simulation.feedback import FeedbackPath
from simulation.pa_models import build_pa
from algorithms.models import candidate_models
from algorithms.complexity import cost
from algorithms.ila import run_ila, evaluate
cfg = load_system(); S = cfg["selection"]; wf_tr = sg.generate(cfg["waveform"], cfg["seeds"]["train"]); wf_va = sg.generate(cfg["waveform"], S["validation_seed"])
cands = sorted(candidate_models(), key=lambda m: cost(m)["dsp_est"]); costs = {m.name: cost(m)["dsp_est"] for m in cands}
conds = [("saleh_ibo4", "pa_saleh", dict(ibo_db=4)), ("saleh_ibo6", "pa_saleh", dict(ibo_db=6)), ("saleh_ibo8", "pa_saleh", dict(ibo_db=8)), ("saleh_ibo10", "pa_saleh", dict(ibo_db=10)),
         ("gmp_mem0", "pa_gmp", dict(memory_scale=0.0)), ("gmp_mem0.5", "pa_gmp", dict(memory_scale=0.5)), ("gmp_mem1", "pa_gmp", dict()), ("gmp_mem1.5", "pa_gmp", dict(memory_scale=1.5)),
         ("gmp_mem2", "pa_gmp", dict(memory_scale=2.0)), ("gmp_ibo6", "pa_gmp", dict(ibo_db=6)), ("gmp_ibo10", "pa_gmp", dict(ibo_db=10))]
def noise_corrected(m, snr_db, bw_hz, fs_hz):
    """Remove the KNOWN feedback-noise contribution (SNR is a property of the feedback receiver) from measured EVM and ACPR."""
    n = 10 ** (-snr_db / 10); c = dict(m)
    c["evm_pct"] = 100 * np.sqrt(max((m["evm_pct"] / 100) ** 2 - n, 1e-12))
    c["acpr_worst_dbc"] = 10 * np.log10(max(10 ** (m["acpr_worst_dbc"] / 10) - n * bw_hz / fs_hz, 1e-12)); return c
def ok(m): return m["acpr_worst_dbc"] <= S["acpr_target_dbc"] and m["evm_pct"] <= S["evm_target_pct"]
rows = []; os.makedirs("results", exist_ok=True)
for name, pa_name, ov in conds:
    pa = build_pa(f"config/{pa_name}.yaml", **ov); fb = FeedbackPath(0, 0, 1.0, cfg["loop"]["feedback_snr_db"]); table = {}
    for m in cands:
        r = run_ila(pa, wf_tr, cfg, fb_snr_db=cfg["loop"]["feedback_snr_db"], model=m); tru, _, _ = evaluate(pa, wf_va, cfg, r["coeffs"], model=m)
        u = m.apply(wf_va.x, r["coeffs"]); y_meas = fb(pa(u)); meas = noise_corrected(mt.all_metrics(y_meas, wf_va, cfg["metrics"]), cfg["loop"]["feedback_snr_db"], cfg["metrics"].get("channel_bw_hz", 18e6), cfg["waveform"]["fs_hz"] if "fs_hz" in cfg["waveform"] else 122.88e6); table[m.name] = (tru, meas)
    oracle = next((m.name for m in cands if ok(table[m.name][0])), None); sel = None; trained = 0
    for m in cands:
        trained += 1
        if ok(table[m.name][1]): sel = m.name; break
    sel = sel or cands[-1].name; best = min(cands, key=lambda m: table[m.name][0]["acpr_worst_dbc"]).name
    rows.append(dict(condition=name, selected=sel, oracle=oracle or "none", match=(sel == oracle), sel_dsp=costs[sel], full_dsp=costs[cands[-1].name], dsp_saving_pct=100 * (1 - costs[sel] / costs[cands[-1].name]),
                     sel_acpr=table[sel][0]["acpr_worst_dbc"], sel_evm=table[sel][0]["evm_pct"], meets_target_true=ok(table[sel][0]), trainings_run=trained, best_acpr_candidate=best))
    print(f"{name:12s} selected {sel:12s} oracle {str(oracle):12s} DSP {costs[sel]:4d} (full {costs[cands[-1].name]}) ACPR {table[sel][0]['acpr_worst_dbc']:.1f} EVM {table[sel][0]['evm_pct']:.3f} true-target {ok(table[sel][0])} trainings {trained}/{len(cands)}", flush=True)
with open("results/novelty3_selection.csv", "w", newline="") as f: w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
print("candidate costs (analytical estimate):", costs)
print(f"targets met (true PA output): {sum(r['meets_target_true'] for r in rows)}/{len(rows)}; selector == oracle: {sum(r['match'] for r in rows)}/{len(rows)}; mean DSP saving vs largest: {np.mean([r['dsp_saving_pct'] for r in rows]):.0f}%")
