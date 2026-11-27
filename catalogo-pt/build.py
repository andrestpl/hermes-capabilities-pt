#!/usr/bin/env python3
"""Catalogo PT updater: rebuilds the data the "Plugins e Skills PT" desktop page reads.

Idempotent and resumable. Only new/changed entries are translated or downloaded.
  python3 build.py [--budget SECONDS] [--skills-extra N]
Writes to  ~/Library/Application Support/Hermes/data/catalogo-pt/  (the plugin's data folder).
Work files (translation cache, image cache) live in ~/.hermes/catalogo-pt/work/.
"""
import argparse, concurrent.futures as cf, hashlib, json, os, re, subprocess, sys, time, urllib.parse, urllib.request

HOME = os.path.expanduser('~')
ROOT = f'{HOME}/.hermes/catalogo-pt'
WORK = f'{ROOT}/work'
OUT = f'{HOME}/Library/Application Support/Hermes/plugin-files/data/catalogo-pt'
IMG = f'{OUT}/img'
API = 'https://nousresearch.github.io/hermes-agent/docs/api'
UA = {'User-Agent': 'Mozilla/5.0'}
os.makedirs(WORK, exist_ok=True); os.makedirs(IMG, exist_ok=True)

ap = argparse.ArgumentParser()
ap.add_argument('--budget', type=int, default=1500)
ap.add_argument('--skills-extra', type=int, default=0, help='also translate N more skills from big registries')
args = ap.parse_args()
T0 = time.time()
left = lambda: args.budget - (time.time() - T0)


def jload(p, default):
    try:
        return json.load(open(p))
    except Exception:
        return default


def jsave(p, obj):
    tmp = p + '.tmp'
    json.dump(obj, open(tmp, 'w'), ensure_ascii=False, separators=(',', ':'))
    os.replace(tmp, p)


def fetch(url, timeout=60):
    return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout).read()


# ---------- translation ----------
TRC_P = f'{WORK}/tr_cache.json'          # key -> {h: md5(src), t: pt}
TRC = jload(TRC_P, {})


def _tr_one(t):
    for k in range(4):
        try:
            u = 'https://clients5.google.com/translate_a/t?client=dict-chrome-ex&sl=en&tl=pt&q=' + urllib.parse.quote(t)
            r = json.loads(fetch(u, 20))
            return r[0] if isinstance(r[0], str) else r[0][0]
        except Exception:
            time.sleep(2 * (k + 1))
    return ''


def chunks(t, m=1000):
    out, cur = [], ''
    for s in re.split(r'(?<=[.!?;])\s+', t):
        if len(cur) + len(s) + 1 > m and cur:
            out.append(cur); cur = s
        else:
            cur = (cur + ' ' + s).strip()
    return out + ([cur] if cur else [])


def cap(t, n):
    t = (t or '').replace('\n', ' ').strip()
    if len(t) <= n:
        return t
    c = t[:n]; i = max(c.rfind('. '), c.rfind('; '))
    return c[:i + 1] if i > n * .5 else c


def translate(key, text, limit):
    """Cached, chunked. Returns '' only when untranslated (rate limit / budget)."""
    text = cap(text, limit)
    if not text:
        return ''
    h = hashlib.md5(text.encode()).hexdigest()
    hit = TRC.get(key)
    if hit and hit['h'] == h:
        return hit['t']
    if left() < 20:
        return hit['t'] if hit else ''
    parts = []
    for c in chunks(text):
        o = _tr_one(c)
        if not o:
            return hit['t'] if hit else ''
        parts.append(o)
    TRC[key] = {'h': h, 't': ' '.join(parts)}
    return TRC[key]['t']


def run_parallel(fn, items, workers=8):
    with cf.ThreadPoolExecutor(workers) as ex:
        list(ex.map(fn, items))


# ---------- images ----------
def img_name(url):
    return hashlib.md5(url.encode()).hexdigest()


