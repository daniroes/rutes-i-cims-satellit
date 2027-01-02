"""Recull la neu que mesuren ara les estacions dels Alps, el Pirineu i la Selva Negra i quant s'hi equivoca el model del temps.
Cada font va a part: si una no respon, les altres segueixen. Només dades obertes, amb la font escrita al fitxer."""
import csv, datetime as D, gzip, io, json, math, os, re, subprocess, sys, tempfile, time, urllib.parse, urllib.request, xml.etree.ElementTree as ET, zipfile, concurrent.futures as cf
import numpy as np
UTC = D.timezone.utc; ARA = D.datetime.now(UTC); rad = math.pi / 180; S3 = 'https://openmeteo.s3.amazonaws.com/'
# ICON-CH1 (MeteoSwiss) i HARMONIE (KNMI): la mateixa definició que gruix.js
MOD = {'ch': dict(n='meteoswiss_icon_ch1', o=43, l=10, y0=-4.06, x0=-6.46, d=.01, ny=705, nx=1089, km=1.112, R=5, sd=2.5, se=120, h=3), 'eu': dict(n='knmi_harmonie_arome_europe', o=35, l=-8, y0=-13.6, x0=-13.5, d=.05, ny=564, nx=676, km=5.56, R=14, sd=6, se=200, h=1)}
def g(u, t=60, n=3):
    for k in range(n):
        try: return urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'rutes-i-cims (github.com/daniroes)'}), timeout=t).read()
        except Exception as e: err = e; time.sleep(2 + 3 * k)
    raise err
J = lambda u, **k: json.loads(g(u, **k)); iso = lambda s: D.datetime.fromisoformat(s.replace('Z', '+00:00')).astimezone(UTC)
# ---- les fonts: [nom, lat, lon, alçada, cm, hora] ----
def slf():
    B = 'https://measurement-api.slf.ch/public/api/'; O = []
    for k in ('imis', 'study-plot'):
        S = {s['code']: s for s in J(f'{B}{k}/stations')}; L = {}
        for m in J(f'{B}{k}/measurements', t=120):
            if m.get('HS') is not None and m['station_code'] in S and (m['station_code'] not in L or m['measure_date'] > L[m['station_code']]['measure_date']): L[m['station_code']] = m
        O += [[S[c]['label'], S[c]['lat'], S[c]['lon'], S[c]['elevation'], m['HS'], iso(m['measure_date'])] for c, m in L.items() if S[c].get('type') not in ('WIND', 'FLOWCAPT', 'SPECIAL')]
    return O
def tirol(): return [[f['properties']['name'], f['geometry']['coordinates'][1], f['geometry']['coordinates'][0], f['geometry']['coordinates'][2], f['properties']['HS'], iso(f['properties']['date'])] for f in J('https://static.avalanche.report/weather_stations/stations.geojson')['features'] if f['properties'].get('HS') is not None]
XE = {'CG': ['Molló - Fabert', 42.3772, 2.4145, 1405], 'DG': ['Núria', 42.3985, 2.1552, 1971], 'DP': ['Das - Aeròdrom', 42.386, 1.8664, 1096], 'VS': ['Lac Redon', 42.6384, .7789, 2245], 'XH': ['Sort', 42.4054, 1.13, 677], 'XK': ['Puig Sesolles', 41.7736, 2.4377, 1666], 'XR': ['Prades', 41.3148, .9816, 927], 'YN': ['Vielha - Elipòrt', 42.6974, .802, 1029], 'YT': ['Bonabé', 42.7509, 1.0753, 1691], 'Z1': ['Bonaigua', 42.6469, .9849, 2262], 'Z2': ['Boí', 42.466, .884, 2537], 'Z3': ['Malniu', 42.4661, 1.7785, 2229], 'Z5': ['Certascan', 42.7003, 1.272, 2398], 'Z6': ['Sasseuva', 42.7701, .732, 2226], 'Z7': ['Espot', 42.5341, 1.0547, 2519], 'Z9': ['Cadí Nord', 42.2927, 1.715, 2145], 'ZB': ['Salòria', 42.5194, 1.366, 2451], 'ZC': ['Ulldeter', 42.421, 2.2459, 2413], 'ZE': ['Port del Comte', 42.1908, 1.5321, 2288]}
def meteocat():
    S = {}
    for x in J('https://analisi.transparenciacatalunya.cat/resource/nzvn-apee.json?codi_variable=38&$order=data_lectura%20DESC&$limit=200'):
        if x['codi_estacio'] in XE: S.setdefault(x['codi_estacio'], [*XE[x['codi_estacio']], float(x['valor_lectura']), iso(x['data_lectura'] + 'Z')])
    return list(S.values())
