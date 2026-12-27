"""Novelty 2: automatic delay/phase alignment. Estimation: FFT cross-correlation -> integer peak + parabolic interpolation -> refined by
cross-spectrum phase slope. Compensation: windowed-sinc FIR (deliberately a different method from the FFT-based channel model)."""
import numpy as np

def _xcorr(ref, meas):
    N = len(ref); P = 1 << int(np.ceil(np.log2(2 * N))); r = np.fft.ifft(np.fft.fft(meas, P) * np.conj(np.fft.fft(ref, P))); return r, P

def estimate_delay(ref, meas, max_delay=64):
    r, P = _xcorr(ref, meas); lags = np.concatenate([np.arange(0, max_delay + 1), np.arange(P - max_delay, P)]); mag = np.abs(r[lags])
    k = int(np.argmax(mag)); idx = lags[k]; lag = idx if idx <= max_delay else idx - P
    a, b, c = np.abs(r[(idx - 1) % P]), np.abs(r[idx]), np.abs(r[(idx + 1) % P]); den = a - 2 * b + c; frac = 0.5 * (a - c) / den if den != 0 else 0.0
    d0 = lag + frac
    # refine: phase slope of cross-spectrum after removing integer lag, weighted by reference spectrum power
    N = len(ref); X = np.fft.fft(ref, P); Y = np.fft.fft(meas, P); f = np.fft.fftfreq(P); S = Y * np.conj(X) * np.exp(2j * np.pi * f * lag)
    w = np.abs(X) ** 2; w = w / w.max(); sel = w > 0.05
    ph = np.unwrap(np.angle(S[sel][np.argsort(f[sel])])); ff = np.sort(f[sel]); W = w[sel][np.argsort(f[sel])]
    fm, pm = np.sum(W * ff) / np.sum(W), np.sum(W * ph) / np.sum(W); slope = np.sum(W * (ff - fm) * (ph - pm)) / np.sum(W * (ff - fm) ** 2); d1 = lag - slope / (2 * np.pi)
    return float(d1), float(d0)

def frac_delay_fir(d_frac, taps=65, beta=8.0):
    n = np.arange(taps) - taps // 2; h = np.sinc(n - d_frac) * np.kaiser(taps, beta); return h / np.sum(h)

def advance(meas, d, taps=65):
    """Remove a delay of d samples from meas (shift by -d) using integer shift + windowed-sinc FIR."""
    n = int(round(d)); fr = d - n; y = np.asarray(meas, complex)
    if abs(fr) > 1e-12: y = np.convolve(y, frac_delay_fir(-fr, taps), mode="full")[taps // 2: taps // 2 + len(y)]
    out = np.zeros_like(y)
    if n >= 0: out[:len(y) - n] = y[n:]
    else: out[-n:] = y[:len(y) + n]
    return out

def align(ref, meas, max_delay=64):
    d, d_coarse = estimate_delay(ref, meas, max_delay); m = advance(meas, d); g = np.vdot(ref, m) / np.vdot(ref, ref)
    return m / g, dict(delay=d, delay_coarse=d_coarse, gain=abs(g), phase_deg=float(np.degrees(np.angle(g))))

def align_phase_only(ref, meas, max_delay=64):
    """Same delay/phase estimate, but the measured amplitude is preserved (gain not normalised) so a fixed target gain stays meaningful."""
    d, _ = estimate_delay(ref, meas, max_delay); m = advance(meas, d); g = np.vdot(ref, m) / np.vdot(ref, ref)
    ph = g / abs(g); return m / ph, dict(delay=d, gain=abs(g), phase_deg=float(np.degrees(np.angle(g))))
