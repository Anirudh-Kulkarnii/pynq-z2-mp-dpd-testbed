import sys, numpy as np; sys.path.insert(0, ".")
from simulation.config_loader import load_system
from simulation import signal_gen as sg
from simulation.feedback import FeedbackPath
from simulation.pa_models import build_pa
from algorithms.alignment import align
cfg = load_system(); wf = sg.generate(cfg["waveform"], cfg["seeds"]["train"]); pa = build_pa("config/pa_saleh.yaml"); y = pa(wf.x)
for d, ph, snr in [(7.3, 37, 60), (-3.8, -120, 60), (12.45, 170, 40), (0.0, 0.0, 60), (20.5, 90, 30)]:
    fb = FeedbackPath(d, ph, 0.8, snr)(y); m, est = align(y, fb)
    print(f"true d={d:7.3f} ph={ph:5.0f} snr={snr} -> d_est={est['delay']:8.4f} (err {est['delay']-d:+.4f}) coarse err {est['delay_coarse']-d:+.4f}  phase_est={est['phase_deg']:8.2f}  gain={est['gain']:.4f}  resid_nmse={10*np.log10(np.sum(np.abs(m[100:-100]-y[100:-100])**2)/np.sum(np.abs(y[100:-100])**2)):.1f} dB")
