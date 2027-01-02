"""Munta l'última foto sense núvols de Sentinel-2 del Pirineu, Catalunya, els Alps i la Selva Negra en trossets de mapa.
Mateix mètode que fa el mòbil: tria, quadre a quadre de 10 km, la imatge clara més nova; el color surt de les bandes originals perquè la neu no es cremi.
Cada dia només es refan els llocs on ha arribat una imatge nova i clara: la resta es queda com estava (carpeta OUT + memo.json).
El gruix de neu es corregeix amb més de 1.000 estacions (estacions.py). Després s'obre l'app i es mira si el que surt és cert (control.py)."""
import json, math, os, sys, tempfile, time, urllib.request, datetime as D, concurrent.futures as cf, io, shutil
import numpy as np, rasterio
from rasterio.windows import Window
from rasterio.warp import transform as wt
from rasterio.transform import from_origin
from scipy.ndimage import uniform_filter, map_coordinates, distance_transform_edt
from PIL import Image
OUT = os.environ.get('OUT', 'site'); MEMO = os.environ.get('MEMO', 'memo.json'); S = 512; DIES = int(os.environ.get('DIES', 40)); FILS = int(os.environ.get('FILS', 4)); VERS = 3; TOPALL = 940e6
# nom: [oest, sud, est, nord], altitud mínima perquè un quadre hi sigui, altitud a partir de la qual hi ha el màxim detall (z13)
ZONES = {'pirineu-catalunya': ([-1.75, 40.5, 3.3, 43.25], 2, -99), 'alps': ([5.2, 43.6, 16.4, 49.0], 700, 1500)}
# muntanyes baixes al nord dels Alps (Selva Negra, Vosges, Alb de Suàbia): [oest, sud, est, nord], altitud mínima i màxim detall. Van dins del paquet dels Alps
BAIX = [6.6, 47.55, 9.8, 49.0], 450, 1000; PLA = 48.2; VZ = 2
NOMES = [float(x) for x in os.environ['NOMES'].split(',')] if os.environ.get('NOMES') else None   # només una part (proves)
STAC = 'https://earth-search.aws.element84.com/v1/search'; C = 10240; NC = 21
ENV = dict(GDAL_DISABLE_READDIR_ON_OPEN='EMPTY_DIR', CPL_VSIL_CURL_ALLOWED_EXTENSIONS='.tif', GDAL_HTTP_MULTIPLEX='YES', GDAL_HTTP_MAX_RETRY=6, GDAL_HTTP_RETRY_DELAY=3, VSI_CACHE=True, GDAL_CACHEMAX=200)
if os.environ.get('CURL_CA_BUNDLE'): ENV['CURL_CA_BUNDLE'] = ENV['GDAL_CURL_CA_BUNDLE'] = os.environ['CURL_CA_BUNDLE']
DM = os.environ.get('TREBALL') or tempfile.mkdtemp(); t0 = time.time(); diu = lambda *a: print(f'{time.time() - t0:6.0f}s', *a, flush=True)
def demana(b):
    for k in range(5):
        try: return json.load(urllib.request.urlopen(urllib.request.Request(STAC, json.dumps(b).encode(), {'content-type': 'application/json'}), timeout=90))
        except Exception as e: err = e; time.sleep(4 * (k + 1))
    raise err
def escenes(BB):
    d0 = (D.datetime.now(D.timezone.utc) - D.timedelta(days=DIES)).strftime('%Y-%m-%dT00:00:00Z'); b = {'collections': ['sentinel-2-l2a'], 'bbox': BB, 'datetime': d0 + '/..', 'limit': 200, 'query': {'eo:cloud_cover': {'lt': 95}}, 'sortby': [{'field': 'properties.datetime', 'direction': 'desc'}]}; L = []
    while True:
        j = demana(b); L += j['features']; n = next((x for x in j.get('links', []) if x['rel'] == 'next'), None)
        if not n or not j['features']: break
        b = {**b, **n.get('body', {})}
    V = {}
    for f in L:
        p, a = f['properties'], f['assets']; ep = p.get('proj:epsg') or int(str(p.get('proj:code', 'EPSG:0')).split(':')[1]); q = f['id'].rsplit('_', 2)[0]
        if q in V or not all(k in a for k in ('red', 'green', 'blue', 'swir16', 'rededge1', 'scl', 'thumbnail')): continue
        t = a['green']['proj:transform']; V[q] = dict(id=f['id'], t=p['datetime'], n=p['eo:cloud_cover'], ep=ep, x=t[2], y=t[5], mg=f['id'].split('_')[1], a={k: a[k]['href'] for k in ('red', 'green', 'blue', 'swir16', 'rededge1', 'scl', 'thumbnail')})
    return V