def franca():
    """Météo-France: les estacions d'esquí que mesuren cada matí (NIVO), les automàtiques d'alta muntanya (NIVOSE) i la resta"""
    B = 'https://meteofrance.s3.sbg.io.cloud.ovh.net/data/synchro_ftp/BASE/QUOT/Q_{}_latest-{}-{}_autres-parametres.csv.gz'; O = []
    def dep(d):
        for y in (ARA.year, ARA.year - 1):
            try: t = gzip.decompress(g(B.format(d, y, y + 1), n=2)).decode('utf8', 'replace')
            except Exception: continue
            R = {}
            for r in csv.DictReader(io.StringIO(t), delimiter=';'):
                if r['NEIGETOT06'] and (r['NUM_POSTE'] not in R or r['AAAAMMJJ'] > R[r['NUM_POSTE']]['AAAAMMJJ']): R[r['NUM_POSTE']] = r
            L = [[re.sub(r'[ _-]*(NIVO|NIVOSE|-S-)$', '', r['NOM_USUEL']).title(), float(r['LAT']), float(r['LON']), float(r['ALTI']), float(r['NEIGETOT06']), D.datetime.strptime(r['AAAAMMJJ'] + '06', '%Y%m%d%H').replace(tzinfo=UTC)] for r in R.values()]
            if any(x[5] > ARA - D.timedelta(hours=84) for x in L): return L
        return []
    with cf.ThreadPoolExecutor(5) as ex:
        for L in ex.map(dep, '01 04 05 06 26 38 73 74 25 39 68 88 90 09 11 31 64 65 66'.split()): O += L
    return O
def austria():
    O = austria_()
    if len(O) < 50: time.sleep(150); O = max(O, austria_(), key=len)   # just quan toca la lectura nova, la majoria encara no hi són
    return O
def austria_():
    M = [s for s in J('https://dataset.api.hub.geosphere.at/v1/station/current/tawes-v1-10min/metadata')['stations'] if s['is_active'] and s['lat'] < 48.3]; H = {s['id']: s for s in M}; O = []
    for i in range(0, len(M), 60):
        j = J('https://dataset.api.hub.geosphere.at/v1/station/current/tawes-v1-10min?parameters=SCHNEE&output_format=geojson&station_ids=' + ','.join(s['id'] for s in M[i:i + 60])); t = iso(j['timestamps'][-1])
        for f in j['features']:
            v = f['properties']['parameters']['SCHNEE']['data'][-1]; s = H[f['properties']['station']]
            if v is not None: O.append([s['name'].title(), s['lat'], s['lon'], s['altitude'], v, t])
    return O
def trentino():
    B = 'http://dati.meteotrentino.it/service.asmx/'; C = {c['codice']: c for c in J(B + 'listaCampiNeveJson')['listacampineve']}; O = []
    for r in ET.fromstring(g(B + 'tuttiUltimiRilieviNeve')):
        x = {q.tag.split('}')[1]: (q.text or '').strip() for q in r}; c = C.get(x['codStaz'])
        if c and re.fullmatch(r'\d{1,3}', x['hs']): d = D.datetime.strptime(x['dataMis'][:10], '%d/%m/%Y'); O.append([c['nome'].title(), c['lat'], c['lon'], c['quota'], float(x['hs']), d.replace(hour=8, tzinfo=UTC)])
    return O
