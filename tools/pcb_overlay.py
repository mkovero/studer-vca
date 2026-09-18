#!/usr/bin/env python3
"""Register the PCB photo XCFs into one frame and render trace overlays.

Canonical frame: the top-copper photo ('Pasted Layer' in pcb-plain-both.xcf).
  - red strokes on that layer   -> top copper traces
  - blue strokes on 'Pasted Layer #1' (mirrored bottom photo) -> bottom copper traces
  - component photo + refdes label layers from pcb-front-names.xcf are warped in
    via hole-centre ICP.

Needs: numpy pillow opencv-python-headless scipy scikit-image

Outputs (in --out): overlay_top.png, overlay_front.png, holes.csv, and
registration.json (bot_to_top 2x3 affine, front_to_top 3x3 homography).
"""
import argparse, csv, json, os, sys
import numpy as np, cv2
from scipy.spatial import cKDTree

sys.path.insert(0, os.path.dirname(__file__))
from xcf import XCF, composite

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def canvas(x, L):
    return composite(x, [dict(L, opacity=1.0)], bg=(0, 0, 0))


def layer_canvas_rgba(x, L):
    """Layer as full-canvas RGBA (transparent outside the layer)."""
    out = np.zeros((x.height, x.width, 4), np.uint8)
    a = x.rgba(L)
    X, Y = L['x'], L['y']
    sx, sy, dx, dy = max(0, -X), max(0, -Y), max(0, X), max(0, Y)
    w = min(L['w'] - sx, x.width - dx); h = min(L['h'] - sy, x.height - dy)
    out[dy:dy + h, dx:dx + w] = a[sy:sy + h, sx:sx + w]
    return out


def holes(img):
    g = cv2.medianBlur(cv2.cvtColor(img, cv2.COLOR_RGB2GRAY), 5)
    c = cv2.HoughCircles(g, cv2.HOUGH_GRADIENT, dp=1, minDist=16, param1=80,
                         param2=18, minRadius=6, maxRadius=16)
    return c[0] if c is not None else np.zeros((0, 3), np.float32)


def icp(src, dst, init):
    M = np.array(init, float); t = cKDTree(dst)
    for thr in (40, 25, 15, 10, 8, 6, 6, 6):
        for _ in range(8):
            d, i = t.query(src @ M[:, :2].T + M[:, 2])
            k = d < thr
            if k.sum() < 6: break
            M2, _ = cv2.estimateAffine2D(src[k].astype(np.float32),
                                         dst[i[k]].astype(np.float32), method=cv2.LMEDS)
            if M2 is None: break
            M = M2
    d, _ = t.query(src @ M[:, :2].T + M[:, 2])
    return M, int((d < 5).sum())


def register(src, dst):
    best = (None, -1)
    for dx in range(-60, 61, 10):
        for dy in range(-60, 61, 10):
            r = icp(src, dst, [[1, 0, dx], [0, 1, dy]])
            if r[1] > best[1]: best = r
    return best


def refine_homography(src, dst, M):
    """Refine an ICP affine into a homography (handles camera perspective)."""
    H = np.vstack([M, [0, 0, 1]]); t = cKDTree(dst)
    for thr in (15, 10, 6, 5, 4):
        for _ in range(5):
            d, i = t.query(cv2.perspectiveTransform(src[None].astype(np.float32), H)[0])
            k = d < thr
            H, _ = cv2.findHomography(src[k], dst[i[k]], cv2.LMEDS)
    d, _ = t.query(cv2.perspectiveTransform(src[None].astype(np.float32), H)[0])
    return H, int((d < 5).sum())