def baixa(u):
    for k in range(5):
        try: return urllib.request.urlopen(u, timeout=60).read()
        except Exception as e: err = e; time.sleep(3 * (k + 1))
    raise err
def quadres():
    """els quadres (trossos de zoom 10) que es fan i, de cada un, quins dels quatre quarts tenen el màxim detall. Altituds: Terrain Tiles (AWS Open Data)"""
    n = 1024; X = lambda lo: (lo + 180) / 360 * n; Y = lambda la: (1 - math.asinh(math.tan(math.radians(la))) / math.pi) / 2 * n; Q = {}
    def alt(t): m = np.asarray(Image.open(io.BytesIO(baixa(f'https://s3.amazonaws.com/elevation-tiles-prod/terrarium/8/{t[0]}/{t[1]}.png'))).convert('RGB')).astype(np.float32); return m[..., 0] * 256 + m[..., 1] + m[..., 2] / 256 - 32768
    for (w, s, e, nn), mi, fi in ZONES.values():
        K = [(x, y) for x in range(int(X(w)), math.ceil(X(e))) for y in range(int(Y(nn)), math.ceil(Y(s)))]; T = sorted({(x // 4, y // 4) for x, y in K})
        with cf.ThreadPoolExecutor(8) as ex: M = dict(zip(T, ex.map(alt, T)))
        for x, y in K:
            m = M[x // 4, y // 4][y % 4 * 64:y % 4 * 64 + 64, x % 4 * 64:x % 4 * 64 + 64]; h = [float(np.percentile(m[j * 32:j * 32 + 32, i * 32:i * 32 + 32], 97)) for j in (0, 1) for i in (0, 1)]
            if lon(x, 10) > 8.6 and 43.5 < lat(y + .5, 10) < 45.35: continue   # Apenins i Croàcia
            b = BAIX[0][0] < lon(x + .5, 10) < BAIX[0][2] and BAIX[0][1] < lat(y + .5, 10) < BAIX[0][3]; mi_, fi_ = BAIX[1:] if b and mi > 100 else (mi, fi)
            if not b and lat(y + 1, 10) > PLA: continue   # més amunt, la plana
            if max(h) >= mi_: Q[x, y] = [round(v) if v >= fi_ else None for v in h]
    if NOMES: Q = {(x, y): v for (x, y), v in Q.items() if X(NOMES[0]) < x + .5 < X(NOMES[2]) and Y(NOMES[3]) < y + .5 < Y(NOMES[1])}
    return Q
def banda(u, i=None, win=None):
    for k in range(5):
        try:
            with rasterio.Env(**ENV), (rasterio.open(u) if i is None else rasterio.open(u, overview_level=i)) as s: return s.read(1, window=win, boundless=bool(win), fill_value=0) if win else s.read(1)
        except Exception as e: err = e; time.sleep(3 * (k + 1))
    raise err
def nuvols(e):
    """1 clar, 2 núvol, 0 fora, a 40 m per tota la imatge; i, a part, els quadres de 10 km tapats encara que el mapa oficial hi digui neu"""
    if os.path.exists(f"{DM}/{e['id']}.c.npy"): return round(float((np.load(f"{DM}/{e['id']}.b.npy", mmap_mode='r') > 0).mean()), 3)
    with rasterio.Env(**ENV):
        s = banda(e['a']['scl'], 0); m = np.where(s == 0, 0, 1).astype(np.uint8); nu = np.isin(s, (8, 9)); m[(uniform_filter(nu.astype(np.float32), 5) > .25) & (s > 0)] = 2
        if e['n'] >= 3 and (m == 1).mean() > .02:
            # boira i núvols baixos que el mapa oficial dona per terra: clars i sense color, i no pas foscos a l'infraroig com la neu
            bl, ve, a5, a11 = [banda(e['a'][k], i)[:1372, :1372].astype(np.float32) for k, i in (('blue', 2), ('red', 2), ('rededge1', 1), ('swir16', 1))]; y = (uniform_filter(bl, 9) > 2000) & (bl > .82 * ve) & (a11 > .7 * a5); y = uniform_filter(y.astype(np.float32), 5) > .5; y = uniform_filter(y.astype(np.float32), 7) > .12
            y = np.pad(np.repeat(np.repeat(y, 2, 0), 2, 1), ((0, 1), (0, 1)), mode='edge'); m[y & np.isin(s, (4, 5, 6, 7, 10, 2, 3))] = 2
        if e['n'] >= 22 and (m == 1).mean() > .02:
            sw, re, sc = banda(e['a']['swir16'], 2)[:686, :686].astype(float), banda(e['a']['rededge1'], 3)[:343, :343].astype(float), banda(e['a']['scl'], 3)[:343, :343]
            sw = sw.reshape(343, 2, 343, 2).mean((1, 3)); th = Image.open(io.BytesIO(baixa(e['a']['thumbnail']))).convert('RGB').resize((343, 343)); th = np.asarray(th).astype(float); co = np.log((th[..., 2] + 8) / (th[..., 0] + 8)); V = np.full((3, NC, NC), np.nan)
            # finestres de 10 km que avancen de 5 en 5: es comparen amb les del costat i el resultat no té forma de quadrat
            for j in range(NC):
                for i in range(NC):
                    z = (slice(j * 16, min(343, j * 16 + 32)), slice(i * 16, min(343, i * 16 + 32))); k = (re[z] > 0) & (sc[z] > 0) & ~np.isin(sc[z], (8, 9)); w = k & (re[z] > 3500)
                    if w.sum() > 25: V[:, j, i] = np.median(sw[z][w] / re[z][w]), co[z][k].std(), w.sum()
            Z = np.zeros((NC, NC), np.float32); X = np.arange(NC)
            for j in range(NC):
                for i in range(NC):
                    if np.isnan(V[0, j, i]): continue
                    z = np.ix_([q for q in (j - 2, j, j + 2) if 0 <= q < NC], [q for q in (i - 2, i, i + 2) if 0 <= q < NC]); w = np.where(np.isnan(V[2][z]), 0, V[2][z]); q, c = [(np.nan_to_num(V[k][z]) * w).sum() / w.sum() for k in (0, 1)]; Z[j, i] = (V[0, j, i] + q) / 2 > .16 and (V[1, j, i] + c) / 2 < .07
            if Z.any(): g = np.clip((np.arange(2745) / 8 - 16) / 16, 0, NC - 1); gy, gx = np.meshgrid(g, g, indexing='ij', sparse=False); y = map_coordinates(Z, [gy, gx], order=1) > .5; m[y & (m > 0)] = 2
    # pes: 0 a tocar d'un núvol o de la vora i 1 a partir de 280 m, perquè el pas d'un dia a l'altre no faci costura
    # on, en 5 km al voltant, hi ha més de mig tapat, no es fa servir: menys pedaços
    b = m == 1; H = [uniform_filter(q.astype(np.float32), 125) for q in (b, m > 0)]; fr = H[0] / np.maximum(H[1], 1e-3); bo = b & (fr > .55)
    pes = lambda k, a=1.5, d=8: (np.clip((distance_transform_edt(np.pad(k, 1)) [1:-1, 1:-1] - a) / d, 0, 1) * 200).astype(np.uint8)
    p = f"{DM}/{e['id']}"; np.save(p + '.a.npy', pes(bo)[::2, ::2]); np.save(p + '.b.npy', pes(b, .5, 3)); np.save(p + '.f.npy', (fr[::8, ::8] * 200).astype(np.uint8)); np.save(p + '.c.npy', np.packbits(m > 0, axis=1)); return round(float((m == 1).mean()), 3)
f0 = lambda v: np.where(v < .12, v * 3.4, .408 + .592 * (1 - np.exp(-(v - .12) * 2.6)) / (1 - math.exp(-2.55)))
TO = (np.clip(f0(np.arange(65536) / 1e4), 0, 1) ** .78 * 255).astype(np.uint8)
lon = lambda x, z: x / 2 ** z * 360 - 180
lat = lambda y, z: math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * y / 2 ** z))))
def main():
    M = {}
    try: M = json.load(open(MEMO))
    except Exception: pass
    if M.get('vers') != VERS or '--tot' in sys.argv: M = {}; shutil.rmtree(OUT, ignore_errors=True)
    os.makedirs(OUT, exist_ok=True); Q = {tuple(map(int, k.split('/'))): v for k, v in M['q'].items()} if M.get('q') and M.get('vz') == VZ else quadres(); canvi = bool(M) and M.get('vz') != VZ; diu(len(Q), 'quadres')
    # blocs: 4 x 4 trossos de zoom 13 o, si cap quart no vol el màxim detall, de zoom 12
    B = [b for (x, y), h in sorted(Q.items(), key=lambda q: (q[0][1], q[0][0])) for b in ([(13, x * 8 + i * 4, y * 8 + j * 4, h[j * 2 + i] is not None) for j in (0, 1) for i in (0, 1)] if any(v is not None for v in h) else [(12, x * 4, y * 4, False)])]
    V = {}
    for bb, *_ in ZONES.values():
        q = [k for k in Q if bb[0] - .4 < lon(k[0] + .5, 10) < bb[2] + .4 and bb[1] - .4 < lat(k[1] + .5, 10) < bb[3] + .4]
        if q: xs, ys = [k[0] for k in q], [k[1] for k in q]; V.update(escenes([lon(min(xs), 10), lat(max(ys) + 1, 10), lon(max(xs) + 1, 10), lat(min(ys), 10)]))
    E = sorted(V.values(), key=lambda e: e['t'], reverse=True); vist = set(M.get('vistes', [])); nou = [e for e in E if e['id'] not in vist]; diu(len(E), 'imatges,', len(nou), 'de noves;', len(B), 'blocs')
    if not nou and not canvi and 'kv' in M and os.path.isdir(f'{OUT}/9'): diu('no hi ha cap imatge nova'); open(OUT + '.igual', 'w').write('1'); return
    # una graella de punts per saber quines imatges cobreixen què; cada punt sap de quin bloc és
    PX, PY, PB = [], [], []
    for k, (z, bx, by, _) in enumerate(B):
        m = 18 if z == 13 else 36; g = (np.arange(m) + .5) / m * 4; i, j = np.meshgrid(g, g); PX.append(lon(bx + i.ravel(), z)); PY.append(np.degrees(np.arctan(np.sinh(np.pi * (1 - 2 * (by + j.ravel()) / 2 ** z))))); PB.append(np.full(m * m, k))
    PX, PY, PB = map(np.concatenate, (PX, PY, PB)); PO = {ep: [np.asarray(q) for q in wt('EPSG:4326', f'EPSG:{ep}', PX, PY)] for ep in {e['ep'] for e in E}}; TE = np.zeros(len(PX), bool)
    for e in E: a, c = (PO[e['ep']][0] - e['x']) / 80, (e['y'] - PO[e['ep']][1]) / 80; e['k'] = np.flatnonzero((a >= 1) & (c >= 1) & (a < 1371) & (c < 1371)).astype(np.int32); TE[e['k']] = True
    clar = lambda e: np.load(f"{DM}/{e['id']}.a.npy")[((e['y'] - PO[e['ep']][1][e['k']]) / 80).astype(int), ((PO[e['ep']][0][e['k']] - e['x']) / 80).astype(int)] > 190
    global ES; ES = []; PLE = np.zeros(len(PX), bool); mir = 0; ex = cf.ProcessPoolExecutor(FILS); tot = not M; sz = np.bincount(PB, minlength=len(B)); toca = np.ones(len(B), bool)
    if not tot:   # quins blocs s'han de refer: on una imatge nova hi és clara, i els que encara no hi són
        T = np.zeros(len(PX), bool)
        for e, m in zip(nou, ex.map(nuvols, nou)):
            if m > .01: T[e['k'][clar(e)]] = True
        toca = np.bincount(PB[T], minlength=len(B)) > .01 * sz; toca |= np.array([not os.path.exists(f"{OUT}/12/{b[1] // (2 if b[0] == 13 else 1)}/{b[2] // (2 if b[0] == 13 else 1)}.webp") for b in B]); PLE = ~toca[PB]; diu(int(toca.sum()), 'blocs per refer')
    # els núvols, dia a dia de la més nova a la més vella, i només de les imatges que encara poden omplir algun forat
    for d in sorted({e['t'][:10] for e in E}, reverse=True) if toca.any() else []:
        L = [e for e in E if e['t'][:10] == d and len(e['k']) and (~PLE[e['k']]).sum() > (.004 * len(e['k']) if tot else max(3, .01 * toca[PB[e['k']]].sum()))]; mir += len(L)
        for e, m in zip(L, ex.map(nuvols, L)):
            if m > .01: ES.append(e); PLE[e['k'][clar(e)]] = True
        diu(d, len(L), 'imatges, cobert', round(float(PLE[TE].mean()), 4))
        if PLE[TE].mean() > .9985 and (tot or PLE[TE].all()): break
    ex.shutdown(); diu('núvols de', mir, 'imatges;', len(ES), 'serveixen')
    for e in E: e.pop('k', 0)
    F = [b for b, t in zip(B, toca) if t]; DT = {}
    with cf.ProcessPoolExecutor(FILS, mp_context=__import__('multiprocessing').get_context('fork')) as ex:
        for k, d in enumerate(ex.map(bloc, F)):
            DT.update(d)
            if k % 25 == 24: diu(k + 1, 'blocs de', len(F))
    zooms(DT); NP = lots(Q); tria(Q)
    te = lambda z, x, y: os.path.exists(f'{OUT}/{z}/{x}/{y}.webp'); K = {f'{x}/{y}': sum((1 << (j * 2 + i)) * all(te(13, x * 8 + i * 4 + a, y * 8 + j * 4 + b) for a in range(4) for b in range(4)) for j in (0, 1) for i in (0, 1)) for x, y in Q if te(10, x, y)}
    if K: lluny(K)
    if len(K) < .8 * len(Q): raise SystemExit(f'nomes {len(K)} quadres de {len(Q)}: no es publica')
    xs, ys = [k[0] for k in Q], [k[1] for k in Q]; n = sum(len(f) for _, _, f in os.walk(OUT))
    # de quan és cada quadre: l'app només torna a baixar els que han canviat
    ara = int(time.time()); TQ = {f'{b[1] >> b[0] - 10}/{b[2] >> b[0] - 10}' for b in F}; vk = M.get('kv', {}); KV = {k: ara if k in TQ or k not in vk else vk[k] for k in K}; ZB = {}
    for nom, (bb, *_) in ZONES.items():
        L = [f'{OUT}/{z}/{x_}/{y_}.webp' for x, y in Q if f'{x}/{y}' in K and bb[0] - .4 < lon(x + .5, 10) < bb[2] + .4 and bb[1] - .4 < lat(y + .5, 10) < bb[3] + .4 for z in range(10, 14) for x_ in range(x << z - 10, x + 1 << z - 10) for y_ in range(y << z - 10, y + 1 << z - 10)]; L = [os.path.getsize(p) for p in L if os.path.exists(p)]
        if L: ZB[nom] = [sum(L), len(L)]
    json.dump({'v': ara, 'z': [10, 13], 'l': LL, 'bb': [round(v, 4) for v in (lon(min(xs), 10), lat(max(ys) + 1, 10), lon(max(xs) + 1, 10), lat(min(ys), 10))], 't': E[0]['t'][:10], 'n': n, 'neu': 1, 'np': NP, 'zb': ZB, 'k': K, 'kv': KV}, open(f'{OUT}/estat.json', 'w'), separators=(',', ':'))
    json.dump({'vers': VERS, 'vz': VZ, 'kv': KV, 'vistes': [e['id'] for e in E], 'q': {f'{x}/{y}': v for (x, y), v in Q.items()}}, open(MEMO, 'w'), separators=(',', ':')); diu('fet', len(K), 'quadres,', n, 'trossos,', round(pes_() / 1e6), 'MB')
