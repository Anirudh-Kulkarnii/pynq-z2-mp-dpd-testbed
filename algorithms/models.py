"""DPD model abstraction: MPModel (== mp_dpd) and GMPModel (aligned + lagging + leading cross terms)."""
import numpy as np
from .mp_dpd import mp_basis

def shift(x, m):
    if m == 0: return x
    y = np.zeros_like(x)
    if m > 0: y[m:] = x[:-m]
    else: y[:m] = x[-m:]
    return y

class MPModel:
    kind = "mp"
    def __init__(self, orders=(1, 3, 5, 7), memory=5):
        self.orders, self.memory = tuple(orders), int(memory); self.n_coeffs = len(self.orders) * self.memory
        self.warmup, self.tail = self.memory - 1, 0; self.name = f"MP(P{max(self.orders)},M{self.memory})"
    def basis(self, x): return mp_basis(x, self.orders, self.memory)
    def apply(self, x, c): return self.basis(x) @ c
    def identity(self):
        c = np.zeros(self.n_coeffs, complex); c[self.orders.index(1) * self.memory] = 1.0; return c

class GMPModel:
    kind = "gmp"
    def __init__(self, Ka=(1, 3, 5, 7), La=5, Kb=(3, 5), Lb=2, Mb=2, Kc=(3,), Lc=1, Mc=1, name=None):
        self.Ka, self.La, self.Kb, self.Lb, self.Mb, self.Kc, self.Lc, self.Mc = tuple(Ka), La, tuple(Kb), Lb, Mb, tuple(Kc), Lc, Mc
        na, nb, nc = len(self.Ka) * La, len(self.Kb) * Lb * Mb, len(self.Kc) * Lc * Mc
        self.n_aligned, self.n_lag, self.n_lead, self.n_coeffs = na, nb, nc, na + nb + nc
        self.warmup = max(La - 1, (Lb - 1 + Mb) if nb else 0, Lc - 1 if nc else 0); self.tail = Mc if nc else 0
        self.name = name or f"GMP({self.n_coeffs})"
    def basis(self, x):
        x = np.asarray(x, complex); env = np.abs(x); cols = []
        for k in self.Ka:
            t = x * env ** (k - 1); cols += [shift(t, l) for l in range(self.La)]
        for k in self.Kb:
            for l in range(self.Lb):
                for m in range(1, self.Mb + 1): cols.append(shift(x, l) * shift(env, l + m) ** (k - 1))
        for k in self.Kc:
            for l in range(self.Lc):
                for m in range(1, self.Mc + 1): cols.append(shift(x, l) * shift(env, l - m) ** (k - 1))
        return np.stack(cols, axis=1)
    def apply(self, x, c): return self.basis(x) @ c
    def identity(self):
        c = np.zeros(self.n_coeffs, complex); c[self.Ka.index(1) * self.La] = 1.0; return c

def candidate_models():
    return [MPModel((1, 3), 3), MPModel((1, 3, 5), 3), MPModel((1, 3, 5, 7), 5),
            GMPModel(Ka=(1, 3, 5, 7), La=5, Kb=(3, 5), Lb=2, Mb=2, Kc=(3,), Lc=1, Mc=1, name="GMP-S"),
            GMPModel(Ka=(1, 3, 5, 7), La=5, Kb=(3, 5, 7), Lb=3, Mb=3, Kc=(3, 5), Lc=2, Mc=2, name="GMP-L")]
