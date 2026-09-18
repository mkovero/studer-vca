"""Minimal GIMP XCF reader (v0..v019, 8-bit, none/RLE/zlib) -> per-layer RGBA numpy arrays."""
import struct, sys, zlib
import numpy as np

PROP_END, PROP_OPACITY, PROP_MODE, PROP_VISIBLE, PROP_OFFSETS = 0, 6, 7, 8, 15
PROP_COMPRESSION, PROP_GROUP_ITEM, PROP_ITEM_PATH, PROP_FLOAT_OPACITY = 17, 29, 30, 33


class XCF:
    def __init__(self, path):
        self.d = open(path, 'rb').read()
        d = self.d
        assert d[:9] == b'gimp xcf '
        v = d[9:13]
        self.version = 0 if v[:4] == b'file' else int(v[1:4])
        self.p = 14
        self.width, self.height, self.base_type = self.u32(), self.u32(), self.u32()
        self.precision = self.u32() if self.version >= 4 else 150
        if self.precision not in (100, 150, 0, 1):
            raise NotImplementedError(f'precision {self.precision}')
        self.compression = 0
        for t, payload in self.props():
            if t == PROP_COMPRESSION:
                self.compression = payload[0]
        ptrs = []
        while (q := self.ptr()):
            ptrs.append(q)
        self.layers = [self.read_layer(q) for q in ptrs]

    def u32(self):
        v = struct.unpack_from('>I', self.d, self.p)[0]; self.p += 4; return v

    def ptr(self):
        if self.version >= 11:
            v = struct.unpack_from('>Q', self.d, self.p)[0]; self.p += 8; return v
        return self.u32()

    def string(self):
        n = self.u32(); s = self.d[self.p:self.p + n]; self.p += n
        return s.rstrip(b'\0').decode('utf-8', 'replace')

    def props(self):
        out = []
        while True:
            t, n = self.u32(), self.u32()
            out.append((t, self.d[self.p:self.p + n])); self.p += n
            if t == PROP_END:
                return out

    def read_layer(self, q):
        self.p = q
        w, h, typ = self.u32(), self.u32(), self.u32()
        name = self.string()
        L = dict(name=name, w=w, h=h, type=typ, x=0, y=0, opacity=1.0,
                 visible=True, group=False, mode=None, path=None)
        for t, pl in self.props():
            if t == PROP_OFFSETS: L['x'], L['y'] = struct.unpack('>ii', pl)
            elif t == PROP_OPACITY: L['opacity'] = struct.unpack('>I', pl)[0] / 255
            elif t == PROP_FLOAT_OPACITY: L['opacity'] = struct.unpack('>f', pl)[0]
            elif t == PROP_VISIBLE: L['visible'] = bool(struct.unpack('>I', pl)[0])
            elif t == PROP_GROUP_ITEM: L['group'] = True
            elif t == PROP_MODE: L['mode'] = struct.unpack('>I', pl)[0]
            elif t == PROP_ITEM_PATH: L['path'] = struct.unpack(f'>{len(pl)//4}I', pl)
        L['hptr'], L['mptr'] = self.ptr(), self.ptr()
        return L

    def _level(self, hptr):
        self.p = hptr
        w, h, bpp = self.u32(), self.u32(), self.u32()
        lvl = self.ptr()
        self.p = lvl
        lw, lh = self.u32(), self.u32()
        tiles = []
        while (t := self.ptr()):
            tiles.append(t)
        out = np.zeros((lh, lw, bpp), np.uint8)
        ntx = (lw + 63) // 64
        for i, t in enumerate(tiles):
            ty, tx = divmod(i, ntx)
            x0, y0 = tx * 64, ty * 64
            tw, th = min(64, lw - x0), min(64, lh - y0)
            n = tw * th
            if self.compression == 0:
                arr = np.frombuffer(self.d, np.uint8, n * bpp, t).reshape(th, tw, bpp)
            elif self.compression == 2:
                raw = zlib.decompressobj().decompress(self.d[t:t + n * bpp * 2 + 1024])
                arr = np.frombuffer(raw[:n * bpp], np.uint8).reshape(th, tw, bpp)
            else:
                arr = np.stack([c.reshape(th, tw) for c in self._rle(t, n, bpp)], -1)
            out[y0:y0 + th, x0:x0 + tw] = arr
        return out

    def _rle(self, p, n, bpp):
        d = self.d; chans = []
        for _ in range(bpp):
            buf = bytearray(); 
            while len(buf) < n:
                op = d[p]; p += 1
                if op <= 126:
                    buf += bytes([d[p]]) * (op + 1); p += 1
                elif op == 127:
                    k = d[p] << 8 | d[p + 1]; buf += bytes([d[p + 2]]) * k; p += 3
                elif op == 128:
                    k = d[p] << 8 | d[p + 1]; buf += d[p + 2:p + 2 + k]; p += 2 + k
                else:
                    k = 256 - op; buf += d[p:p + k]; p += k
            chans.append(np.frombuffer(bytes(buf[:n]), np.uint8))
        return chans

    def rgba(self, L):
        """Layer pixels as RGBA uint8 (h, w, 4), layer opacity applied to alpha. Mask applied if present."""
        a = self._level(L['hptr'])
        bpp = a.shape[2]
        if bpp == 1: a = np.concatenate([a] * 3 + [np.full_like(a, 255)], -1)
        elif bpp == 2: a = np.concatenate([a[..., :1]] * 3 + [a[..., 1:]], -1)
        elif bpp == 3: a = np.concatenate([a, np.full_like(a[..., :1], 255)], -1)
        a = a.copy()
        if L['mptr']:
            self.p = L['mptr']
            self.u32(); self.u32(); self.string(); self.props()
            m = self._level(self.ptr())[..., 0]
            a[..., 3] = (a[..., 3].astype(np.uint16) * m // 255).astype(np.uint8)
        a[..., 3] = (a[..., 3] * L['opacity']).astype(np.uint8)
        return a


def composite(x, layers, bg=(255, 255, 255)):
    """Normal-mode alpha-over of given layers (bottom first) onto canvas."""
    c = np.empty((x.height, x.width, 3), np.float32); c[:] = bg
    for L in layers:
        if L['group']: continue
        a = x.rgba(L).astype(np.float32)
        X, Y = L['x'], L['y']
        sx0, sy0 = max(0, -X), max(0, -Y)
        dx0, dy0 = max(0, X), max(0, Y)
        w = min(L['w'] - sx0, x.width - dx0); h = min(L['h'] - sy0, x.height - dy0)
        if w <= 0 or h <= 0: continue
        s = a[sy0:sy0 + h, sx0:sx0 + w]
        al = s[..., 3:] / 255
        c[dy0:dy0 + h, dx0:dx0 + w] = s[..., :3] * al + c[dy0:dy0 + h, dx0:dx0 + w] * (1 - al)
    return c.clip(0, 255).astype(np.uint8)


if __name__ == '__main__':
    x = XCF(sys.argv[1])
    print(f'{sys.argv[1]}: {x.width}x{x.height} v{x.version} prec={x.precision} comp={x.compression}')
    for i, L in enumerate(x.layers):
        print(f"  [{i}] {L['name']!r} {L['w']}x{L['h']}+{L['x']}+{L['y']} type={L['type']} "
              f"op={L['opacity']:.2f} vis={L['visible']} group={L['group']} mode={L['mode']} "
              f"path={L['path']} mask={bool(L['mptr'])}")
