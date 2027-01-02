"""Obre l'app publicada, tal com la baixa un mòbil, i mira si el que surt és cert: ho compara amb qui ho publica o amb el que s'ha mesurat.
salut.py mira si cada font respon; això, si el que es veu és d'avui i és bo. L'app ho ensenya a Ajustos › Fonts de dades, i avisa de seguida si falla.
   python control.py [carpeta]      prova des de l'ordinador (APP: una altra adreça o una carpeta amb l'app)"""
import datetime as D, io, json, math, mimetypes, os, re, subprocess, sys, time, urllib.error, urllib.parse, urllib.request
from zoneinfo import ZoneInfo
ARA = D.datetime.now(ZoneInfo('Europe/Madrid')); AVUI = ARA.date(); dia = lambda k=0: f'{AVUI + D.timedelta(days=k):%Y-%m-%d}'
APP = os.environ.get('APP', 'https://daniroes.github.io/rutes-i-cims/'); SAT = 'https://daniroes.github.io/rutes-i-cims-satellit/'; UA = {'User-Agent': 'fita-superior (github.com/daniroes)'}
HIVERN = ARA.month in (12, 1, 2, 3, 4)
GRUP = 'El que es veu a l’app'
class Ocupat(Exception): pass   # el servei diu que avui ja li n'hem demanat massa: no vol dir que res falli
def g(u, t=30):
    for k in range(3):
        try: return urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=t).read()
        except urllib.error.HTTPError as e:
            if e.code == 429: raise Ocupat(u)
            if e.code in (403, 404) or k == 2: raise
        except Exception:
            if k == 2: raise
        time.sleep(3 + 5 * k)
J = lambda u: json.loads(g(u))
NIV = {'low': 1, 'moderate': 2, 'considerable': 3, 'high': 4, 'very_high': 5}
ICZ = {1: 'ES-CT-L-04', 2: 'ES-CT-RF', 3: 'ES-CT-PA', 4: 'ES-CT-PP', 5: 'ES-CT-VN', 6: 'ES-CT-PR', 7: 'ES-CT-TF'}
def icgc(k):
    """el que diu l'ICGC per al dia k. El que es publica un dia val des de l'endemà"""
    d = dia(k); return {ICZ[int(z['id_zona'])]: max(int(z['grau_perill_primari']), int(z['grau_perill_secundari'] or 0)) for z in J(f'https://bpa.icgc.cat/api/apiext/butlletiglobal?values={dia(k - 1)};1') if int(z['id_zona']) in ICZ and str(z['databutlleti'])[:10] < d <= str(z['datavalidesabutlleti'])[:10]}
def caaml(u, ara=None):
    R = {}
    for b in J(u)['bulletins']:
        if ara and not D.datetime.fromisoformat(b['validTime']['startTime'].replace('Z', '+00:00')) <= ara <= D.datetime.fromisoformat(b['validTime']['endTime'].replace('Z', '+00:00')): continue
        for r in b['regions']: R[r['regionID']] = max([NIV.get(x['mainValue'], 0) for x in b.get('dangerRatings', [])] or [0])
    return R
def slf():
    try: return caaml('https://aws.slf.ch/api/bulletin/caaml/en/json', ARA)
    except urllib.error.HTTPError: return {}
def servidor(C):
    """els fitxers de l'app es demanen a la web publicada i es donen com si l'app fos a localhost:8766, que és on deixa fer proves"""
    def f(route):
        p = urllib.parse.urlsplit(route.request.url).path.lstrip('/') or 'index.html'
        try: b = open(os.path.join(APP, p), 'rb').read() if os.path.isdir(APP) else g(APP + p)
        except Exception: return route.fulfill(status=404, body='')
        C.append(len(b)); t = mimetypes.guess_type(p)[0] or 'application/octet-stream'; q = route.request.headers.get('range'); m = q and re.match(r'bytes=(\d+)-(\d*)', q)
        if m: a, z = int(m[1]), int(m[2] or len(b) - 1); return route.fulfill(status=206, body=b[a:z + 1], headers={'content-type': t, 'content-range': f'bytes {a}-{min(z, len(b) - 1)}/{len(b)}'})
        route.fulfill(status=200, body=b, headers={'content-type': t})
    return f