pes_ = lambda: sum(os.path.getsize(os.path.join(r, f)) for r, _, F in os.walk(OUT) for f in F)
def tria(Q):
    """GitHub Pages admet 1 GB: si cal, marxa el màxim detall dels llocs més baixos dels Alps"""
    m = pes_(); bx_ = lambda x, y: BAIX[0][0] < lon(x + .5, 10) < BAIX[0][2] and lat(y + .5, 10) > BAIX[0][1]; L = sorted((v + 900 * bx_(x, y), x * 8 + i % 2 * 4, y * 8 + i // 2 * 4) for (x, y), h in Q.items() if lat(y, 10) > 43.5 for i, v in enumerate(h) if v is not None)
    for _, bx, by in L:
        if m < TOPALL: break
        for f in (f'{OUT}/13/{bx + i}/{by + j}.webp' for i in range(4) for j in range(4)):
            if os.path.exists(f): m -= os.path.getsize(f); os.remove(f)
def lots(Q):
    """la neu de tota una zona en un sol fitxer, per tenir-la sense connexió: llargada de l'índex (4 bytes), índex {"x/y": [inici, llargada]} i els trossos, un darrere l'altre"""
    R = {}
    for nom, (bb, *_) in ZONES.items():
        L = sorted({(x * 2 + i, y * 2 + j) for x, y in Q for i in (0, 1) for j in (0, 1) if bb[0] - .4 < lon(x + .5, 10) < bb[2] + .4 and bb[1] - .4 < lat(y + .5, 10) < bb[3] + .4}); I, D_, o = {}, [], 0
        for x, y in L:
            p = f'{OUT}/n/{x}/{y}.webp'
            if os.path.exists(p): b = open(p, 'rb').read(); I[f'{x}/{y}'] = [o, len(b)]; o += len(b); D_.append(b)
        if not I: continue
        t = json.dumps(I, separators=(',', ':')).encode(); open(f'{OUT}/n/{nom}.bin', 'wb').write(len(t).to_bytes(4, 'little') + t + b''.join(D_)); R[nom] = 4 + len(t) + o
    return R
def desa(z, x, y, im, H, q): os.makedirs(f'{OUT}/{z}/{x}', exist_ok=True); im.save(f'{OUT}/{z}/{x}/{y}.webp', quality=q, method=4, exact=True, xmp=json.dumps(H, separators=(',', ':')).encode())
def bloc(b):
    """un bloc de trossos: per a cada píxel, la imatge clara més nova"""
    G = 4; N = G * S; z0, bx, by, fi = b; n = 2 ** z0; es = 1 if z0 == 13 else 2; D_ = {}; im = np.zeros((N, N, 3), np.float32); A = np.zeros((N, N), np.float32); q = np.arange(0, N + 1, 64); lo = (bx + q / S) / n * 360 - 180; la = np.degrees(np.arctan(np.sinh(np.pi * (1 - 2 * (by + q / S) / n)))); LO, LA = np.meshgrid(lo, la); PO = {}; di = np.zeros((N, N), np.uint8); dies = []; r_ = 4 if z0 == 13 else 2; nv = np.zeros((N // r_, N // r_, 3), np.uint8)   # neu a uns 26 m: classe i dia
    def pos(ep):
        if ep not in PO:
            u, v = wt('EPSG:4326', f'EPSG:{ep}', LO.ravel(), LA.ravel()); g = (np.arange(N) + .5) / 64; gy, gx = np.meshgrid(g, g, indexing='ij'); PO[ep] = [map_coordinates(np.reshape(a, LO.shape), [gy, gx], order=1).astype(np.float64) for a in (u, v)]
        return PO[ep]
    # només les imatges que toquen el bloc
    KN = {ep: [np.asarray(q) for q in wt('EPSG:4326', f'EPSG:{ep}', LO.ravel(), LA.ravel())] for ep in {e['ep'] for e in ES}}; EB = [e for e in ES if KN[e['ep']][0].max() > e['x'] and KN[e['ep']][0].min() < e['x'] + 109800 and KN[e['ep']][1].min() < e['y'] and KN[e['ep']][1].max() > e['y'] - 109800]
    with cf.ThreadPoolExecutor(3) as FI:
        # primer els quadres ben clars, després qualsevol tros clar i, si cap dia no ho ha estat, el que hi hagi
        for pas in 'abc':
            if pas == 'c' and not (A < .985).any(): break
            if pas == 'c':   # cada forat, amb el dia més clar d'allà al voltant (i, si van iguals, el més nou)
                K = np.flatnonzero(A < .985); mi, qui = np.full(len(K), -1e9, np.float32), np.full(len(K), -1)
                for k, e in enumerate(EB):
                    U, V = pos(e['ep']); a, c = (U.ravel()[K] - e['x']) / 320, (e['y'] - V.ravel()[K]) / 320; w = (a >= .1) & (c >= .1) & (a < 343) & (c < 343); w[w] = np.unpackbits(np.load(f"{DM}/{e['id']}.c.npy"), axis=1)[(c[w] * 8).astype(int), (a[w] * 8).astype(int)] > 0; f = np.load(f"{DM}/{e['id']}.f.npy"); v = np.where(w, f[np.clip(c, 0, 342).astype(int), np.clip(a, 0, 342).astype(int)] - k * .15, -1e9); w = v > mi; mi[w] = v[w]; qui[w] = k
                QUI = np.full(N * N, -1); QUI[K] = qui; NET = np.zeros(N * N, bool); NET[K] = mi > 90
            for ke, e in enumerate(EB):
                falta = A < .985
                if pas == 'c': falta &= QUI.reshape(N, N) == ke
                if falta.mean() < (.002 if pas == 'a' else .0002 if pas == 'b' else 0): break
                U, V = pos(e['ep']); a, c = ((U - e['x']) / 10).astype(np.float32), ((e['y'] - V) / 10).astype(np.float32); dins = falta & (a >= 0) & (c >= 0) & (a < 10979) & (c < 10979)
                if dins.sum() < (1 if pas == 'c' else N * N * .0002): continue
                k = np.flatnonzero(dins); wa, wc = a.ravel()[k], c.ravel()[k]; 
                if pas == 'c': pe = np.ones(len(k), np.float32)
                else: P = np.load(f"{DM}/{e['id']}.{pas}.npy", mmap_mode='r'); pp = 8 if pas == 'a' else 4; i4, j4 = np.clip(wa / pp - (.25 if pas == 'a' else .5), 0, P.shape[1] - 1.1), np.clip(wc / pp - (.25 if pas == 'a' else .5), 0, P.shape[0] - 1.1); oi, oj = int(i4.min()), int(j4.min()); pe = map_coordinates(np.asarray(P[oj:int(j4.max()) + 2, oi:int(i4.max()) + 2], np.float32), [j4 - oj, i4 - oi], order=1) / 200
                q = pe > .01
                if q.sum() < (1 if pas == 'c' else N * N * .0002): continue
                k, wa, wc, pe = k[q], wa[q] / es, wc[q] / es, pe[q]; i0, j0 = int(wa.min()) - 2, int(wc.min()) - 2; win = Window(i0, j0, int(wa.max()) + 4 - i0, int(wc.max()) + 4 - j0); B = list(FI.map(lambda q_: banda(e['a'][q_], None if es == 1 else 0, win), ('red', 'green', 'blue'))); xy = [wc - .5 - j0, wa - .5 - i0]
                pe = pe * (map_coordinates((B[1] > 0).astype(np.uint8), xy, order=0) > 0); ab = A.reshape(-1)[k]; g = (1 - ab) * pe
                for h in range(3): im.reshape(-1, 3)[k, h] += g * map_coordinates(TO[B[h]].astype(np.float32), xy, order=1)
                A.reshape(-1)[k] = ab + g; kk = k[g > .5]; tap = ~NET[kk] if pas == 'c' else np.zeros(len(kk), bool)
                for pre, w in (('', ~tap), ('n', tap)):
                    if not w.any(): continue
                    d = pre + e['t'][:10]
                    if d not in dies: dies.append(d)
                    di.reshape(-1)[kk[w]] = dies.index(d) + 1
                # on hi ha neu: el verd hi rebota i l'infraroig no (NDSI > 0,4). Sota un núvol no se sap
                w = (kk // N % r_ == r_ // 2) & (kk % N % r_ == r_ // 2) & ~tap
                if w.any():
                    kn = kk[w]; ii = np.flatnonzero(g > .5)[w]; ax, ay = wa[ii] * es / 2 / es, wc[ii] * es / 2 / es; i1, j1 = int(ax.min()) - 1, int(ay.min()) - 1; sw = banda(e['a']['swir16'], None if es == 1 else 0, Window(i1, j1, int(ax.max()) + 2 - i1, int(ay.max()) + 2 - j1)).astype(np.int32)
                    v = B[1][np.clip((wc[ii] - j0).astype(int), 0, B[1].shape[0] - 1), np.clip((wa[ii] - i0).astype(int), 0, B[1].shape[1] - 1)].astype(np.int32); q = sw[(ay - j1).astype(int), (ax - i1).astype(int)]; b_ = (v > 0) & (q > 0); y_, x_ = kn // N // r_, kn % N // r_
                    nv[y_[b_], x_[b_], 0] = np.where((v - q > .4 * (v + q)) & (v > 350) & (q < 1600), 2, 1)[b_]; nv[y_[b_], x_[b_], 1] = dies.index(e['t'][:10]) + 1
    fet = A > .3; im = np.clip(im / np.maximum(A, .01)[..., None], 0, 255).astype(np.uint8); hi = lambda q: {dies[k]: round(float(v), 2) for k, v in enumerate(np.bincount(q.ravel(), minlength=len(dies) + 1)[1:] / q.size) if v > .02}; im_ = Image.fromarray(im)
    for j in range(G):
        for i in range(G):
            z = (slice(j * S, j * S + S), slice(i * S, i * S + S)); q = (i * S, j * S, i * S + S, j * S + S)
            if fet[z].mean() < .985: continue
            if fi or z0 == 12: desa(z0, bx + i, by + j, im_.crop(q), hi(di[z]), 74 if z0 == 13 else 78)
            if z0 == 12: D_[f'12/{bx + i}/{by + j}'] = hi(di[z])
    for j in range(len(nv) // S):
        for i in range(len(nv) // S):
            t = nv[j * S:j * S + S, i * S:i * S + S]
            if t[..., 0].any(): x_, y_ = (bx >> z0 - 11) + i, (by >> z0 - 11) + j; os.makedirs(f'{OUT}/n/{x_}', exist_ok=True); Image.fromarray(t).save(f'{OUT}/n/{x_}/{y_}.webp', lossless=True, quality=60, method=4, xmp=json.dumps({'d': dies}, separators=(',', ':')).encode())
    if z0 == 13:   # el zoom 12 surt d'aquí mateix
        for j in (0, 1):
            for i in (0, 1):
                z = (slice(j * 1024, j * 1024 + 1024), slice(i * 1024, i * 1024 + 1024))
                if fet[z].mean() >= .985: H = hi(di[z]); desa(12, bx // 2 + i, by // 2 + j, im_.crop((i * 1024, j * 1024, i * 1024 + 1024, j * 1024 + 1024)).resize((S, S), Image.LANCZOS), H, 78); D_[f'12/{bx // 2 + i}/{by // 2 + j}'] = H
    return D_
LL = 6; FO = 32   # el zoom més allunyat, i la mida d'un quadre a la plantilla de transparència
def lluny(K):
    """la mateixa foto per veure-la de lluny: zooms 9 a 6. Fora dels quadres és transparent i la vora s'esvaeix, perquè no es vegi un tall"""
    Q = {tuple(map(int, k.split('/'))) for k in K}; x0, y0 = min(q[0] for q in Q) - 2, min(q[1] for q in Q) - 2; x1, y1 = max(q[0] for q in Q) + 3, max(q[1] for q in Q) + 3; m = np.zeros(((y1 - y0) * FO, (x1 - x0) * FO), bool)
    for x, y in Q: m[(y - y0) * FO:(y - y0 + 1) * FO, (x - x0) * FO:(x - x0 + 1) * FO] = True
    a = np.clip((distance_transform_edt(m) - .5) / (FO * .4), 0, 1); a = uniform_filter(a * a * (3 - 2 * a), FO // 4) * m   # de 0 a la vora a 1 uns 11 km endins
    for z in range(9, LL - 1, -1):
        shutil.rmtree(f'{OUT}/{z}', ignore_errors=True)
        for x, y in {(q[0] >> 10 - z, q[1] >> 10 - z) for q in Q}:
            im = Image.new('RGB', (S * 2, S * 2)); H = {}; n = 0
            for j in (0, 1):
                for i in (0, 1):
                    f = f'{OUT}/{z + 1}/{x * 2 + i}/{y * 2 + j}.webp'
                    if not os.path.exists(f) or z == 9 and (x * 2 + i, y * 2 + j) not in Q: continue
                    t = Image.open(f); im.paste(t.convert('RGB'), (i * S, j * S)); n += 1
                    for d, v in json.loads(t.info['xmp']).items(): H[d] = H.get(d, 0) + v
            if not n: continue
            # la transparència es retalla de la plantilla, amb la mateixa escala a tots els zooms
            u = 1 << 10 - z; cx = (np.arange(S) + .5) / S * u * FO + (x * u - x0) * FO - .5; cy = (np.arange(S) + .5) / S * u * FO + (y * u - y0) * FO - .5; A = map_coordinates(a, np.meshgrid(cy, cx, indexing='ij'), order=1, mode='constant')
            im = im.resize((S, S), Image.LANCZOS); im.putalpha(Image.fromarray((A * 255).astype(np.uint8))); desa(z, x, y, im, {d: round(v / n, 2) for d, v in H.items() if v / n > .02}, 78)
    diu('de lluny:', sum(len(f) for z in range(LL, 10) for _, _, f in os.walk(f'{OUT}/{z}')), 'trossos')
def zooms(DT):
    for z in (11, 10):
        for x, y in {(int(k.split('/')[1]) // 2, int(k.split('/')[2]) // 2) for k in DT if k.startswith(f'{z + 1}/')}:
            T = [[f'{z + 1}/{x * 2 + i}/{y * 2 + j}' for i in (0, 1)] for j in (0, 1)]
            if not all(os.path.exists(f'{OUT}/{k}.webp') for q in T for k in q): continue
            im = Image.new('RGB', (S * 2, S * 2)); H = {}
            for j in (0, 1):
                for i in (0, 1):
                    t = Image.open(f'{OUT}/{T[j][i]}.webp'); im.paste(t, (i * S, j * S))
                    for d, v in json.loads(t.info['xmp']).items(): H[d] = H.get(d, 0) + v / 4
            DT[f'{z}/{x}/{y}'] = H = {d: round(v, 2) for d, v in H.items() if v > .02}; desa(z, x, y, im.resize((S, S), Image.LANCZOS), H, 78)
def neu():
    """la neu que mesuren les estacions i com responen totes les fonts de l'app: canvia encara que no hi hagi cap foto nova. Si falla, la foto es publica igualment"""
    N = None
    def posa(k, v): E = json.load(open(f'{OUT}/estat.json')); E[k] = v; json.dump(E, open(f'{OUT}/estat.json', 'w'), separators=(',', ':'))
    try: import estacions; t, N = estacions.desa(OUT, diu); posa('est', t)
    except Exception as e: diu('estacions: no s\'han pogut actualitzar', type(e).__name__, str(e)[:120])
    try: import salut; salut.desa(OUT, N, diu); posa('sal', salut.t0)
    except Exception as e: diu('salut: no s\'ha pogut mirar', type(e).__name__, str(e)[:120])
if __name__ == '__main__':
    main(); neu()
    if not os.environ.get('TREBALL'): shutil.rmtree(DM, ignore_errors=True)