def lombardia():
    S = {s['idsensore']: s for s in J('https://www.dati.lombardia.it/resource/nf78-nj6b.json?tipologia=Altezza%20Neve&storico=N&$limit=200')}; L = {}
    w = urllib.parse.quote(f"idsensore in({','.join(repr(k) for k in S)}) and data>'{(ARA - D.timedelta(hours=20)):%Y-%m-%dT%H:%M:%S}' and stato='VA'")
    for x in J(f'https://www.dati.lombardia.it/resource/647i-nhxk.json?$where={w}&$order=data%20DESC&$limit=20000'): L.setdefault(x['idsensore'], x)
    # hora solar local tot l'any
    return [[S[k]['nomestazione'], float(S[k]['lat']), float(S[k]['lng']), float(S[k]['quota']), float(x['valore']), D.datetime.fromisoformat(x['data'][:19]).replace(tzinfo=D.timezone(D.timedelta(hours=1))).astimezone(UTC)] for k, x in L.items()]
def eslovenia():
    O = []
    for m in ET.fromstring(g('https://meteo.arso.gov.si/uploads/probase/www/observ/surface/text/sl/observation_si_latest.xml')).iter('metData'):
        v = (m.findtext('snow') or '').strip()
        if re.fullmatch(r'\d+(\.\d+)?', v): O.append([m.findtext('domain_longTitle'), float(m.findtext('domain_lat')), float(m.findtext('domain_lon')), float(m.findtext('domain_altitude')), float(v), D.datetime.strptime(m.findtext('tsValid_issued_UTC'), '%d.%m.%Y %H:%M UTC').replace(tzinfo=UTC)])
    def un(c):
        try:
            m = ET.fromstring(g(f'https://meteo.arso.gov.si/uploads/probase/www/observ/surface/text/sl/observationAms_{c}_latest.xml', n=2)).find('metData'); v = (m.findtext('snow') or '').strip()
            if re.fullmatch(r'\d+(\.\d+)?', v): return [m.findtext('domain_longTitle'), float(m.findtext('domain_lat')), float(m.findtext('domain_lon')), float(m.findtext('domain_altitude')), float(v), D.datetime.strptime(m.findtext('tsValid_issued_UTC'), '%d.%m.%Y %H:%M UTC').replace(tzinfo=UTC)]
        except Exception: pass
    with cf.ThreadPoolExecutor(4) as ex: O += [x for x in ex.map(un, ('KREDA-ICA', 'KANIN', 'VOGEL', 'ZELENICA', 'VRSIC', 'KRVAVEC', 'ROGLA', 'BLEGOS', 'JEZERSKO', 'RATECE', 'KRN', 'SVISCAKI', 'NANOS', 'LISCA')) if x and x[0] not in {o[0] for o in O}]
    return O
def alemanya():
    B = 'https://opendata.dwd.de/climate_environment/CDC/observations_germany/climate/daily/'; S = {}; vell = f'{ARA - D.timedelta(days=5):%Y%m%d}'
    for sub, des, zp, col in (('more_precip/recent/', 'RR_Tageswerte_Beschreibung_Stationen.txt', 'tageswerte_RR_%s_akt.zip', 'SH_TAG'), ('kl/recent/', 'KL_Tageswerte_Beschreibung_Stationen.txt', 'tageswerte_KL_%s_akt.zip', 'SHK_TAG')):
        for l in g(B + sub + des).decode('latin1').splitlines()[2:]:
            m = re.match(r'(\d{5}) (\d{8}) (\d{8})\s+(-?\d+)\s+([\d.]+)\s+([\d.]+)\s+(.+?)\s{2,}', l)
            if m and m[3] >= vell and 47.2 < float(m[5]) < 49 and 7.4 < float(m[6]) < 13.3 and int(m[4]) >= 550: S.setdefault(m[1], [m[7], float(m[5]), float(m[6]), float(m[4]), B + sub + zp % m[1], col])
    def un(s):
        try:
            z = zipfile.ZipFile(io.BytesIO(g(s[4], n=2))); R = [l.split(';') for l in z.read(next(x for x in z.namelist() if x.startswith('produkt'))).decode('latin1').splitlines()]; i = [x.strip() for x in R[0]].index(s[5])
            for r in R[:0:-1]:
                if float(r[i]) > -900: return [*s[:4], float(r[i]), D.datetime.strptime(r[1].strip() + '06', '%Y%m%d%H').replace(tzinfo=UTC)]
        except Exception: pass
    with cf.ThreadPoolExecutor(8) as ex: return [x for x in ex.map(un, S.values()) if x]
