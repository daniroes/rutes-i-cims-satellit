"""Mira cada dia si els serveis d'on l'app treu les dades encara responen i donen el que han de donar, i des de quan no.
Ho desa a salut.json. L'app ho llegeix i avisa si una font important fa tres dies que falla. Una petició petita a cadascun."""
import concurrent.futures as cf, datetime as D, json, os, re, sys, time, urllib.error, urllib.parse, urllib.request
UTC = D.timezone.utc; ARA = D.datetime.now(UTC); t0 = int(ARA.timestamp()); PUB = 'https://daniroes.github.io/rutes-i-cims-satellit/'
HIVERN = ARA.month in (12, 1, 2, 3, 4)
def g(u, t=25, dades=None):
    r = urllib.request.urlopen(urllib.request.Request(u, data=dades, headers={'User-Agent': 'rutes-i-cims (github.com/daniroes)'}), timeout=t); return r.read(), r.headers.get('content-type', '')
J = lambda u, **k: json.loads(g(u, **k)[0])
def img(u, n=300):
    b, c = g(u)
    if 'image' not in c and b[:4] not in (b'\x89PNG', b'RIFF') and b[:2] != b'\xff\xd8' or len(b) < n: raise ValueError(f'no es una imatge: {c} {len(b)} B')
def img1(u): img(u, 60)   # una capa a sobre del mapa pot venir buida
def dades(u):
    if len(g(u)[0]) < 20: raise ValueError('buit')
def over(u):
    err = None; q = urllib.parse.urlencode({'data': '[out:json][timeout:10];node(42.63,0.64,42.64,0.66)[natural=peak];out 1;'}).encode()
    for v in (u, 'https://overpass.private.coffee/api/interpreter', 'https://overpass.kumi.systems/api/interpreter'):   # l'app també els prova per ordre
        try: json.loads(g(v, dades=q)[0])['elements']; return
        except Exception as e: err = e
    raise err
def te(*k):
    def f(u):
        j = J(u)
        for x in k: j = j[x]
        if not j and j != 0: raise ValueError('buit')
    return f
def bpa(r):
    def f(u):
        d = ARA.date(); err = None
        for k in (1, 0, -1, -2):   # el de demà, el d'avui o, si valen per més d'un dia, els d'abans
            q = f'{d + D.timedelta(days=k):%Y-%m-%d}'
            try:
                if J(f'https://static.avalanche.report/eaws_bulletins/{q}/{q}-{r}.json')['bulletins']: return
            except Exception as e: err = e
        raise err or ValueError('sense butlletins')
    return f
def model(u):
    j = J(u); h = (ARA - D.datetime.fromisoformat(j['reference_time'].replace('Z', '+00:00'))).total_seconds() / 3600
    if h > 30: raise ValueError(f'passada de fa {h:.0f} h')
def stac(u):
    a = (ARA - D.timedelta(days=12)).strftime('%Y-%m-%dT00:00:00Z'); q = json.dumps({'collections': ['sentinel-2-l2a'], 'bbox': [.5, 42.5, 1, 42.8], 'datetime': f'{a}/{ARA:%Y-%m-%dT%H:%M:%SZ}', 'limit': 1}).encode()
    r = urllib.request.Request(u, data=q, headers={'Content-Type': 'application/json', 'User-Agent': 'rutes-i-cims'}); 
    if not json.loads(urllib.request.urlopen(r, timeout=30).read())['features']: raise ValueError('cap imatge en 12 dies')
def text(rx):
    def f(u):
        if not re.search(rx, g(u)[0].decode('utf8', 'replace')): raise ValueError('no hi ha el que ha de ser')
    return f
