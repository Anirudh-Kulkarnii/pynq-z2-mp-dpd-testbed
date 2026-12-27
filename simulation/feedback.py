"""Feedback path: gain, phase rotation, fractional delay (FFT method), additive noise."""
import numpy as np

def delay_signal(x, d):
    """Delay by d samples (d may be fractional/negative). Integer part: zero-filled shift; fractional part |fr|<=0.5 via FFT phase ramp on a padded block."""
    x = np.asarray(x, complex); n = round(d); fr = d - n
    if abs(fr) > 1e-12:
        N = len(x); P = 1 << int(np.ceil(np.log2(N + 256))); X = np.fft.fft(x, P); f = np.fft.fftfreq(P)
        x = np.fft.ifft(X * np.exp(-2j * np.pi * f * fr))[:N]
    y = np.zeros_like(x)
    if n >= 0: y[n:] = x[:len(x) - n]
    else: y[:n] = x[-n:]
    return y

class FeedbackPath:
    def __init__(self, delay=0.0, phase_deg=0.0, gain=1.0, snr_db=None, seed=3003):
        self.delay, self.phase_deg, self.gain, self.snr_db = delay, phase_deg, gain, snr_db; self.rng = np.random.default_rng(seed)
    def __call__(self, y):
        z = self.gain * np.exp(1j * np.deg2rad(self.phase_deg)) * delay_signal(y, self.delay)
        if self.snr_db is not None:
            s = np.sqrt(np.mean(np.abs(z) ** 2) / 10 ** (self.snr_db / 10) / 2); z = z + s * (self.rng.standard_normal(len(z)) + 1j * self.rng.standard_normal(len(z)))
        return z
