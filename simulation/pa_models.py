"""PA emulators. Operating point: v = u * a_ref * 10^(-ibo_db/20), u unit-RMS."""
import copy
import numpy as np
from .config_loader import load_yaml

def delay(x, m):
    if m == 0: return x
    y = np.zeros_like(x); y[m:] = x[:-m]; return y

class SalehPA:
    name, has_memory = "saleh", False
    def __init__(self, alpha_a, beta_a, alpha_phi, beta_phi, ibo_db, a_ref=None, **_):
        self.alpha_a, self.beta_a, self.alpha_phi, self.beta_phi, self.ibo_db = alpha_a, beta_a, alpha_phi, beta_phi, ibo_db
        self.a_ref = float(a_ref) if a_ref is not None else 1 / np.sqrt(beta_a)
    def drive_scale(self): return self.a_ref * 10 ** (-self.ibo_db / 20)
    def am_am(self, r): return self.alpha_a * r / (1 + self.beta_a * r ** 2)
    def am_pm(self, r): return self.alpha_phi * r ** 2 / (1 + self.beta_phi * r ** 2)
    def __call__(self, u):
        v = np.asarray(u) * self.drive_scale(); r = np.abs(v)
        return v * (self.alpha_a / (1 + self.beta_a * r ** 2)) * np.exp(1j * self.am_pm(r))
    def params(self):
        return dict(model="saleh", alpha_a=self.alpha_a, beta_a=self.beta_a, alpha_phi=self.alpha_phi, beta_phi=self.beta_phi, ibo_db=self.ibo_db, a_ref=self.a_ref)

class GMPPA:
    name, has_memory = "gmp", True
    def __init__(self, orders, static_coeffs, memory_linear, memory_nonlinear, cross_lag, memory_scale, a_ref, ibo_db, **_):
        self.orders = list(orders); self.c = {int(k): complex(*v) for k, v in static_coeffs.items()}
        self.mem_lin = [complex(*t) for t in memory_linear]; self.mem_nl = [complex(*t) for t in memory_nonlinear]
        self.cross = [(int(e["l"]), int(e["m"]), complex(*e["coeff"])) for e in cross_lag]
        self.memory_scale, self.a_ref, self.ibo_db = memory_scale, a_ref, ibo_db
    def drive_scale(self): return self.a_ref * 10 ** (-self.ibo_db / 20)
    def __call__(self, u):
        v = np.asarray(u, complex) * self.drive_scale(); av = np.abs(v); s = self.memory_scale; y = np.zeros_like(v)
        for k in self.orders:
            term = v * av ** (k - 1); taps = [1.0 + 0j] + [s * w for w in (self.mem_lin if k == 1 else self.mem_nl)]
            for l, w in enumerate(taps): y += self.c[k] * w * delay(term, l)
            if k >= 3:
                for l, m, b in self.cross: y += self.c[k] * s * b * delay(v, l) * delay(av, l + m) ** (k - 1)
        return y
    def params(self):
        d = dict(model="gmp", orders=self.orders, memory_scale=self.memory_scale, a_ref=self.a_ref, ibo_db=self.ibo_db)
        d.update({f"c{k}": self.c[k] for k in self.orders}); return d

def build_pa(cfg_or_path, ibo_db=None, **overrides):
    cfg = copy.deepcopy(load_yaml(cfg_or_path) if isinstance(cfg_or_path, str) else cfg_or_path); cfg.update(overrides)
    if ibo_db is not None: cfg["ibo_db"] = ibo_db
    model = cfg.pop("model"); return {"saleh": SalehPA, "gmp": GMPPA}[model](**cfg)

def build_active_pa(sys_cfg, **kw): return build_pa(sys_cfg["pa"][sys_cfg["pa"]["active"]], **kw)

def static_curve(pa, r_in):
    out = np.empty(len(r_in), complex)
    for i, r in enumerate(r_in): out[i] = pa(np.full(16, r, complex))[-1]
    return np.abs(out), np.angle(out)
