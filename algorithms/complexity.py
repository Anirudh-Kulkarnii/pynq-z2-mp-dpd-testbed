"""Analytical FPGA cost model (ESTIMATES, not synthesis). GMP has no RTL implementation."""
import math
from . import fixedpoint as fxp

def cost(model, fx=fxp.FX):
    K = model.n_coeffs
    if model.kind == "mp":
        NP = len(model.orders); M = model.memory; env = (2 + max(NP - 2, 0)) if NP > 1 else 0; bm = 2 * (NP - 1)
        dl = NP * (M - 1) * 2 * fx["basis_w"]; lat = 1 + 2 * NP + 2 + math.ceil(math.log2(max(K, 2))) + 1 + 1 + 1; kmax = max(model.orders)
    else:
        kmax = max(set(model.Ka) | set(model.Kb) | set(model.Kc)); NP = len(model.Ka); em = (kmax - 1) // 2; env = 2 + max(em - 1, 0)
        bm = 2 * len([k for k in model.Ka if k > 1]) + 2 * (model.n_lag + model.n_lead)
        xd = max(model.La, model.Lb, model.Lc) - 1 + model.Mc; ed = (model.Lb - 1 + model.Mb) if model.n_lag else 0
        dl = len(model.Ka) * (model.La - 1) * 2 * fx["basis_w"] + xd * 2 * fx["basis_w"] + len(set(model.Kb) | set(model.Kc)) * (ed + model.Mc + 1) * fx["env_w"]
        lat = 1 + max(em, 1) + 2 + math.ceil(math.log2(max(K, 2))) + 1 + 1 + model.Mc
    return dict(model=model.name, kind=model.kind, n_coeffs=K, real_mults=4 * K + env + bm, coef_mults=4 * K,
                dsp_est=4 * K + bm + 2 + 2 * max((kmax - 1) // 2 - 1, 0), delay_line_bits=dl, coef_bank_bits=2 * K * 2 * fx["coef_w"],
                latency_cycles=lat, note="analytical estimate" + ("" if model.kind == "mp" else "; no RTL for GMP"))