def stroke_endpoints(mask):
    from skimage.morphology import skeletonize
    m = cv2.morphologyEx((mask > 0).astype(np.uint8), cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    sk = skeletonize(m > 0)
    nb = cv2.filter2D(sk.astype(np.uint8), -1, np.ones((3, 3)), borderType=cv2.BORDER_CONSTANT)
    return np.argwhere(sk & (nb == 2))[:, ::-1].astype(float)


def warp_pts(p, M):
    M = M if M.shape == (3, 3) else np.vstack([M, [0, 0, 1]])
    return cv2.perspectiveTransform(np.asarray(p, np.float32)[None], M)[0]


def fuse_holes(sources, weights, link=14, merge=16):
    """Cluster hole detections from several photos (+ trace endpoints); keep
    clusters seen by at least two sources. Returns (N,2) centres."""
    from scipy.cluster.hierarchy import fcluster, linkage
    pts = np.vstack(list(sources.values()))
    tag = np.concatenate([[k] * len(v) for k, v in sources.items()])
    cl = fcluster(linkage(pts, 'complete'), link, 'distance')
    out = []
    for c in np.unique(cl):
        k = cl == c
        if len(set(tag[k])) < 2: continue
        w = np.array([weights[t] for t in tag[k]], float)
        out.append((pts[k] * w[:, None]).sum(0) / w.sum())
    out = np.array(out)
    # merge near-duplicates
    t = cKDTree(out); used = np.zeros(len(out), bool); res = []
    for i in range(len(out)):
        if used[i]: continue
        grp = [j for j in t.query_ball_point(out[i], merge) if not used[j]]
        used[grp] = True; res.append(out[grp].mean(0))
    res = np.array(res)
    return res[np.lexsort((res[:, 1], np.round(res[:, 0] / 20)))]


def stroke_mask(rgb, color):
    r, g, b = (rgb[..., i].astype(int) for i in range(3))
    if color == 'red':
        m = (r > 190) & (g < 90) & (b < 90) & (r - g > 130)
    else:
        m = (b > 190) & (r < 90) & (g < 110) & (b - r > 130)
    return m.astype(np.uint8) * 255


def build():
    """Load both XCFs and register everything into the top-copper frame."""
    fn = XCF(os.path.join(HERE, 'pcb-front-names.xcf'))
    pb = XCF(os.path.join(HERE, 'pcb-plain-both.xcf'))
    byname = lambda x, n: next(L for L in x.layers if L['name'] == n)
    top_L, bot_L = byname(pb, 'Pasted Layer'), byname(pb, 'Pasted Layer #1')
    front_L = byname(fn, 'Pasted Layer')
    labels = [L for L in fn.layers if not L['name'].startswith('Pasted')]
    notes = [L for L in pb.layers if not L['name'].startswith('Pasted')]

    top = canvas(pb, top_L)
    bot = layer_canvas_rgba(pb, bot_L)[..., :3]
    front = canvas(fn, front_L)
    back2 = canvas(fn, byname(fn, 'Pasted Layer #1'))

    H = {k: holes(v) for k, v in dict(top=top, bot=bot, front=front, back2=back2).items()}
    M_bot, n_bot = register(H['bot'][:, :2], H['top'][:, :2])
    M_front, _ = register(H['front'][:, :2], H['top'][:, :2])
    M_front, n_front = refine_homography(H['front'][:, :2], H['top'][:, :2], M_front)
    print(f'holes top={len(H["top"])} bot={len(H["bot"])} front={len(H["front"])}')
    print(f'bot->top matched {n_bot}, front->top matched {n_front}')
    W, Ht = pb.width, pb.height

    red = stroke_mask(top, 'red')
    blue = cv2.warpAffine(stroke_mask(bot, 'blue'), M_bot, (W, Ht), flags=cv2.INTER_NEAREST)
    front_w = cv2.warpPerspective(front, M_front, (W, Ht))

    M_b2, _ = register(H['back2'][:, :2], H['top'][:, :2])
    M_b2, _ = refine_homography(H['back2'][:, :2], H['top'][:, :2], M_b2)
    hp = fuse_holes(dict(T=H['top'][:, :2], B=warp_pts(H['bot'][:, :2], M_bot),
                         A=warp_pts(H['back2'][:, :2], M_b2),
                         F=warp_pts(H['front'][:, :2], M_front),
                         E=np.vstack([stroke_endpoints(red), stroke_endpoints(blue)])),
                    dict(T=3, B=2, A=1, F=1, E=1))

    # label anchors in canonical frame
    lab = []
    for L in labels:
        p = M_front @ [L['x'] + L['w'] / 2, L['y'] + L['h'] / 2, 1]
        lab.append((L['name'], p[:2] / p[2]))
    note_pts = []
    for L in notes:
        ny, nx = np.nonzero(layer_canvas_rgba(pb, L)[..., 3])
        if len(nx): note_pts.append((L['name'], np.array([nx.mean(), ny.mean()])))
    bot_w = cv2.warpAffine(bot, M_bot, (W, Ht))
    return dict(W=W, H=Ht, top=top, front=front_w, bot=bot_w, red=red, blue=blue, holes=hp,
                labels=lab, notes=note_pts, M_bot=M_bot, M_front=M_front)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default=os.path.join(HERE, 'overlay'))
    ap.add_argument('--scale', type=float, default=2.0)
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    B = build()
    top, red, blue, hp, lab = B['top'], B['red'], B['blue'], B['holes'], B['labels']
    json.dump(dict(frame='pcb-plain-both.xcf:Pasted Layer', size=[B['W'], B['H']],
                   bot_to_top=B['M_bot'].tolist(), front_to_top=B['M_front'].tolist()),
              open(os.path.join(args.out, 'registration.json'), 'w'), indent=1)
    with open(os.path.join(args.out, 'holes.csv'), 'w', newline='') as f:
        w = csv.writer(f); w.writerow(['id', 'x', 'y'])
        for i, (x, y) in enumerate(hp): w.writerow([i, round(x, 1), round(y, 1)])

    s = args.scale
    ys, xs = np.nonzero(red | blue)
    x0, x1 = int(xs.min()) - 40, int(xs.max()) + 40
    y0, y1 = int(ys.min()) - 40, int(ys.max()) + 90

    def render(bg, name, dim=0.55):
        g = (bg.astype(np.float32) * dim + 255 * (1 - dim) * 0.25).astype(np.uint8)
        v = g.copy()
        v[red > 0] = (230, 20, 20)
        bm = blue > 0
        v[bm] = (0.35 * v[bm] + 0.65 * np.array([30, 80, 255])).astype(np.uint8)
        v = v[y0:y1, x0:x1]
        v = cv2.resize(v, None, fx=s, fy=s, interpolation=cv2.INTER_CUBIC)
        for i, (x, y) in enumerate(hp):
            p = (int((x - x0) * s), int((y - y0) * s))
            cv2.circle(v, p, int(4 * s), (255, 0, 255), 1, cv2.LINE_AA)
            cv2.putText(v, str(i), (p[0] + 5, p[1] - 5), cv2.FONT_HERSHEY_PLAIN,
                        0.45 * s, (255, 255, 255), 1, cv2.LINE_AA)
        for nm, (x, y) in lab:
            p = (int((x - x0) * s) - 12, int((y - y0) * s) + 6)
            cv2.putText(v, nm, p, cv2.FONT_HERSHEY_SIMPLEX, 0.35 * s, (0, 0, 0), 4, cv2.LINE_AA)
            cv2.putText(v, nm, p, cv2.FONT_HERSHEY_SIMPLEX, 0.35 * s, (255, 230, 0), 1, cv2.LINE_AA)
        for _, (nx, ny) in B['notes']:
            p = (int((nx - x0) * s), int((ny - y0) * s))
            cv2.putText(v, '?', p, cv2.FONT_HERSHEY_SIMPLEX, 0.8 * s, (0, 255, 0), 2, cv2.LINE_AA)
        cv2.imwrite(os.path.join(args.out, name), cv2.cvtColor(v, cv2.COLOR_RGB2BGR))
        print('wrote', name, v.shape[1], 'x', v.shape[0])

    render(top, 'overlay_top.png')
    render(B['front'], 'overlay_front.png')
    render(np.zeros_like(top), 'overlay_traces.png', dim=0.0)


if __name__ == '__main__':
    main()