def get_img(url, width, q):
    h = img_name(url); p = f'{IMG}/{h}.jpg'
    if os.path.exists(p):
        return h
    cached = f'{WORK}/img_{width}/{h}.jpg'
    os.makedirs(os.path.dirname(cached), exist_ok=True)
    if os.path.exists(cached):
        subprocess.run(['cp', cached, p]); return h
    if left() < 15:
        return ''
    raw = p + '.raw'
    try:
        b = fetch(url, 20)
        if len(b) < 3000 or len(b) > 9_000_000:
            return ''
        open(raw, 'wb').write(b)
        subprocess.run(['sips', '-s', 'format', 'jpeg', '-s', 'formatOptions', str(q), '--resampleWidth', str(width), raw, '--out', p],
                       capture_output=True, timeout=40)
        os.remove(raw)
        return h if os.path.exists(p) else ''
    except Exception:
        if os.path.exists(raw):
            os.remove(raw)
        return ''


def readme_images(x):
    url = x.get('readmeUrl') or ''
    if not url:
        return []
    try:
        t = fetch(url, 15).decode('utf8', 'ignore')
    except Exception:
        return []
    base = url.rsplit('/', 1)[0] + '/'
    out = []
    for u in re.findall(r'!\[[^\]]*\]\(([^)\s]+)', t) + re.findall(r'<img[^>]+src="([^"]+)"', t):
        if re.search(r'badge|shields\.io|\.svg(\?|$)|travis|codecov|workflows|avatar|logo|icon', u, re.I):
            continue
        if not u.startswith('http'):
            u = urllib.parse.urljoin(base, u)
        if u not in out:
            out.append(u)
    return out[:3]


# ---------- PLUGINS ----------
def build_plugins():
    try:
        feed = json.loads(fetch(f'{API}/plugins.json', 90))
        jsave(f'{WORK}/plugins_feed.json', feed)
    except Exception as e:
        print('plugins feed offline, using last copy:', e); feed = jload(f'{WORK}/plugins_feed.json', [])
    cur = jload(f'{ROOT}/curated_pt.json', {})
    # seed caches migrated from the first manual build
    seed = jload(f'{WORK}/plugin_full_pt.json', {})
    for n, t in seed.items():
        TRC.setdefault('p:' + n, {'h': '', 't': t})
    rd_p = f'{WORK}/readme_imgs.json'; rd = jload(rd_p, {})

    def tr(x):
        n = x['name']; d = x.get('description') or ''
        hit = TRC.get('p:' + n)
        if hit and (hit['h'] == '' or hit['h'] == hashlib.md5(cap(d, 1600).encode()).hexdigest()):
            if hit['h'] == '':
                TRC['p:' + n] = {'h': hashlib.md5(cap(d, 1600).encode()).hexdigest(), 't': hit['t']}  # accept seed once
            return
        translate('p:' + n, d, 1600)
    run_parallel(tr, [x for x in feed], 8)

    # screenshots from README for entries that publish none
    need = [x for x in feed if not x.get('screenshots') and x['name'] not in rd and x.get('readmeUrl')]
    def rdf(x):
        if left() > 30:
            rd[x['name']] = readme_images(x)
    run_parallel(rdf, need, 12)
    jsave(rd_p, rd)

    # images
    jobs = []
    for x in feed:
        if x.get('image'): jobs.append((x['image'], 340, 40))
        ban = os.path.basename(urllib.parse.urlparse(x.get('image') or '').path).lower()
        shots = (x.get('screenshots') or []) or [u for u in rd.get(x['name'], []) if os.path.basename(urllib.parse.urlparse(u).path).lower() != ban]
        for s in shots[:3]: jobs.append((s, 600, 50))
    run_parallel(lambda j: get_img(*j), jobs, 12)

    rows = []
    for x in feed:
        n = x['name']; cp = x.get('capabilities') or {}
        shots = list(x.get('screenshots') or []); src = 'cat'
        if not shots:
            ban = os.path.basename(urllib.parse.urlparse(x.get('image') or '').path).lower()
            shots = [u for u in rd.get(n, []) if os.path.basename(urllib.parse.urlparse(u).path).lower() != ban]  # the banner again is not a screenshot
            src = 'readme'
        sc = [h for h in (img_name(s) for s in shots[:3]) if os.path.exists(f'{IMG}/{h}.jpg')]
        b = img_name(x['image']) if x.get('image') and os.path.exists(f"{IMG}/{img_name(x['image'])}.jpg") else ''
        rows.append({
            'n': n, 't': x.get('title') or n, 'k': x.get('tier') or 'community', 'c': x.get('category') or 'general',
            'm': x.get('maintainer') or '', 'v': x.get('version') or '', 's': x.get('stars') or 0,
            'a': x.get('addedAt') or '', 'u': x.get('updatedAt') or '',
            'p': cur.get(n, ''), 'f': (TRC.get('p:' + n) or {}).get('t', ''),
            'tl': (cp.get('providesTools') or cp.get('provides_tools') or [])[:40],
            'hk': (cp.get('providesHooks') or cp.get('provides_hooks') or [])[:20],
            'env': (cp.get('requiresEnv') or cp.get('requires_env') or [])[:12],
            'pl': x.get('platforms') or [], 'rp': x.get('repo') or '', 'sd': x.get('subdir') or '', 'sh': x.get('sha') or '',
            'du': x.get('docsUrl') or x.get('docs_url') or x.get('repo') or '', 'b': b, 'sc': sc, 'ss': src if sc else '',
            'ft': x.get('featured') or 0,
        })
    return rows