# el text per a les versions de l'app que encara no en saben fer un de propi
TXT = {'v_cat': lambda a, b: f'{a} de {b} zones quadren amb l’ICGC' if b else 'L’ICGC no en té cap de vigent', 'v_ara': lambda a, b, c: f'{a} de {b} zones' + (', de l’ICGC' if c else ''), 'v_pir': lambda a, b: f'{a} de {b} zones amb butlletí d’avui', 'v_alp': lambda a, b, c: f'{a} de {b} serveis amb butlletí d’avui' + ('. A Suïssa, com l’SLF' if c else ''),
 'v_neu': lambda e, n: f'S’equivoca de {e} cm de mitjana a {n} estacions amagades', 'v_tem': lambda e, n: f'S’equivoca de {e}° de mitjana a {n} estacions'.replace('.', ','), 'v_sat': lambda d: f'Foto del {d[8:]}/{d[5:7]} al Pirineu', 'v_vol': lambda a, b: f'Trobades a {a} de {b} llocs', 'v_app': lambda v: f'Versió {v}'}
def mira(diu=print):
    from playwright.sync_api import sync_playwright
    R = []; E = []
    def posa(k, n, mal, *v, imp=1, hivern=False): R.append({'k': k, 'g': GRUP, 'n': n, 'p': TXT[k](*v) if v else 'No s’ha pogut comprovar', 'i': imp, 'v': list(v), **({'e': mal} if mal else {}), **({'o': 1} if hivern and not HIVERN else {})}); diu('control:', n, *v, '· MAL: ' + mal if mal else '· bé')
    def prova(k, n, f, imp=1, hivern=False):
        t = time.time()
        try: x = f(); mal, v = x[0], x[1:]
        except Ocupat as e: diu('control:', n, 'no s\'ha pogut mirar, ocupat:', e); return
        except Exception as e: mal, v = f'{type(e).__name__}: {e}'[:140], ()
        posa(k, n, mal, *v, imp=imp, hivern=hivern)
    with sync_playwright() as pw:
        args = ['--enable-unsafe-swiftshader', '--disable-web-security']; px = os.environ.get('HTTPS_PROXY'); op = dict(args=args, **({'proxy': {'server': px, 'bypass': 'localhost'}} if px else {}))
        try: b = pw.chromium.launch(channel='chrome', **op)
        except Exception: b = pw.chromium.launch(**op)
        c = b.new_context(viewport={'width': 412, 'height': 900}, locale='ca-ES', timezone_id='Europe/Madrid', service_workers='block', ignore_https_errors=bool(px)); C = []
        c.route('http://localhost:8766/**', servidor(C)); c.route('**/*camptocamp.org/**', lambda r: r.abort()); c.route('**/*strava.com/**', lambda r: r.abort())
        # una de cada vuit estacions de neu s'amaga a l'app: després es mira si l'encerta sense saber-la
        EST = J(SAT + 'estacions.json'); h = time.time() / 3600; bones = [i for i, s in enumerate(EST['s']) if s[3] >= 1400 and h - s[7] < 36 and (s[5] is not None or s[6] is not None)]; pir = lambda s: s[2] < 3.5 and s[1] < 43.2; P_ = [i for i in bones if pir(EST['s'][i])]; A_ = [i for i in bones if not pir(EST['s'][i])]; amaga = set(P_[AVUI.toordinal() % 4::4] + A_[AVUI.toordinal() % 8::8]); veu = {**EST, 's': [s for i, s in enumerate(EST['s']) if i not in amaga]}
        c.route(SAT + 'estacions.json**', lambda r: r.fulfill(status=200, body=json.dumps(veu), headers={'content-type': 'application/json', 'access-control-allow-origin': '*'}))
        p = c.new_page(); p.set_default_timeout(150000); p.on('pageerror', lambda e: E.append(str(e)[:160])); p.goto('http://localhost:8766/', wait_until='domcontentloaded'); p.wait_for_function('() => !!self.__mesura', timeout=60000); p.wait_for_timeout(6000)
        M = lambda x: p.evaluate('x => self.__mesura(x)', x); ver = M('VERSIO'); diu(f'control: app v{ver}, {len(C)} fitxers, {sum(C) // 1024} kB')
        def al():
            M('(OV.allaus=true,map.setView([46.4,8.5],8,{animate:false}),loadAllaus(true).then(()=>1))'); p.wait_for_timeout(1500)
            return json.loads(M('''(()=>{const V=d=>{const v=avView(d),o={};for(const r of AV.regions)o[r.id]=v[r.id]?[v[r.id].max,v[r.id].icgc?1:0]:null;return o};return JSON.stringify({a:V(ymd(new Date())),d:V(avDia(1)),s:Object.fromEntries(AV.regions.map(r=>[r.id,r.src]))})})()''')
            )
        X = {}
        def cat():
            X.update(al()); mal = []; n = 0; of = icgc(0)
            for k, d in ((0, 'a'), (1, 'd')):
                o = of if not k else icgc(1)
                for z in ICZ.values():
                    v = X[d].get(z); v = v and v[0]
                    if v != o.get(z): mal.append(f'{dia(k)} {z}: surt {v}, l\'ICGC diu {o.get(z)}')
                    elif not k and v is not None: n += 1
            return ('; '.join(mal[:4]), n, len(of))
        prova('v_cat', 'Allaus a Catalunya', cat, hivern=True)
        val = lambda Z: [z for z in Z if X['a'].get(z)]
        def zona(f, *m):
            def q():
                if not X: X.update(al())
                Z = [z for z in X['a'] if f(z)]; B = val(Z); return ('' if len(B) == len(Z) else 'sense butlletí: ' + ', '.join(z for z in Z if z not in B)[:120], len(B), len(Z), *(m[0](Z) if m else ()))
            return q
        prova('v_ara', 'Allaus a l’Aran', zona(lambda z: re.match(r'ES-CT-L-0[123]', z), lambda Z: [sum(X['a'][z][1] for z in val(Z))]), hivern=True)
        prova('v_pir', 'Allaus a la resta del Pirineu', zona(lambda z: re.match(r'AD-|ES-AR|ES-NA|FR-(6[4-9]|7[0-4])', z)), hivern=True)
        def alps():
            S = {}; 
            for z, s in X['s'].items():
                if re.match(r'AD|ES|FR-(6[4-9]|7[0-4])', z): continue
                S.setdefault(s, []).append(z)
            buits = [s for s, Z in S.items() if not val(Z)]; o = slf(); mal = [f'{z}: surt {(X["a"].get(z) or [None])[0]}, l\'SLF diu {v}' for z, v in o.items() if z in X['a'] and (X['a'][z] or [None])[0] != v]
            if not o and 'CH' in buits: buits.remove('CH'); S.pop('CH')   # fora d'hores, a Suïssa no n'hi ha cap de vigent
            return ('; '.join(([f'sense cap butlletí: {", ".join(buits)}'] if buits else []) + mal[:3]), len(S) - len(buits), len(S), len(o) - len(mal))
        prova('v_alp', 'Allaus als Alps', alps, hivern=True)
        def neu():
            A = sorted(amaga)[:110]; P = [EST['s'][i] for i in A]; D_ = json.loads(M(f'''(async()=>{{const P={json.dumps([[s[1], s[2], s[3]] for s in P])},o=[];for(let i=0;i<P.length;i+=6)o.push(...await Promise.all(P.slice(i,i+6).map(q=>ask2('gruix',{{pts:[q]}}).then(r=>r&&r.g?r.g[0]:-1,()=>-1))));return JSON.stringify(o)}})()'''))
            Q = [(abs(v - s[4]), s) for v, s in zip(D_, P) if v >= 0]
            if len(Q) < 25: return (f'només hi ha gruix a {len(Q)} de {len(P)} llocs', 0, len(Q))
            e = sum(min(q[0], 200) for q in Q) / len(Q); pir = [q[0] for q in Q if q[1][2] < 3.5 and q[1][1] < 43.2]; r = time.time() / 3600 - max(s[7] for s in EST['s']); diu('control: Pirineu', len(pir), round(sum(pir) / max(1, len(pir))), 'cm')
            return ('l\'error és massa gran' if e > 38 else f'les estacions són de fa {r:.0f} hores' if r > 30 else '', round(e), len(Q))
        prova('v_neu', 'Gruix de neu', neu, hivern=True)
        def tem():
            L = {m['codi_estacio']: (float(m['latitud']), float(m['longitud']), int(re.search(r'\((\d)\.(\d{3}) m\)', m['nom_estacio']).expand(r'\1\2'))) for m in J('https://analisi.transparenciacatalunya.cat/resource/yqwd-vj5e.json?$limit=400') if re.search(r'\(\d\.\d{3} m\)', m['nom_estacio']) and m.get('nom_estat_ema') == 'Operativa'}
            des = (D.datetime.now(D.timezone.utc) - D.timedelta(hours=14)).strftime('%Y-%m-%dT%H:00:00'); q = urllib.parse.urlencode({'$where': f"codi_variable='32' AND data_lectura>'{des}' AND codi_estacio in({','.join(repr(k) for k in L)})", '$limit': 900}); T = {}
            for x in J('https://analisi.transparenciacatalunya.cat/resource/nzvn-apee.json?' + q):
                if x['data_lectura'][14:16] == '00': T.setdefault(x['codi_estacio'], {})[x['data_lectura'][:13]] = float(x['valor_lectura'])
            K = sorted((k for k in T if L[k][2] > 1900), key=lambda k: -L[k][2])[:8]; M_ = J('https://api.open-meteo.com/v1/forecast?' + urllib.parse.urlencode({'latitude': ','.join(str(L[k][0]) for k in K), 'longitude': ','.join(str(L[k][1]) for k in K), 'elevation': ','.join(str(L[k][2]) for k in K), 'hourly': 'temperature_2m', 'past_days': 1, 'forecast_days': 1, 'timezone': 'GMT'})); E_ = []
            for k, m in zip(K, M_ if isinstance(M_, list) else [M_]):
                H = dict(zip([t[:13] for t in m['hourly']['time']], m['hourly']['temperature_2m'])); E_ += [abs(H[t] - v) for t, v in T[k].items() if H.get(t) is not None]
            if len(E_) < 20: return (f'només {len(E_)} lectures', 0, len(K))
            e = sum(E_) / len(E_); return ('la previsió s\'aparta massa' if e > 5 else '', round(e, 1), len(K))
        prova('v_tem', 'Temperatura', tem)
        def sat():
            from PIL import Image
            Q = []
            for la, lo in ((42.63, .66), (42.57, .95), (42.67, 1.4), (42.42, 2.12), (42.28, 1.7), (42.68, .03), (42.77, -.3), (42.8, .15)):
                n = 2 ** 11; x = int((lo + 180) / 360 * n); y = int((1 - math.asinh(math.tan(math.radians(la))) / math.pi) / 2 * n)
                try: H = json.loads(Image.open(io.BytesIO(g(f'{SAT}11/{x}/{y}.webp'))).info['xmp'])
                except urllib.error.HTTPError: continue
                Q.append(max(H, key=H.get))
            if len(Q) < 5: return (f'només {len(Q)} de 8 trossos', '')
            d = sorted(Q)[len(Q) // 2]; v = (AVUI - D.date.fromisoformat(d)).days; return (f'la foto és de fa {v} dies' if v > 30 else '', d)
        prova('v_sat', 'Satèl·lit recent', sat, imp=0)
        def voltes():
            n = s = 0
            for la, lo in ((42.56, .89), (42.3975, 2.153), (46.48, 13.6)):
                t = time.time(); k = json.loads(M(f"ask2('voltes',{{a:[{la},{lo}],km:12,prof:'peu',n:3}}).then(r=>JSON.stringify((r.V||[]).length))")); n += k > 0; s = max(s, time.time() - t)
            return ('' if n == 3 else 'sense cap volta en algun lloc', n, 3)
        prova('v_vol', 'Voltes i camins', voltes)
        def pag():
            for t in ('reptes', 'perfer', 'rutes', 'ajustos', 'mapa'): M(f"(setTab('{t}'),1)"); p.wait_for_timeout(700)
            return ('; '.join(sorted(set(E))[:3]), ver)
        prova('v_app', 'L’app s’obre sense errors', pag); b.close()
    return R
def desa(diu=print):
    try: import playwright
    except ImportError: subprocess.run([sys.executable, '-m', 'pip', 'install', '-q', 'playwright'], check=True, timeout=300)
    return mira(diu)
if __name__ == '__main__': print(json.dumps(desa(), ensure_ascii=False, indent=0))
