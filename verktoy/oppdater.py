#!/usr/bin/env python3
"""Sammenligner Mearka med dataene i appen og skriver nye datafiler.

  python3 -I verktoy/oppdater.py            henter fra Mearka og oppdaterer filene i repoet
  python3 -I verktoy/oppdater.py --prov     viser bare hva som ville blitt endret
  ... --kilde MAPPE                         leser merker.json, snitt.json og geografi.json fra en mappe (til testing)

Sluttkode 0: ingen endringer. 10: endringer skrevet, klare til publisering. 2: stoppet, ingenting skrevet.
Krever: pillow numpy scikit-image. Merker slettes aldri: fjernede merker flyttes til arkivet i endringer.json.
"""
import argparse, base64, collections, datetime, hashlib, io, json, os, re, shutil, sys, urllib.request
import numpy as np
from PIL import Image, ImageDraw
from skimage.filters import gaussian
from skimage.measure import find_contours, approximate_polygon

ROT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
API = 'https://reinmerker-innsyn.landbruksdirektoratet.no/api/v1/reinmerke/'
APPFILER = ['index.html', 'manifest.webmanifest', 'ikon-180.png', 'ikon-512.png', 'merker.json', 'snitt.json', 'kart.json', 'endringer.json']
FELT = ['nr', 'o', 'd', 'ar', 'v', 'h', 'ut', 's']  # tegningen (p) sammenlignes med kontrollsum av originalbildet

class Stopp(Exception): pass

def hent(navn, kilde):
    if kilde: return json.load(open(os.path.join(kilde, navn + '.json')))
    with urllib.request.urlopen(urllib.request.Request(API + navn, headers={'Accept': 'application/json'}), timeout=120) as r:
        if r.status != 200: raise Stopp(f'{navn}: HTTP {r.status}')
        return json.load(r)

def les(f): return json.load(open(os.path.join(ROT, f)))
def rader(l): return '[\n' + ',\n'.join(json.dumps(r, ensure_ascii=False, separators=(',', ':')) for r in l) + '\n]'
def sum_(b): return hashlib.sha256(b.encode()).hexdigest()[:16]

def rens(t):
    t = (t or '').replace('hoa?nkka', 'hoaŋkka').replace('man?il', 'maŋil')
    t = re.sub(r'(?i)(?<=ma|oa)\?(?=[a-zš])', 'ŋ', t)  # registeret har mistet noen ŋ
    t = re.sub(r'\s+', ' ', t); t = re.sub(r'(\s*,)+\s*', ', ', t).strip(' ,')
    return t[:1].upper() + t[1:]

def tegning(b):
    L = np.array(Image.open(io.BytesIO(base64.b64decode(b))).convert('RGB').convert('L')).astype(float)
    if L.shape != (150, 422): raise Stopp(f'uventet bildestørrelse {L.shape}')
    L[L < 100] = 255; L = np.maximum(L, 128); a = (255 - L) / 127
    areal = lambda c: abs(np.dot(c[:-1, 0], c[1:, 1]) - np.dot(c[1:, 0], c[:-1, 1])) / 2
    cs = sorted([c for c in find_contours(np.pad(a, 1), .5) if len(c) > 8 and areal(c) > 6], key=areal, reverse=True)
    im = np.zeros((600, 1688), bool); ut = ''
    for c in cs:
        q = [(round(round(float(x), 1) * 10), round(round(float(y), 1) * 10)) for y, x in approximate_polygon(c, .4) - .5][:-1]
        x, y = q[0]; d = []
        for u, v in q[1:]: d.append(f'{u - x} {v - y}'); x, y = u, v
        ut += f'M{q[0][0]} {q[0][1]}l' + ' '.join(d).replace(' -', '-') + 'z'
        lag = Image.new('1', (1688, 600)); ImageDraw.Draw(lag).polygon([(u * .4, v * .4) for u, v in q], fill=1); im ^= np.array(lag)
    r = np.array(Image.fromarray(im).convert('L').resize((422, 150), Image.BOX)).astype(float) / 255
    if not cs or np.minimum(r, a).sum() / np.maximum(r, a).sum() < .985: raise Stopp('en tegning ble ikke lik originalen')
    return ut