# ---------- SKILLS ----------
BIG = {'ClawHub', 'skills.sh'}
CATPT = {'apple': 'Apple', 'autonomous-ai-agents': 'Agentes autônomos', 'creative': 'Criativo', 'productivity': 'Produtividade',
         'software-development': 'Desenvolvimento', 'research': 'Pesquisa', 'security': 'Segurança', 'science': 'Ciência',
         'blockchain': 'Blockchain', 'data-science': 'Ciência de dados', 'media': 'Mídia', 'domain': 'Domínios', 'other': 'Outros',
         'email': 'E-mail', 'devops': 'DevOps', 'note-taking': 'Notas', 'social-media': 'Redes sociais', 'web': 'Web', 'github': 'GitHub'}


def build_skills():
    try:
        feed = json.loads(fetch(f'{API}/skills.json', 300)); jsave(f'{WORK}/skills_feed_small.json', [s for s in feed if s.get('source') not in BIG])
    except Exception as e:
        print('skills feed offline:', e); feed = jload(f'{WORK}/skills_feed_small.json', [])
    small = [s for s in feed if s.get('source') not in BIG]
    big = [s for s in feed if s.get('source') in BIG]
    ex_p = f'{WORK}/skills_extra.json'; ex = set(jload(ex_p, []))
    ident = lambda s: f"{s.get('source')}|{s['name']}"
    if args.skills_extra:
        ex |= {ident(s) for s in [s for s in big if ident(s) not in ex][:args.skills_extra]}
        jsave(ex_p, sorted(ex))
    seen, pick = set(), []
    for s in small + [s for s in big if ident(s) in ex]:
        if ident(s) not in seen:
            seen.add(ident(s)); pick.append(s)
    key = lambda s: ('s:' + s['name']) if s.get('source') not in BIG else ('s:' + ident(s))
    keyo = lambda s: ('so:' + s['name']) if s.get('source') not in BIG else ('so:' + ident(s))
    def tr(s):
        translate(key(s), s.get('description') or '', 300)
        translate(keyo(s), s.get('overview') or '', 500)
    run_parallel(tr, pick, 8)
    rows = []
    for s in pick:
        n = s['name']
        rows.append({'n': n, 'd': (TRC.get(key(s)) or {}).get('t', ''), 'o': (TRC.get(keyo(s)) or {}).get('t', ''),
                     'c': s.get('category') or 'other', 'cl': CATPT.get(s.get('category') or 'other', s.get('categoryLabel') or ''),
                     'src': s.get('source') or '', 'tg': (s.get('tags') or [])[:8], 'pl': s.get('platforms') or [],
                     'au': s.get('author') or '', 'v': s.get('version') or '', 'ic': s.get('installIdentifier') or '',
                     'cmd': s.get('installCmd') or '', 'env': (s.get('envVars') or [])[:10], 'co': (s.get('commands') or [])[:10]})
    return rows, {'total': len(feed), 'big': len(big), 'shown': len(rows)}


