"""ACPR, EVM, NMSE - computed from sample arrays; nothing hardcoded."""
import numpy as np
from scipy import signal
from .signal_gen import demod

def psd(x, fs, nperseg=2048, noverlap=1024):
    f, p = signal.welch(x, fs=fs, window="hann", nperseg=nperseg, noverlap=noverlap, return_onesided=False, detrend=False, scaling="density")
    return np.fft.fftshift(f), np.fft.fftshift(p)

def band_power(f, p, lo, hi):
    m = (f >= lo) & (f <= hi); return np.sum(p[m]) * (f[1] - f[0])

def acpr_db(x, fs, mc):
    f, p = psd(x, fs, mc["welch_nperseg"], mc["welch_noverlap"]); bw = mc["channel_bw_hz"]; pm = band_power(f, p, -bw / 2, bw / 2); out = {}
    for tag, off in zip(("acpr", "acpr2"), mc["adjacent_offsets_hz"]):
        lo = 10 * np.log10(band_power(f, p, -off - bw / 2, -off + bw / 2) / pm); up = 10 * np.log10(band_power(f, p, off - bw / 2, off + bw / 2) / pm)
        out[f"{tag}_lower_dbc"], out[f"{tag}_upper_dbc"], out[f"{tag}_worst_dbc"] = lo, up, max(lo, up)
    return out

def ls_gain(y, x): return np.vdot(x, y) / np.vdot(x, x)

def nmse_db(y, x):
    g = ls_gain(y, x); num = max(np.sum(np.abs(y - g * x) ** 2), 1e-30 * np.sum(np.abs(g * x) ** 2))
    return 10 * np.log10(num / np.sum(np.abs(g * x) ** 2))

def evm_pct(y, ref, params):
    R = demod(y, params); g = np.vdot(ref, R) / np.vdot(ref, ref)
    return 100 * np.sqrt(np.sum(np.abs(R - g * ref) ** 2) / np.sum(np.abs(g * ref) ** 2))

def all_metrics(y, wf, mc):
    m = acpr_db(y, wf.params["fs"], mc); e = evm_pct(y, wf.symbols, wf.params); g = ls_gain(y, wf.x)
    m.update(evm_pct=e, evm_db=20 * np.log10(max(e, 1e-12) / 100), nmse_db=nmse_db(y, wf.x), gain_db=20 * np.log10(abs(g)),
             gain_phase_deg=np.degrees(np.angle(g)), out_rms=float(np.sqrt(np.mean(np.abs(y) ** 2))))
    return m