def tirolsud():
    B = 'https://geoservices.buergernetz.bz.it/services/meteo/v1/'; S = {f['properties']['SCODE']: f['properties'] for f in J(B + 'stations')['features']}; O = []
    for x in J(B + 'sensors'):
        if x['TYPE'] != 'HS' or x.get('VALUE') is None or x['SCODE'] not in S: continue
        c = S[x['SCODE']]; d, z = x['DATE'][:19], x['DATE'][19:]; O.append([c['NAME_D'].title(), c['LAT'], c['LONG'], c['ALT'], x['VALUE'], D.datetime.fromisoformat(d).replace(tzinfo=D.timezone(D.timedelta(hours=2 if z == 'CEST' else 1))).astimezone(UTC)])
    return O
# ARPA Piemonte (CC BY 4.0): el gruix de cada matí, revisat per ells
def piemont():
    B = 'https://utility.arpa.piemonte.it/api_realtime/'; S = {s['station_code']: s for s in J(B + 'pie_anag')}; L = {}
    for x in J(B + 'pie_neve'):
        c = x['station_code']
        if x['validated_snow_height'] is not None and c in S and (c not in L or x['date'] > L[c]['date']): L[c] = x
    return [[S[c]['name'].title(), S[c]['lat'], S[c]['lng'], S[c]['quote'], x['validated_snow_height'], iso(x['date'])] for c, x in L.items()]
# ARPAV (CC BY 4.0): un fitxer per estació, amb les últimes 48 hores. Hora solar tot l'any
def veneto():
    B = 'https://meteo.arpa.veneto.it/meteo/dati_meteo/xml/'
    def un(s):
        try:
            for k in ET.fromstring(g(B + s.findtext('LINKSTAZ'), n=2)).iter('SENSORE'):
                if k.findtext('TYPE') != 'LIVNEVE': continue
                u = 100 if (k.findtext('UNITNM') or '').strip() == 'm' else 1; V = [(d.get('ISTANTE'), float(d.findtext('VM'))) for d in k.iter('DATI') if re.fullmatch(r'-?[\d.]+', (d.findtext('VM') or '').strip())]
                if V: t, v = max(V); return [s.findtext('NOME').strip(), float(s.findtext('Y')), float(s.findtext('X')), float(s.findtext('QUOTA')), v * u, D.datetime.strptime(t[:12], '%Y%m%d%H%M').replace(tzinfo=D.timezone(D.timedelta(hours=1))).astimezone(UTC)]
        except Exception: pass
    with cf.ThreadPoolExecutor(4) as ex: return [x for x in ex.map(un, list(ET.fromstring(g(B + 'stazioni_neve.xml')).iter('STAZIONE'))) if x]
