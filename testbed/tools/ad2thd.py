"""Analog Discovery 2 on the testbed: level, gain, H2-H6, THD and THD+N in one shot.

W1 drives the IN terminal with a sine, W2 (optional, --cv) drives CV EXT with DC (JP_CV on EXT,
pin 1 = about W2/2 through JP_CVR's 10 k and the 10 k pulldown). Scope 1+ on the IN terminal,
2+ on AUDIO_OUT, both minus inputs on GND. The frequency is pulled to a bin centre so the FFT is
coherent; 4-term Blackman-Harris, power-averaged over --avg captures. Prints JSON.

Needs the WaveForms runtime (libdwf). Bench session 8 ran it on the PC the AD2 hangs off.
The AD2's own floor is about 0.03-0.07 % THD (H3-dominated) below 0.3 Vrms and its inputs clip
above about 1.8 Vrms on the 5 V range.
"""
import ctypes as C, numpy as np, sys, time, json, argparse
ap = argparse.ArgumentParser()
ap.add_argument('--amp', type=float, default=1.096, help='W1 peak volts')
ap.add_argument('--f', type=float, default=1000.0)
ap.add_argument('--avg', type=int, default=8)
ap.add_argument('--range', type=float, default=5.0, help='scope range, V pk-pk span')
ap.add_argument('--settle', type=float, default=0.5)
ap.add_argument('--save', default='')
ap.add_argument('--cv', type=float, default=None, help='W2 DC volts into CV EXT')
ap.add_argument('--off', action='store_true', help='W1 off (noise floor)')
a = ap.parse_args()
d = C.cdll.LoadLibrary('libdwf.so')
h = C.c_int()
d.FDwfDeviceOpen(-1, C.byref(h))
if not h.value:
    e = C.create_string_buffer(512); d.FDwfGetLastErrorMsg(e); sys.exit(e.value.decode())
try:
    FS, N = 100e6 / 500, 8192            # 200 kS/s, 40.96 ms
    k = round(a.f * N / FS); f = k * FS / N  # coherent frequency
    d.FDwfAnalogOutNodeEnableSet(h, 0, 0, C.c_int(0 if a.off else 1))
    d.FDwfAnalogOutNodeFunctionSet(h, 0, 0, C.c_ubyte(1))
    d.FDwfAnalogOutNodeFrequencySet(h, 0, 0, C.c_double(f))
    d.FDwfAnalogOutNodeAmplitudeSet(h, 0, 0, C.c_double(a.amp))
    d.FDwfAnalogOutNodeOffsetSet(h, 0, 0, C.c_double(0))
    d.FDwfAnalogOutConfigure(h, 0, C.c_int(1))
    if a.cv is not None:
        d.FDwfAnalogOutNodeEnableSet(h, 1, 0, C.c_int(1))
        d.FDwfAnalogOutNodeFunctionSet(h, 1, 0, C.c_ubyte(0))
        d.FDwfAnalogOutNodeOffsetSet(h, 1, 0, C.c_double(a.cv))
        d.FDwfAnalogOutNodeAmplitudeSet(h, 1, 0, C.c_double(0))
        d.FDwfAnalogOutConfigure(h, 1, C.c_int(1))
    d.FDwfAnalogInFrequencySet(h, C.c_double(FS))
    d.FDwfAnalogInBufferSizeSet(h, C.c_int(N))
    d.FDwfAnalogInChannelEnableSet(h, C.c_int(-1), C.c_int(1))
    d.FDwfAnalogInChannelRangeSet(h, C.c_int(-1), C.c_double(a.range))
    d.FDwfAnalogInChannelOffsetSet(h, C.c_int(-1), C.c_double(0))
    d.FDwfAnalogInConfigure(h, C.c_int(1), C.c_int(0))
    time.sleep(a.settle)
    # 4-term Blackman-Harris
    n = np.arange(N); w = 0.35875 - 0.48829*np.cos(2*np.pi*n/N) + 0.14128*np.cos(4*np.pi*n/N) - 0.01168*np.cos(6*np.pi*n/N)
    P = {0: np.zeros(N//2+1), 1: np.zeros(N//2+1)}; raw = {}
    for _ in range(a.avg):
        d.FDwfAnalogInConfigure(h, C.c_int(0), C.c_int(1))
        st = C.c_ubyte()
        while True:
            d.FDwfAnalogInStatus(h, C.c_int(1), C.byref(st))
            if st.value == 2: break
        for ch in (0, 1):
            buf = (C.c_double * N)(); d.FDwfAnalogInStatusData(h, C.c_int(ch), buf, C.c_int(N))
            x = np.frombuffer(buf, dtype=np.float64).copy(); raw[ch] = x
            X = np.fft.rfft((x - x.mean()) * w) * 2 / w.sum()
            P[ch] += np.abs(X)**2 / 2 / a.avg      # Vrms^2 per bin
    enbw = N * np.sum(w**2) / w.sum()**2
    res = dict(cv=a.cv, f=f, amp=a.amp, fs=FS, n=N, avg=a.avg)
    for ch, name in ((0, 'C1'), (1, 'C2')):
        p = P[ch]
        def band(kk, sp=4): return p[max(kk-sp, 1):kk+sp+1].sum()
        fund = band(k)
        harm = [band(k*m) for m in range(2, 7) if k*m + 4 < len(p)]
        fb = np.arange(len(p)) * FS / N
        inb = (fb > 20) & (fb < 20000)
        tot = p[inb].sum()
        res[name] = dict(vrms=float(np.sqrt(fund/enbw)), dc=float(raw[ch].mean()),
                         h_dbc=[round(10*np.log10(x/fund), 1) if x > 0 else None for x in harm],
                         thd_pct=float(100*np.sqrt(sum(harm)/fund)),
                         thdn_pct=float(100*np.sqrt(max(tot-fund, 0)/fund)),
                         noise_uv=float(1e6*np.sqrt(max(tot - fund - sum(harm), 0)/enbw*1.0)))
    res['gain_db'] = float(20*np.log10(res['C2']['vrms']/res['C1']['vrms'])) if res['C1']['vrms'] > 0 else None
    print(json.dumps(res, indent=1))
    if a.save: np.savez(a.save, c1=raw[0], c2=raw[1], P1=P[0], P2=P[1], fs=FS)
finally:
    d.FDwfAnalogOutConfigure(h, 0, C.c_int(0))
    d.FDwfDeviceClose(h)
