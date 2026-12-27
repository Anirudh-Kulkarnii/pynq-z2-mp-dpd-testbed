"""Novelty 1: drift-aware adaptive update. Controller-visible indicators only (feedback capture, no truth)."""
import numpy as np

class DriftMonitor:
    def __init__(self, dcfg, n_bins=12, warmup_blocks=3):
        self.c, self.n_bins, self.warm, self.seen = dcfg, n_bins, warmup_blocks, 0; self.hist = []; self.base = None
    def profile(self, x, yh, g_t):
        r = np.abs(x); edges = np.quantile(r, np.linspace(0, 1, self.n_bins + 1)); idx = np.clip(np.digitize(r, edges[1:-1]), 0, self.n_bins - 1)
        z = yh / g_t; g = slice(100, -100); r, z, idx, x = r[g], z[g], idx[g], x[g]; am = np.array([abs(np.sum(z[idx == b] * np.conj(x[idx == b]))) / np.sum(np.abs(x[idx == b]) ** 2) for b in range(self.n_bins)])
        pm = np.array([np.degrees(np.angle(np.sum(z[idx == b] * np.conj(x[idx == b])))) for b in range(self.n_bins)]); return am, pm
    def indicators(self, nmse_db, pred_db, x, yh, g_t):
        am, pm = self.profile(x, yh, g_t); out = dict(nmse=False, pred=False, amam=False, ampm=False); self.seen += 1
        if self.seen <= self.warm: return out, dict(am_dev=0.0, pm_dev=0.0)   # ignore start-up blocks (DPD not yet trained)
        if self.base is None or len(self.hist) < self.c["baseline_blocks"]:
            self.hist.append((nmse_db, pred_db, am, pm)); 
            if len(self.hist) == self.c["baseline_blocks"]:
                self.base = dict(nmse=np.mean([h[0] for h in self.hist]), pred=np.mean([h[1] for h in self.hist]), am=np.mean([h[2] for h in self.hist], 0), pm=np.mean([h[3] for h in self.hist], 0))
            return out, dict(am_dev=0.0, pm_dev=0.0)
        am_dev = float(np.max(np.abs(20 * np.log10(am / self.base["am"])))); pm_dev = float(np.max(np.abs(pm - self.base["pm"])))
        out["nmse"] = nmse_db > self.base["nmse"] + self.c["nmse_margin_db"]; out["pred"] = pred_db > self.base["pred"] + self.c["pred_margin_db"]
        out["amam"] = am_dev > self.c["amam_floor_db"]; out["ampm"] = pm_dev > self.c["ampm_floor_deg"]; return out, dict(am_dev=am_dev, pm_dev=pm_dev)

def predict_error_db(model, coeffs, x, yh, g_t, u):
    sl = slice(max(model.warmup, 100), len(x) - max(model.tail, 100)); p = model.apply(yh / g_t, coeffs)[sl]; return 10 * np.log10(np.sum(np.abs(p - u[sl]) ** 2) / np.sum(np.abs(u[sl]) ** 2))

def policy_fire(ind): return ind["nmse"] or ind["pred"] or ind["amam"] or ind["ampm"]