# ARPA FVG i Protezione Civile (CC BY 4.0): un fitxer per estació. El lloc surt del seu mapa d'estacions
XF = {'136': ['Sappada', 46.57, 12.7083, 1265], 'A204': ['Malga Rest', 46.3482, 12.7985, 1520], 'A226': ['Malga Valine', 46.2359, 12.6761, 1346], 'A409': ['Baldass', 46.2423, 12.573, 1817], 'A410': ['Casera Podestine', 46.2973, 12.6018, 1015], 'A411': ['Casera Pradut', 46.2558, 12.564, 1425], 'A414': ['Forcella Savalons', 46.3493, 12.4858, 1935], 'A416': ['Rifugio Pussa', 46.3452, 12.591, 925], 'A467': ['Pala Barzana', 46.196, 12.6591, 845], 'A601': ['Val Sughet', 46.1181, 12.5058, 1704], 'A603': ['Candaglia', 46.0641, 12.4429, 1258], 'B001': ['Erto e Casso', 46.2777, 12.3706, 851], 'B004': ['Rifugio Maniago', 46.3207, 12.3937, 1717], 'C032': ['Malga Chiampiuz', 46.3512, 12.679, 1710], 'C052': ['Sella Chianzutan', 46.3589, 12.9403, 954], 'C100': ['Sauris di Sopra', 46.4673, 12.682, 1414], 'C104': ['Casera Pieltinis', 46.4841, 12.723, 1742], 'C150': ['Forni Avoltri', 46.5867, 12.7738, 888], 'C156': ['Ravascletto', 46.5195, 12.9174, 913], 'C164': ['Stadio Biathlon Piani di Luzza', 46.5705, 12.7466, 1045], 'C206': ['Malga Plotta', 46.5943, 12.8998, 1983], 'C207': ['Pramosio', 46.5873, 13.0293, 1522], 'C208': ['Casera Zoufplan bassa', 46.5574, 12.9836, 1671], 'C211': ['Rifugio Tamai - Zoncolan', 46.5014, 12.9316, 1710], 'C236': ['Casera Del Mestri', 46.4813, 13.1412, 1515], 'C301': ['Val Ugovizza', 46.5432, 13.4749, 1146], 'C307': ['Malga Acomizza', 46.5482, 13.5154, 1729], 'C361': ['Sella di Sompdogna', 46.4622, 13.4485, 1392], 'C412': ['Livinal Lunc', 46.3751, 13.4697, 1837], 'C414': ['Sella Nevea', 46.3906, 13.476, 1174], 'C445': ['Bivacco Bianchi', 46.4562, 13.2487, 1685], 'CDP': ['Cave del Predil', 46.4371, 13.5677, 914], 'FSP': ['Forni di Sopra', 46.4098, 12.5937, 922], 'N108': ['Gran Monte', 46.2907, 13.3508, 1422], 'N417': ['Malghe Mersino - Matajur', 46.2123, 13.5243, 1479], 'PIA': ['Piancavallo', 46.1149, 12.5244, 1275], 'V005': ['Fusine Valico', 46.496, 13.6869, 849], 'V008': ['Passo Predil', 46.4188, 13.5738, 1148], 'V013': ['Fusine Alpe del Lago', 46.4668, 13.6621, 1007], 'ZON': ['Monte Zoncolan', 46.5024, 12.9263, 1750]}
def friul():
    def un(c):
        try:
            m = ET.fromstring(g(f'https://dev.meteo.fvg.it/xml/stazioni/{c}.xml', n=2)).find('meteo_data'); v = (m.findtext('hneve') or '').strip()
            if re.fullmatch(r'-?\d+(\.\d+)?', v): return [*XF[c], float(v), D.datetime.strptime(m.findtext('observation_time').strip(), '%d/%m/%Y %H.%M UTC').replace(tzinfo=UTC)]
        except Exception: pass
    with cf.ThreadPoolExecutor(4) as ex: return [x for x in ex.map(un, XF) if x]
