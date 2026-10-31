"""Slow two-channel log from the AD2 (default 500 S/s, 16 s) with W2 holding CV: catches DC states and drift."""
import ctypes as C, numpy as np, sys, time, argparse
ap = argparse.ArgumentParser(); ap.add_argument('--cv', type=float, default=0); ap.add_argument('--amp', type=float, default=0)
ap.add_argument('--fs', type=float, default=500); ap.add_argument('--n', type=int, default=8192); ap.add_argument('--save', default='dclog.npz')
a = ap.parse_args()
d = C.cdll.LoadLibrary('libdwf.so'); h = C.c_int(); d.FDwfDeviceOpen(-1, C.byref(h))
try:
    d.FDwfAnalogOutNodeEnableSet(h, 0, 0, C.c_int(1 if a.amp else 0)); d.FDwfAnalogOutNodeFunctionSet(h, 0, 0, C.c_ubyte(1))
    d.FDwfAnalogOutNodeFrequencySet(h, 0, 0, C.c_double(1000)); d.FDwfAnalogOutNodeAmplitudeSet(h, 0, 0, C.c_double(a.amp))
    d.FDwfAnalogOutConfigure(h, 0, C.c_int(1))
    d.FDwfAnalogOutNodeEnableSet(h, 1, 0, C.c_int(1)); d.FDwfAnalogOutNodeFunctionSet(h, 1, 0, C.c_ubyte(0))
    d.FDwfAnalogOutNodeOffsetSet(h, 1, 0, C.c_double(a.cv)); d.FDwfAnalogOutConfigure(h, 1, C.c_int(1))
    d.FDwfAnalogInFrequencySet(h, C.c_double(a.fs)); d.FDwfAnalogInBufferSizeSet(h, C.c_int(a.n))
    d.FDwfAnalogInChannelEnableSet(h, C.c_int(-1), C.c_int(1)); d.FDwfAnalogInChannelRangeSet(h, C.c_int(-1), C.c_double(5))
    d.FDwfAnalogInConfigure(h, C.c_int(1), C.c_int(1))
    st = C.c_ubyte()
    while True:
        d.FDwfAnalogInStatus(h, C.c_int(1), C.byref(st))
        if st.value == 2: break
        time.sleep(0.1)
    x = {}
    for ch in (0, 1):
        b = (C.c_double * a.n)(); d.FDwfAnalogInStatusData(h, C.c_int(ch), b, C.c_int(a.n)); x[ch] = np.frombuffer(b, dtype=np.float64).copy()
    np.savez(a.save, c1=x[0], c2=x[1], fs=a.fs)
    t = np.arange(a.n) / a.fs
    for name, v in (('C1', x[0]), ('C2', x[1])):
        seg = v.reshape(64, -1).mean(axis=1)
        print(name, 'min %.3f max %.3f mean %.3f V' % (v.min(), v.max(), v.mean()))
        print('  per %.2fs:' % (t[-1] / 64), ' '.join('%+.2f' % s for s in seg))
    v = x[1] - x[1].mean(); F = np.abs(np.fft.rfft(v * np.hanning(len(v)))); f = np.fft.rfftfreq(len(v), 1 / a.fs)
    k = np.argmax(F[3:]) + 3; print('C2 dominant LF component %.3f Hz' % f[k])
finally:
    d.FDwfAnalogOutConfigure(h, 0, C.c_int(0)); d.FDwfDeviceClose(h)