def form(b, pos):
    """Fylt øre med snittet skåret ut. I registerets bilde er selve øret gjennomsiktig, og kantlinjen ligger halvt innenfor."""
    B = np.array(Image.open(io.BytesIO(base64.b64decode(b))).convert('RGBA')).astype(float)
    if B.shape[:2] != (150, 422): raise Stopp(f'uventet størrelse på snittbilde {B.shape}')
    a = np.where(B[..., 3] == 0, 1, np.where(B[..., 0] < 200, .5, 0))
    a[:, 206:217] = np.where(B[:, 206:217, 3] == 0, 1, 0)  # streken mellom ørene
    a = a[:, 211:] if pos < 4 else a[:, :211]; x0 = 211 if pos < 4 else 0
    if not .2 < a.mean() < .95: raise Stopp('snittbildet har ikke et fylt øre')
    G = gaussian(np.pad(a, 3), .6); ut = ''; im = Image.new('1', (844, 600)); im = np.array(im)
    for c in find_contours(G, .5):
        q = [(round((x - 2.5 + x0) * 10), round((y - 2.5) * 10)) for y, x in approximate_polygon(c, .42)][:-1]
        if len(q) < 3 or abs(sum(q[k - 1][0] * q[k][1] - q[k][0] * q[k - 1][1] for k in range(len(q)))) < 1200: continue
        ut += f'M{q[0][0]} {q[0][1]}l' + ' '.join(f'{u - x} {v - y}' for (x, y), (u, v) in zip(q, q[1:])).replace(' -', '-') + 'z'
        lag = Image.new('1', (844, 600)); ImageDraw.Draw(lag).polygon([((u - x0 * 10) * .4, v * .4) for u, v in q], fill=1); im ^= np.array(lag)
    r = np.array(Image.fromarray(im).convert('L').resize((211, 150), Image.BOX)).astype(float) / 255
    form.iou = np.minimum(r, a).sum() / np.maximum(r, a).sum()
    if form.iou < .985: raise Stopp('en snittform ble ikke lik originalen')
    return ut

def sett_versjon(ROT=ROT):
    """Ny versjon i sw.js når en fil i appen er endret, slik at telefonene henter den."""
    v = hashlib.sha256(b''.join(open(os.path.join(ROT, f), 'rb').read() for f in APPFILER)).hexdigest()[:10]
    p = os.path.join(ROT, 'sw.js'); s = open(p).read(); n, k = re.subn(r"V='reinmerker-[0-9a-z]+'", f"V='reinmerker-{v}'", s, count=1)
    if k != 1: raise Stopp('fant ikke versjonen i sw.js')
    open(p, 'w').write(n)

def kopier(mappe):
    """Legger de samme dataene i appen på finnreinmerke.no (mappen app/ i det repoet). Navn, utseende og kart der røres ikke (kart.json der har Trollheimen som eget område)."""
    if not os.path.isfile(os.path.join(mappe, 'sw.js')): raise Stopp(f'{mappe} er ikke en app-mappe')
    for f in ['merker.json', 'snitt.json', 'endringer.json', 'sjekket.json']: shutil.copyfile(os.path.join(ROT, f), os.path.join(mappe, f))
    sett_versjon(mappe)