MES = 'gennaio febbraio marzo aprile maggio giugno luglio agosto settembre ottobre novembre dicembre'.split()
def aosta():
    """el Centro Funzionale només ho publica en PDF: una pàgina per estació, amb la taula de les últimes 24 h (hora, temperatura, neu). Hora local"""
    try: import pypdf
    except ImportError: subprocess.run([sys.executable, '-m', 'pip', 'install', '-q', 'pypdf==5.9.0'], check=True); import pypdf
    from zoneinfo import ZoneInfo
    def zona(z):
        O = []
        for p in pypdf.PdfReader(io.BytesIO(g(f'https://cf.regione.vda.it/allegati/bollettini/dettaglio/nivometri_Zona_{z}.pdf', t=90))).pages:
            t = p.extract_text(); c = re.search(r'latitudine\s*(\d+\.\d+);\s*longitudine\s*(\d+\.\d+)', t); q = re.search(r'Quota:\s*(\d+)', t); a = re.search(r'(\d{1,2}) (' + '|'.join(MES) + r') (\d{4}) - (\d\d):(\d\d)', t)
            if not (c and q and a): continue
            n = next((l.strip() for l in reversed(t[:q.start()].splitlines()) if l.strip() and ' - ' in l and not re.search(r'\d{4} - \d\d:', l)), '?'); fi = D.datetime(int(a[3]), MES.index(a[2]) + 1, int(a[1]), int(a[4]), int(a[5]))
            L = re.findall(r'^\s*(\d\d) - (\d\d):(\d\d)[ ]+(-?[\d.]+)[ ]+(-?[\d.]+)\s*$', t, re.M)   # només les files amb temperatura i neu
            if not L: continue
            x = L[-1]; d = fi.replace(hour=int(x[1]), minute=int(x[2]))
            if int(x[0]) != fi.day: d -= D.timedelta(days=1)
            if d.day == int(x[0]): O.append([re.sub(r'^.* - ', '', n) if n.count(' - ') == 1 else n, float(c[1]), float(c[2]), float(q[1]), float(x[4]), d.replace(tzinfo=ZoneInfo('Europe/Rome')).astimezone(UTC)])
        return O
    return [x for z in 'ABCD' for x in zona(z)]
# el butlletí d'allaus d'Andorra diu el gruix fora de pista de cada zona, al nord i al sud, a 1500, 2000 i 2500 m
ZAND = {'nord': (42.612, 1.515), 'centre': (42.56, 1.60), 'sud': (42.475, 1.56)}
def andorra():
    t = re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', g('https://www.meteo.ad/estatneu').decode('utf8', 'replace'))); d = re.search(r'Elaborat el (\d\d)/(\d\d)/(\d{4}) (\d\d):(\d\d)', t); t = t[t.index('fora de pista'):]; O = []
    h = D.datetime(int(d[3]), int(d[2]), int(d[1]), 12, tzinfo=UTC)
    for z, (la, lo) in ZAND.items():
        m = re.search(r'Zona ' + z + r' Gruix neu Mantell Nival 1500m 2000m 2500m N \d+ m (\d+) cm (\d+) cm (\d+) cm S \d+ m (\d+) cm (\d+) cm (\d+) cm', t)
        if m: v = [int(x) for x in m.groups()]; O += [[f'Andorra {z} {e} m', la + .0045 * k, lo, e, (v[k] + v[k + 3]) / 2, h] for k, e in ((1, 2000), (2, 2500))]
    return O
def aemet():
    """les automàtiques de l'AEMET que mesuren neu (Aragó, Navarra, Cantàbria, Sistema Central). Cal una clau gratuïta, desada com a secret AEMET del repositori"""
    u = J('https://opendata.aemet.es/opendata/api/observacion/convencional/todas?api_key=' + os.environ['AEMET'])['datos']; L = {}
    for x in json.loads(g(u).decode('latin1')):
        if x.get('nieve') is not None and (x['idema'] not in L or x['fint'] > L[x['idema']]['fint']): L[x['idema']] = x
    return [[x['ubi'].title(), x['lat'], x['lon'], x['alt'], x['nieve'], iso(x['fint'] if '+' in x['fint'] or x['fint'].endswith('Z') else x['fint'] + 'Z')] for x in L.values()]
