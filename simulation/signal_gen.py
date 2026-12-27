"""CP-OFDM generator (QPSK/16-QAM/64-QAM). Base rate 30.72 MS/s, 512-FFT (60 kHz), 300 active subcarriers, 4x oversampling
by zero-padded IFFT -> 122.88 MS/s. Raised-cosine symbol-edge windowing (WOLA) limits the input OOB floor. Unit-RMS output."""
from dataclasses import dataclass
import numpy as np
_LEVELS = {"qpsk": 2, "16qam": 4, "64qam": 8}

@dataclass
class Waveform:
    x: np.ndarray; symbols: np.ndarray; params: dict; seed: int

def qam_map(rng, shape, modulation):
    m = _LEVELS[modulation]; lv = np.arange(-(m - 1), m, 2, dtype=float)
    return (lv[rng.integers(0, m, size=shape)] + 1j * lv[rng.integers(0, m, size=shape)]) / np.sqrt(2 * np.mean(lv ** 2))

def active_bins(n_fft, n_active):
    h = n_active // 2
    return np.r_[np.arange(1, h + 1), np.arange(n_fft - h, n_fft)]

def derived(w):
    n_fft = int(w["n_fft_base"] * w["oversampling"]); cp = int(w["cp_base"] * w["oversampling"]); na = int(w["n_active_subcarriers"])
    return dict(n_fft=n_fft, cp=cp, sym_len=n_fft + cp, n_active=na, bins=active_bins(n_fft, na))

def generate(w, seed):
    d = derived(w); n_sym = int(w["n_symbols"])
    if n_sym * d["sym_len"] > int(w.get("max_samples", 16384)): raise ValueError("exceeds max_samples")
    rng = np.random.default_rng(seed)
    syms = qam_map(rng, (n_sym, d["n_active"]), w["modulation"])
    X = np.zeros((n_sym, d["n_fft"]), complex); X[:, d["bins"]] = syms
    t = np.fft.ifft(X, axis=1); W = int(w.get("window_len", 0)); S = d["sym_len"]
    if W > d["cp"]: raise ValueError("window_len must not exceed CP")
    x = np.zeros(n_sym * S + W, complex); k = np.arange(W)
    ramp = 0.5 * (1 - np.cos(np.pi * (k + 0.5) / W)) if W else k
    for i in range(n_sym):
        n = np.arange(S + W); e = t[i, (n - d["cp"]) % d["n_fft"]].copy()
        if W: e[:W] *= ramp; e[S:] *= 1 - ramp
        x[i * S: i * S + S + W] += e
    x = x[: n_sym * S]
    clip = w.get("papr_clip_db")
    if clip is not None:
        x = x / np.sqrt(np.mean(np.abs(x) ** 2)); a = 10 ** (clip / 20); r = np.abs(x)
        x = np.where(r > a, x * a / np.maximum(r, 1e-30), x)
    x = x / np.sqrt(np.mean(np.abs(x) ** 2))
    return Waveform(x, syms, dict(d, modulation=w["modulation"], fs=w["sample_rate_hz"]), seed)

def demod(y, p):
    n = len(y) // p["sym_len"]
    s = np.asarray(y[: n * p["sym_len"]]).reshape(n, p["sym_len"])[:, p["cp"]:]
    return np.fft.fft(s, axis=1)[:, p["bins"]]

def papr_db(x, pct=100.0):
    p = np.abs(x) ** 2
    return 10 * np.log10(np.percentile(p, pct) / np.mean(p))