Z = (13, 4132, 3023)   # un tros del Pirineu
def t(u, z=Z): return u.replace('{z}', str(z[0])).replace('{x}', str(z[1])).replace('{y}', str(z[2]))
IGN = 'https://www.ign.es/wmts/mapa-raster?layer=MTN&style=default&tilematrixset=GoogleMapsCompatible&Service=WMTS&Request=GetTile&Version=1.0.0&Format=image/jpeg&TileMatrix={z}&TileCol={x}&TileRow={y}'
GEO = 'https://data.geopf.fr/wmts?SERVICE=WMTS&REQUEST=GetTile&VERSION=1.0.0&LAYER=GEOGRAPHICALGRIDSYSTEMS.PLANIGNV2&STYLE=normal&TILEMATRIXSET=PM&TILEMATRIX={z}&TILECOL={x}&TILEROW={y}&FORMAT=image/png'
HI = 'hivern'
# [clau, grup, nom, per a què, és imprescindible?, temporada, adreça, com es comprova]
S = [
 ['meteo', 'neu', 'Open-Meteo', 'Temps i vent', 1, '', 'https://api.open-meteo.com/v1/forecast?latitude=42.63&longitude=0.66&hourly=temperature_2m&forecast_days=1', te('hourly', 'temperature_2m')],
 ['icon', 'neu', 'MeteoSwiss', 'Gruix de neu als Alps', 1, '', 'https://openmeteo.s3.amazonaws.com/data_spatial/meteoswiss_icon_ch1/latest.json', model],
 ['knmi', 'neu', 'KNMI', 'Gruix de neu al Pirineu', 1, '', 'https://openmeteo.s3.amazonaws.com/data_spatial/knmi_harmonie_arome_europe/latest.json', model],
 ['meteocat', 'neu', 'Meteocat', 'Gel i neu al Pirineu', 1, '', 'https://analisi.transparenciacatalunya.cat/resource/nzvn-apee.json?$limit=1', te(0)],
 ['copernicus', 'neu', 'Copernicus Sentinel-2', 'Satèl·lit recent i neu', 1, '', 'https://earth-search.aws.element84.com/v1/search', stac],
 ['bpa_cat', 'allaus', 'ICGC', 'Butlletí de Catalunya', 1, HI, 'ES-CT', bpa('ES-CT')],
 ['bpa_ara', 'allaus', 'Aludes Aragón', 'Butlletí de l’Aragó', 1, HI, 'ES-AR', bpa('ES-AR')],
 ['bpa_and', 'allaus', 'Meteo.ad', 'Butlletí d’Andorra', 1, HI, 'AD', bpa('AD')],
 ['bpa_fra', 'allaus', 'Météo-France', 'Butlletí de França', 1, HI, 'FR', bpa('FR')],
 ['bpa_sui', 'allaus', 'SLF', 'Butlletí de Suïssa', 1, HI, 'CH', bpa('CH')],
 ['bpa_tir', 'allaus', 'Avalanche.report', 'Butlletí del Tirol', 1, HI, 'AT-07', bpa('AT-07')],
 *[['bpa_' + k, 'allaus', n, 'Butlletí ' + q, i, HI, z, bpa(z)] for k, n, q, i, z in (
  ('aran', 'Lauegi', 'd’Aran', 1, 'ES-CT-L'), ('esp', 'AEMET', 'del Pirineu espanyol', 0, 'ES'), ('str', 'Avalanche.report', 'del Tirol del Sud', 1, 'IT-32-BZ'), ('tre', 'Avalanche.report', 'del Trentino', 0, 'IT-32-TN'), ('fvg', 'Protezione Civile FVG', 'del Friül', 1, 'IT-36'), ('ita', 'AINEVA', 'del Vèneto', 0, 'IT-34'),
  ('lom', 'AINEVA', 'de la Llombardia', 0, 'IT-25'), ('pie', 'AINEVA', 'del Piemont', 0, 'IT-21'), ('vda', 'AINEVA', 'de la Vall d’Aosta', 0, 'IT-23'), ('slo', 'ARSO', 'd’Eslovènia', 1, 'SI'), ('ktn', 'LWD Kärnten', 'de Caríntia', 0, 'AT-02'), ('sbg', 'LWZ Salzburg', 'de Salzburg', 0, 'AT-05'),
  ('stm', 'LWD Steiermark', 'd’Estíria', 0, 'AT-06'), ('ooe', 'LWD Oberösterreich', 'de l’Alta Àustria', 0, 'AT-04'), ('noe', 'LWD Niederösterreich', 'de la Baixa Àustria', 0, 'AT-03'), ('vbg', 'LWD Vorarlberg', 'de Vorarlberg', 0, 'AT-08'), ('bay', 'LWD Bayern', 'de Baviera', 0, 'DE-BY'))],
 ['ofm', 'mapes', 'OpenFreeMap', 'El mapa de l’app', 1, '', 'https://tiles.openfreemap.org/planet', te('tiles')],
 ['relleu', 'mapes', 'Mapterhorn', 'Relleu, pendents i corbes', 1, '', t('https://tiles.mapterhorn.com/{z}/{x}/{y}.webp', (12, 2066, 1511)), img],
 ['esri', 'mapes', 'Esri', 'Satèl·lit', 0, '', t('https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}'), img],
 ['topo', 'mapes', 'OpenTopoMap', 'Mapa topogràfic', 0, '', t('https://tile.opentopomap.org/{z}/{x}/{y}.png'), img],
 ['freemap', 'mapes', 'Freemap', 'Mapa de muntanya', 0, '', t('https://outdoor.tiles.freemap.sk/{z}/{x}/{y}'), img],
 ['icgc', 'mapes', 'ICGC', 'Mapa de Catalunya', 0, '', t('https://geoserveis.icgc.cat/servei/catalunya/mapa-base/wmts/topografic/MON3857NW/{z}/{x}/{y}.png', (13, 4125, 3032)), img],
 ['ign', 'mapes', 'IGN', 'Mapa d’Espanya', 0, '', t(IGN), img],
 ['ignf', 'mapes', 'IGN France', 'Mapa de França', 0, '', t(GEO), img],
 ['swiss', 'mapes', 'swisstopo', 'Mapa de Suïssa', 0, '', t('https://wmts.geo.admin.ch/1.0.0/ch.swisstopo.pixelkarte-farbe/default/current/3857/{z}/{x}/{y}.jpeg', (13, 4268, 2888)), img],
 ['osm', 'mapes', 'OpenStreetMap', 'Mapa OpenStreetMap', 0, '', t('https://tile.openstreetmap.org/{z}/{x}/{y}.png'), img],
 ['osmus', 'mapes', 'OpenStreetMap US', 'Dificultat dels camins', 1, '', t('https://tiles.openstreetmap.us/vector/trails/{z}/{x}/{y}.mvt'), dades],
 ['cyclosm', 'mapes', 'CyclOSM', 'Mapa de bici', 0, '', t('https://a.tile-cyclosm.openstreetmap.fr/cyclosm/{z}/{x}/{y}.png'), img],
 ['ttc', 'mapes', 'TopoTresC', 'Dificultat dels camins', 0, '', t('https://api.topotresc.com/tiles/{z}/{x}/{y}.png', (13, 4125, 3032)), img],
 ['ohm', 'mapes', 'OpenHikingMap', 'Mapa de senders', 0, '', t('https://tile.openmaps.fr/openhikingmap/{z}/{x}/{y}.png'), img],
 ['wrk', 'mapes', 'Wanderreitkarte', 'Mapa de senderisme', 0, '', t('https://topo.wanderreitkarte.de/topo/{z}/{x}/{y}.png'), img],
 ['bkg', 'mapes', 'BKG TopPlusOpen', 'Mapa d’Alemanya', 0, '', t('https://sgx.geodatenzentrum.de/wmts_topplus_open/tile/1.0.0/web/default/WEBMERCATOR/{z}/{y}/{x}.png', (13, 4279, 2855)), img],
 ['wmt', 'mapes', 'Waymarked Trails', 'Senders GR i PR', 0, '', t('https://tile.waymarkedtrails.org/hiking/{z}/{x}/{y}.png'), img1],
 ['ski', 'mapes', 'OpenSnowMap', 'Pistes d’esquí', 0, '', t('https://tiles.opensnowmap.org/pistes/{z}/{x}/{y}.png', (13, 4118, 3026)), img1],
 ['elev', 'mapes', 'Terrain Tiles · AWS', 'Relleu de reserva', 0, '', t('https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png', (12, 2066, 1511)), img],
 ['mapes', 'mapes', 'Mapes del mes', 'Zones baixades al dia', 1, '', 'https://daniroes.github.io/rutes-i-cims-mapes/', None],
 ['brouter', 'rutes', 'BRouter', 'Dibuixar pels camins', 1, '', 'https://brouter.de/brouter?lonlats=0.6500,42.6690|0.6560,42.6640&profile=hiking-mountain&alternativeidx=0&format=geojson', te('features')],
 ['valhalla', 'rutes', 'Valhalla · FOSSGIS', 'Camins, de reserva', 0, '', 'https://valhalla1.openstreetmap.de/status', te('version')],
 ['overpass', 'rutes', 'Overpass', 'Cims, colls i refugis', 0, '', 'https://overpass-api.de/api/interpreter', over],
 ['cotxe', 'rutes', 'OSRM · FOSSGIS', 'Temps en cotxe', 0, '', 'https://routing.openstreetmap.de/routed-car/route/v1/driving/2.170,41.380;1.1000,42.1700?overview=false', te('routes')],
 ['cerca', 'rutes', 'Nominatim', 'Buscar llocs', 0, '', 'https://nominatim.openstreetmap.org/search?format=jsonv2&limit=1&q=Benasque', te(0)],
 ['c2c', 'rutes', 'Camptocamp', 'Gel, alpinisme i idees', 1, '', 'https://api.camptocamp.org/routes?limit=1', te('documents')],
 ['altim', 'rutes', 'Altimetrías · APM', 'Ports de bici', 0, '', 'https://www.altimetrias.net/', text('(?i)altimetr')],
 ['versions', 'rutes', 'GitHub', 'Versions de l’app', 1, '', 'https://daniroes.github.io/rutes-i-cims/versio.json', te('v')],
 ['refugis', 'rutes', 'refuges.info', 'Estat dels refugis', 0, '', 'https://www.refuges.info/api/point?id=153&format=geojson', te('features')],
]
def mapes(u):
    """el repositori de mapes es refà un cop al mes"""
    d = (ARA.date() - D.date.fromisoformat(J(u + 'mapes.json')['data'])).days
    if d > 40: raise ValueError(f'fa {d} dies que no es refan')