# ---------- CONNECTORS + TOOLSETS (need the Hermes python) ----------
def build_local():
    code = r'''
import sys, json; sys.path.insert(0, %r)
out = {}
try:
    import toolsets
    out['toolsets'] = [{'name': n, 'description': i['description'], 'tools': i['resolved_tools']}
                       for n in sorted(toolsets.get_all_toolsets()) if (i := toolsets.get_toolset_info(n))]
except Exception as e:
    out['toolsets_err'] = str(e)
try:
    from hermes_cli import mcp_catalog as m
    out['connectors'] = [{'name': e.name, 'description': getattr(e, 'description', '') or '',
                          'requires': [str(k) for k in (getattr(e, 'env_keys', None) or [])], 'slug': getattr(e, 'connector_slug', None)}
                         for e in m.list_catalog()]
except Exception as e:
    out['connectors_err'] = str(e)
print(json.dumps(out))
''' % f'{HOME}/.hermes/hermes-agent'
    pys = [p for p in __import__('glob').glob(f'{HOME}/.hermes/installs/*/environments/*/venv/bin/python')] + [sys.executable]
    for py in pys:
        try:
            r = subprocess.run([py, '-c', code], capture_output=True, text=True, timeout=120)
            if r.returncode == 0 and r.stdout.strip():
                o = json.loads(r.stdout.strip().splitlines()[-1])
                if o.get('toolsets') or o.get('connectors'):
                    jsave(f'{WORK}/local.json', o); break
        except Exception:
            continue
    o = jload(f'{WORK}/local.json', {})
    ts, cn = o.get('toolsets', []), o.get('connectors', [])
    run_parallel(lambda t: translate('t:' + t['name'], t['description'], 400), ts, 6)
    run_parallel(lambda c: translate('c:' + c['name'], c['description'], 500), cn, 6)
    tsr = [{'n': t['name'], 'd': (TRC.get('t:' + t['name']) or {}).get('t', ''), 'tools': t['tools']} for t in ts]
    cnr = [{'n': c['name'], 'd': (TRC.get('c:' + c['name']) or {}).get('t', ''), 'env': c['requires'], 'slug': c['slug']} for c in cn]
    return tsr, cnr


def shard(rows, prefix, limit=3_400_000):
    for f in os.listdir(OUT):
        if f.startswith(prefix + '-') and f.endswith('.json'):
            os.remove(f'{OUT}/{f}')
    cur, size, i, files = [], 2, 0, []
    for r in rows:
        s = len(json.dumps(r, ensure_ascii=False).encode()) + 1
        if size + s > limit and cur:
            jsave(f'{OUT}/{prefix}-{i}.json', cur); files.append(f'{prefix}-{i}.json'); cur, size, i = [], 2, i + 1
        cur.append(r); size += s
    if cur:
        jsave(f'{OUT}/{prefix}-{i}.json', cur); files.append(f'{prefix}-{i}.json')
    return files


def main():
    prev = jload(f'{OUT}/meta.json', {})
    plugins = build_plugins(); jsave(TRC_P, TRC)
    skills, sk_meta = build_skills(); jsave(TRC_P, TRC)
    tools, conns = build_local(); jsave(TRC_P, TRC)
    pf = shard(plugins, 'plugins'); sf = shard(skills, 'skills')
    jsave(f'{OUT}/tools.json', tools); jsave(f'{OUT}/connectors.json', conns)
    untranslated = sum(1 for p in plugins if not p['f'])
    old = {p['n'] for p in jload(f'{WORK}/last_names.json', [])} if os.path.exists(f'{WORK}/last_names.json') else set()
    new = [p['n'] for p in plugins if p['n'] not in old] if old else []
    jsave(f'{WORK}/last_names.json', [{'n': p['n']} for p in plugins])
    meta = {'updated': time.strftime('%Y-%m-%d %H:%M'), 'plugins': len(plugins), 'plugins_files': pf, 'skills_files': sf,
            'skills': sk_meta, 'tools': len(tools), 'connectors': len(conns), 'untranslated_plugins': untranslated,
            'with_shots': sum(1 for p in plugins if p['sc']), 'with_banner': sum(1 for p in plugins if p['b']), 'new_plugins': new[:50]}
    used = {f'{h}.jpg' for p in plugins for h in ([p['b']] if p['b'] else []) + p['sc']}
    for f in os.listdir(IMG):
        if f.endswith('.jpg') and f not in used:
            os.remove(f'{IMG}/{f}')
    jsave(f'{OUT}/meta.json', meta)
    subprocess.run(['cp', f'{ROOT}/shell.html', f'{OUT}/shell.html'])
    print(json.dumps(meta, ensure_ascii=False))


main()