def kjor(a):
    dato = a.dato or datetime.date.today().isoformat()
    M, S, G = hent('merker', a.kilde)['merker'], hent('snitt', a.kilde)['snitt'], hent('geografi', a.kilde)
    gml = les('merker.json'); G0 = {m['id']: m for m in gml}; E = les('endringer.json'); H0 = les('verktoy/bildesummer.json'); kart = les('kart.json')
    arkiv = {m['id']: m for m in E['arkiv']}
    # --- kontroll av det som er hentet ---
    if len({x['id'] for x in M}) != len(M): raise Stopp('samme id finnes flere ganger')
    if any(not x.get('bilde') or not x.get('merkenr') or not x.get('registreringsAar') for x in M): raise Stopp('merker mangler bilde, nummer eller år')
    geo = [{'id': o['omraadeId'], 'navn': o['omraadeNavn'], 'd': [{'id': d['distriktId'], 'navn': d['distriktNavn']} for d in o['distrikter']]} for o in G]
    flat = lambda g: {(o['id'], o['navn'], d['id'], d['navn']) for o in g for d in o['d']}
    if flat(geo) != flat(kart['omr']): raise Stopp('distriktene er endret og må kobles til kartet for hånd: ' + str(sorted(flat(geo) ^ flat(kart['omr']))))
    kjent = {d['id'] for o in geo for d in o['d']}
    if any(x['distriktId'] not in kjent for x in M if x['distriktId'] is not None): raise Stopp('merker har ukjent distrikt')
    # --- bygg og sammenlign ---
    ny, H = [], {}
    for x in sorted(M, key=lambda x: (x['merkenr'], )):
        H[x['id']] = h = sum_(x['bilde']); g = G0.get(x['id']) or arkiv.get(x['id'])
        r = {'id': x['id'], 'nr': x['merkenr'], 'o': x['omraadeId'], 'd': x['distriktId'], 'ar': x['registreringsAar'], 'v': rens(x['merkenavnVenstre']), 'h': rens(x['merkenavnHoeyre']),
             'ut': int(bool(x['utgaaende'])), 's': [(x[f'snittPosisjon{i}'] or '').strip('-') for i in range(1, 7)]}
        r['p'] = g['p'] if g and H0.get(str(x['id'])) == h else tegning(x['bilde']); ny.append(r)
    N = {m['id']: m for m in ny}
    nye = [i for i in N if i not in G0]; borte = [i for i in G0 if i not in N]; endret = []
    for i in N:
        if i in G0:
            f = {k: [G0[i][k], N[i][k]] for k in FELT + ['p'] if G0[i][k] != N[i][k]}
            if f: endret.append({'id': i, 'f': f})
    # Ny eier eller ny registrering får ny id i Mearka, med samme merkenummer og område.
    igjen = collections.defaultdict(list)
    for i in borte + [e['id'] for e in endret if e['f'].get('ut') == [0, 1]]: igjen[G0[i]['nr'], G0[i]['o']].append(i)
    etter = {}
    for i in nye:
        k = igjen.get((N[i]['nr'], N[i]['o']), [])
        if len(k) == 1: etter.setdefault(k[0], []).append(i)
    etter = [[fra, til[0]] for fra, til in etter.items() if len(til) == 1]
    print(f'{len(M)} merker i registeret, {len(gml)} i appen. Nye {len(nye)}, endret {len(endret)}, fjernet {len(borte)}, registrert på nytt {len(etter)}.')
    print('Endrede felt:', dict(collections.Counter(k for e in endret for k in e['f'])))
    # --- uvanlig store avvik publiseres aldri uten at noen har sett på dem ---
    n = len(gml); grense = [('fjernet', len(borte), max(20, n * .01)), ('nye', len(nye), max(60, n * .03)), ('endret', len(endret), max(80, n * .04)), ('endret tegning', sum('p' in e['f'] for e in endret), max(20, n * .01))]
    over = [f'{k}: {v} (grense {int(g)})' for k, v, g in grense if v > g]
    if over and not a.godkjent: raise Stopp('uvanlig store avvik, ' + ', '.join(over) + '. Se gjennom, og kjør med --godkjent hvis det stemmer.')
    if a.prov: return 10 if nye or endret or borte else 0
    skriv = {'sjekket.json': json.dumps({'dato': dato})}
    bruk = collections.Counter((i + 1, v) for r in ny for i, v in enumerate(r['s']) if v)
    sn0 = {(x['p'], x['k']) for x in les('snitt.json')}
    if nye or endret or borte:
        v = E['versjon'] + 1
        for i in nye: arkiv.pop(i, None)
        for i in borte: arkiv[i] = {**G0[i], 'borte': dato}
        E = {'versjon': v, 'dato': dato, 'logg': E['logg'] + [{'v': v, 'dato': dato, 'nye': nye, 'endret': endret, 'borte': borte, 'etter': etter}], 'arkiv': sorted(arkiv.values(), key=lambda m: m['id'])}
        sn = [{'p': x['posisjon'], 'k': x['bokstavkombinasjon'], 'n': bruk[x['posisjon'], x['bokstavkombinasjon']], 'f': form(x['bilde'], x['posisjon'])} for x in S if bruk[x['posisjon'], x['bokstavkombinasjon']]]
        if len({(x['p'], x['k']) for x in sn}) < len(sn0) * .9: raise Stopp('mange snittformer mangler')
        sn.sort(key=lambda x: (x['p'], -x['n']))
        skriv |= {'merker.json': rader(ny), 'snitt.json': json.dumps(sn, separators=(',', ':')), 'endringer.json': json.dumps(E, ensure_ascii=False, separators=(',', ':')), 'verktoy/bildesummer.json': json.dumps({str(i): H[i] for i in sorted(H)}, indent=0)}
    for f, t in skriv.items(): open(os.path.join(ROT, f), 'w').write(t)
    if len(skriv) > 1: sett_versjon(); return 10
    return 0

if __name__ == '__main__':
    p = argparse.ArgumentParser(); p.add_argument('--kilde'); p.add_argument('--dato'); p.add_argument('--prov', action='store_true'); p.add_argument('--godkjent', action='store_true')
    p.add_argument('--ogsa', help='app-mappen i repoet finnreinmerke, som skal få de samme dataene')
    a = p.parse_args()
    try:
        k = kjor(a)
        if a.ogsa and not a.prov: kopier(a.ogsa)
    except Exception as x: print('STOPPET, ingenting er skrevet:', type(x).__name__, x); k = 2
    sys.exit(k)