# quantes estacions en dona cada font, com a mínim, en un hivern normal
MIN = {'SLF': 100, 'Allaus Tirol': 60, 'Meteocat': 8, 'Météo-France': 60, 'GeoSphere': 40, 'Meteotrentino': 10, 'ARPA Lombardia': 20, 'DWD': 60, 'Meteo Südtirol': 10, 'CF Valle d’Aosta': 12, 'Meteo.ad': 3, 'ARPA Piemonte': 30, 'ARPAV': 15, 'ARPA FVG': 15, 'ARSO': 3}
def mira(s):
    err = None
    for k in range(3):
        try: (s[7] or mapes)(s[6]); return None
        except urllib.error.HTTPError as e:
            if e.code == 429: return None   # respon: només diu que avui ja li n'han demanat massa des d'aquí
            err = e; time.sleep(4 + 8 * k)
        except Exception as e: err = e; time.sleep(4 + 8 * k)
    return f'{type(err).__name__}: {err}'[:120]
def desa(OUT, est=None, diu=print):
    """est: quantes estacions ha donat cada font de neu, {nom: n}"""
    V = {}
    for f in (lambda: json.load(open(f'{OUT}/salut.json')), lambda: J(PUB + 'salut.json')):
        try: V = {x['k']: x for x in f()['s']}; break
        except Exception: pass
    with cf.ThreadPoolExecutor(6) as ex: R = [(s[:7], e) for s, e in zip(S, ex.map(mira, S))]
    for n, c in (est or {}).items(): R.append((['est:' + n, 'estacions', n, f'{c} estacions' if c else 'Cap estació', 0, HI, ''], None if c >= MIN.get(n, 0) else 'menys de les que tocaria'))
    L = []
    for (k, gr, nom, per, imp, temp, u), e in R:
        v = V.get(k, {}); fora = temp == HI and not HIVERN
        x = {'k': k, 'g': gr, 'n': nom, 'p': per, 'i': imp, 'ok': v.get('ok', 0) if e else t0}
        if gr == 'estacions': x['c'] = (est or {}).get(nom, 0)
        if fora and e: x['o'] = 1   # fora de temporada: no és cap problema
        elif e: x['f'] = v.get('f') or t0; x['e'] = e; x.update({'u': u} if u.startswith('http') and k not in ('copernicus', 'mapes', 'overpass') else {}); diu(f'salut: {nom} falla des de {D.datetime.fromtimestamp(x["f"], UTC):%d/%m %H:%M} ({e})')
        L.append(x)
    try:   # i el que es veu a l'app, és cert? Si no s'ha pogut mirar, queda el d'abans
        import control; C = {x['k']: x for x in control.desa(diu)}; W = []
        for k in ('v_cat', 'v_ara', 'v_pir', 'v_alp', 'v_neu', 'v_tem', 'v_sat', 'v_vol', 'v_app'):
            x, v = C.get(k), V.get(k, {})
            if x: x['t'] = t0; x['ok'] = v.get('ok', 0) if x.get('e') else t0; x.update({'f': v.get('f') or t0} if x.get('e') and not x.get('o') else {}); W.append(x)
            elif k in V and t0 - v.get('t', 0) < 3 * 86400: W.append(v)
        L = W + L
    except Exception as e: diu('control: no s\'ha pogut fer', type(e).__name__, str(e)[:160]); L = [x for x in V.values() if x['k'].startswith('v_') and t0 - x.get('t', 0) < 3 * 86400] + L
    json.dump({'t': t0, 's': L}, open(f'{OUT}/salut.json', 'w'), ensure_ascii=False, separators=(',', ':')); diu('salut:', sum('f' not in x for x in L), 'de', len(L), 'fonts responen'); return L
if __name__ == '__main__':
    o = sys.argv[1] if len(sys.argv) > 1 else '.'; est = None
    try: est = json.load(open(f'{o}/estacions.json'))['n']
    except Exception: pass
    desa(o, est)