FONTS = [('SLF', slf), ('Allaus Tirol', tirol), ('Meteocat', meteocat), ('Météo-France', franca), ('GeoSphere', austria), ('Meteotrentino', trentino), ('ARPA Lombardia', lombardia), ('ARSO', eslovenia), ('DWD', alemanya), ('Meteo Südtirol', tirolsud), ('CF Valle d’Aosta', aosta), ('Meteo.ad', andorra), ('ARPA Piemonte', piemont), ('ARPAV', veneto), ('ARPA FVG', friul)] + ([('AEMET', aemet)] if os.environ.get('AEMET') else [])
# ---- el model ----
def ij(m, la, lo):
    la, lo = np.asarray(la) * rad, (np.asarray(lo) - m['l']) * rad; t = (90 - m['o']) * rad; x, y, z = np.cos(la) * np.cos(lo), np.cos(la) * np.sin(lo), np.sin(la)
    return (np.arcsin(-math.sin(t) * x + math.cos(t) * z) / rad - m['y0']) / m['d'], (np.arctan2(y, math.cos(t) * x + math.sin(t) * z) / rad - m['x0']) / m['d']
def llegeix(u, var=None):
    import omfiles
    f = tempfile.NamedTemporaryFile(suffix='.om', delete=False); f.write(g(u, t=120)); f.close()
    try: r = omfiles.OmFileReader.from_path(f.name); return np.asarray((r.get_child_by_name(var) if var else r)[:, :])
    finally: os.unlink(f.name)
def graella(m, t):
    """el gruix a l'hora t: de la passada més nova que ja hi arribi"""
    t = (t + D.timedelta(minutes=30)).replace(minute=0, second=0, microsecond=0)
    for k in range(6):
        r = t - D.timedelta(hours=t.hour % m['h'] + k * m['h'])
        try: return llegeix(f"{S3}data_spatial/{m['n']}/{r:%Y/%m/%d/%H00Z}/{t:%Y-%m-%dT%H00}.om", 'snow_depth')
        except Exception as e: err = e
    raise err
def punt(m, G, H, i, j, e):
    v = math.ceil(m['R'] / m['km']); a, b = round(float(i)), round(float(j))
    if not (v < a < m['ny'] - 1 - v and v < b < m['nx'] - 1 - v): return float('nan')
    y, x = np.mgrid[a - v:a + v + 1, b - v:b + v + 1]; d = np.hypot(y - i, x - j) * m['km']; G, H = G[a - v:a + v + 1, b - v:b + v + 1], H[a - v:a + v + 1, b - v:b + v + 1]; k = (d <= m['R']) & (G >= 0) & (H > -500)
    if not k.any(): return float('nan')
    q = np.exp(-(d[k] / m['sd']) ** 2 - ((H[k] - e) / m['se']) ** 2) + 1e-9 * np.exp(-np.abs(H[k] - e) / 50); return float((q * np.minimum(G[k], 6)).sum() / q.sum() * 100)
def fes(diu=print, max_h=84):
    try: import omfiles
    except ImportError: subprocess.run([sys.executable, '-m', 'pip', 'install', '-q', 'omfiles==1.2.0'], check=True)
    E = []; N = {}
    with cf.ThreadPoolExecutor(5) as ex:
        F = [(n, ex.submit(f)) for n, f in FONTS]
        for n, f in F:
            try: L = [x for x in f.result() if ARA - x[5] < D.timedelta(hours=max_h) and -30 <= x[4] < 800 and x[3] and x[3] >= 500]; N[n] = len(L); E += [[*x[:4], max(0., x[4]), x[5], n] for x in L]
            except Exception as e: N[n] = 0; diu(f'estacions: {n} no respon ({type(e).__name__}: {str(e)[:80]})')
    # el mateix lloc en dues xarxes: la lectura més nova
    E.sort(key=lambda x: x[5], reverse=True); U = []
    for x in E:
        if not any(abs(x[1] - y[1]) < .004 and abs(x[2] - y[2]) < .006 and abs(x[3] - y[3]) < 60 for y in U): U.append(x)
    f = {k: np.full(len(U), np.nan) for k in MOD}
    for k, m in MOD.items():
        L = [q for q, x in enumerate(U) if k == 'ch' or x[1] < 43.6 and x[2] < 3.6]; H = llegeix(f"{S3}data/{m['n']}/static/HSURF.om"); T = {}
        for q in L: T.setdefault((U[q][5] + D.timedelta(minutes=30)).replace(minute=0, second=0, microsecond=0), []).append(q)
        for t, Q in T.items():
            try: G = graella(m, t)
            except Exception as e: diu('estacions: sense model a les', t, type(e).__name__); continue
            for q in Q: i, j = ij(m, U[q][1], U[q][2]); f[k][q] = punt(m, G, H, i, j, U[q][3])
    return U, f, N

def neteja(U, f):
    """una estació que s'equivoca molt i no s'assembla a cap de les del voltant: sensor espatllat o lloc ventat"""
    la, lo, e, o = [np.array([x[k] for x in U], float) for k in (1, 2, 3, 4)]; ok = np.ones(len(U), bool)
    for q in f.values():
        F = o - q; z = np.isfinite(F); i = np.where(z)[0]
        if not len(i): continue
        d = np.hypot((la[i][:, None] - la[i]) * 111.2, (lo[i][:, None] - lo[i]) * 111.2 * np.cos(la[i] * rad)[:, None]); w = np.exp(-(d / 25) ** 2 - ((e[i][:, None] - e[i]) / 400) ** 2); np.fill_diagonal(w, 0); n = w.sum(1); mu = (w * F[i]).sum(1) / np.maximum(n, 1e-9); ok[i[(np.abs(F[i] - mu) > 90) & (n > .5) | (np.abs(F[i]) > 150)]] = False
    return ok
def desa(OUT, diu=print):
    """OUT/estacions.json: [nom, lat, lon, alçada, cm mesurats, quant s'hi equivoca cada model (1 km, 5 km), hora, font]"""
    U, f, N = fes(diu); ok = neteja(U, f); r = lambda v: None if v != v else round(float(v)); S = list(N)
    L = [[x[0], round(x[1], 4), round(x[2], 4), round(x[3]), round(x[4]), r(x[4] - f['ch'][k]), r(x[4] - f['eu'][k]), int(x[5].timestamp() // 3600), S.index(x[6])] for k, x in enumerate(U) if ok[k] and (f['ch'][k] == f['ch'][k] or f['eu'][k] == f['eu'][k])]
    # si una font avui no respon o en falten moltes, es queda la seva última lectura fins que sigui massa vella
    for u in (lambda: json.load(open(f'{OUT}/estacions.json')), lambda: J('https://daniroes.github.io/rutes-i-cims-satellit/estacions.json', n=1)):
        try: V = u()
        except Exception: continue
        for n in S:
            if n in V['f'] and N[n] < .6 * V['n'][n]: k, hi = V['f'].index(n), {(x[1], x[2]) for x in L}; L += [[*x[:8], S.index(n)] for x in V['s'] if x[8] == k and (x[1], x[2]) not in hi and x[7] * 3600 > ARA.timestamp() - 84 * 3600]
        break
    if len(L) < 150: raise RuntimeError(f'nomes {len(L)} estacions')
    t = int(ARA.timestamp()); json.dump({'t': t, 'f': S, 'n': N, 's': L}, open(f'{OUT}/estacions.json', 'w'), ensure_ascii=False, separators=(',', ':')); diu('estacions:', len(L), 'de', len(U), N); return t, N
if __name__ == '__main__': desa(sys.argv[1] if len(sys.argv) > 1 else '.')
