"""Scorecard: run check.py on drawings where the right answer is known, score it, compare with the saved baseline.

    python tests/scorecard.py            quick sets (files in tests/fixtures, about a minute)
    python tests/scorecard.py --full     also the full Seattle set (downloads ~48 MB from seattle.gov once)
    python tests/scorecard.py --accept   save today's results as the new baseline (only after a person agreed with them)
    python tests/scorecard.py --only NAME

Exit 0 = every markup got the same answer as the baseline. Exit 1 = a crash, a false "done", or any answer that changed.
Sets are listed in sets.json. A private tests/local_sets.json (git-ignored) can add sets that may not be republished.
"""
import sys, os, json, subprocess, tempfile, hashlib, shutil, time, urllib.request, platform
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
CACHE = os.path.join(HERE, '.cache')
WORKERS = min(4, os.cpu_count() or 2)

def load(name):
    f = os.path.join(HERE, name)
    return json.load(open(f, encoding='utf-8')) if os.path.exists(f) else {}

def fetch(spec):
    """a file path, or {url, sha256}: returns (path, problem)"""
    if isinstance(spec, str):
        p = spec if os.path.isabs(spec) else os.path.join(HERE, spec)
        return p, None if os.path.exists(p) else f'file missing: {spec}'
    p = os.path.join(CACHE, spec['sha256'][:12] + '.pdf')
    if not os.path.exists(p):
        os.makedirs(CACHE, exist_ok=True)
        try:
            req = urllib.request.Request(spec['url'], headers={'User-Agent': 'Mozilla/5.0'})
            data = urllib.request.urlopen(req, timeout=120).read()
        except Exception as e:
            return p, f'download failed ({e}): {spec["url"]}'
        if hashlib.sha256(data).hexdigest() != spec['sha256']:
            return p, f'the file at {spec["url"]} is no longer the one the baseline was made from'
        open(p, 'wb').write(data)
    return p, None

def run_one(markup, revised, as_revised, first_page):
    """one check.py run in its own process and temp folder -> {key: [status, note check]}"""
    tmp = tempfile.mkdtemp(prefix='redline-score-')
    try:
        out = os.path.join(tmp, 'out')
        env = dict(os.environ, TEMP=tmp, TMP=tmp, TMPDIR=tmp, PYTHONIOENCODING='utf-8')      # own temp: OCR scratch files must not collide
        cmd = [sys.executable, os.path.join(ROOT, 'check.py'), markup, revised, out] + (['--as-revised'] if as_revised else [])
        p = subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=1500)
        if p.returncode:
            raise RuntimeError('check.py crashed: ' + (p.stderr.strip().splitlines() or ['no message'])[-1])
        for f in ('dashboard.html', 'report.html', 'backcheck-log.csv', 'backcheck-log.pdf'):
            if not os.path.exists(os.path.join(out, f)) or not os.path.getsize(os.path.join(out, f)):
                raise RuntimeError(f'{f} was not written')
        res = {}
        for r in json.load(open(os.path.join(out, 'result.json'), encoding='utf-8')):
            tag = r.get('tag')
            if tag:
                page, rest = tag[1:].split('_', 1); key = f'p{int(page) + first_page}_{rest}'
            else:
                key = f'{r["sheet"]}_not-found'
            if key in res: raise RuntimeError(f'two results for {key}')
            res[key] = [r['status'], r.get('note_check') or '']
        return res
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

def judge(truth, status, note):
    """truth: done = already carried out; none = not carried out; right / wrong = edited as asked / edited but not as asked"""
    if truth == 'done':
        return 'right' if status == 'EDIT MATCHES' else 'wrong' if status == 'NO EDIT FOUND' else 'to check'
    if truth == 'none':
        return 'FALSE DONE' if status == 'EDIT MATCHES' or note == 'likely right' else 'right' if status.startswith('NO EDIT') else 'to check'
    if truth == 'wrong' and (status == 'EDIT MATCHES' or note == 'likely right'): return 'FALSE DONE'
    if status.startswith('NO EDIT'): return 'wrong'
    return 'right' if note == 'likely ' + truth else 'to check'

def split_pdf(path, parts, folder):
    import pymupdf as fz
    n = len(fz.open(path)); step = -(-n // parts); res = []
    for a in range(0, n, step):
        c = fz.open(path); c.select(list(range(a, min(n, a + step))))      # not insert_pdf: it drops hidden-layer words and changes answers
        f = os.path.join(folder, f'part{a}.pdf'); c.save(f); res.append((f, a))
    return res

def versions():
    from importlib.metadata import version
    v = [f'Python {platform.python_version()}'] + [f'{m} {version(m)}' for m in ('pymupdf', 'pillow', 'numpy')]
    tess = 'C:/Program Files/Tesseract-OCR/tesseract.exe'
    tess = tess if os.path.exists(tess) else shutil.which('tesseract')
    if tess:
        o = subprocess.run([tess, '--version'], capture_output=True, text=True)
        v.append((o.stdout or o.stderr).splitlines()[0])
    else: v.append('Tesseract NOT INSTALLED (results will differ)')
    return ', '.join(v)

def main():
    a = sys.argv[1:]
    if '--only' in a and a.index('--only') + 1 == len(a): sys.exit('--only needs a set name')
    only = a[a.index('--only') + 1] if '--only' in a else None
    public, local = load('sets.json'), load('local_sets.json')
    sets = {k: s for k, s in {**public, **local}.items() if (k == only if only else '--full' in a or not s.get('full'))}
    if not sets: sys.exit('no such set')
    base = {**load('baseline.json'), **load('local_baseline.json')}
    work = tempfile.mkdtemp(prefix='redline-split-'); t0 = time.time()
    got, problems, skipped, jobs = {}, {}, {}, []
    with ThreadPoolExecutor(WORKERS) as ex:
        for name, s in sets.items():
            (mk, e1), (rv, e2) = fetch(s['markup']), fetch(s['revised'])
            if e1 or e2:
                (skipped if s.get('full') else problems)[name] = e1 or e2; continue
            parts = [(mk, 0)]
            if s.get('split'):
                d = os.path.join(work, name); os.makedirs(d); parts = split_pdf(mk, WORKERS, d)
            jobs += [(name, ex.submit(run_one, f, rv, s.get('as_revised'), off)) for f, off in parts]
        for name, j in jobs:
            try: got.setdefault(name, {}).update(j.result())
            except Exception as e: problems[name] = str(e)
    shutil.rmtree(work, ignore_errors=True)

    lines = ['# Redline Check scorecard', '', versions(), '',
             '| Set | Right | Left for a person | Wrong | False "done" | Changed since baseline |', '|---|---|---|---|---|---|']
    diffs, false_done, summary = [], 0, {}
    for name, s in sets.items():
        if name in skipped: lines.append(f'| {name} | SKIPPED | | | | |'); continue
        if name in problems: lines.append(f'| {name} | **FAILED** | | | | |'); continue
        res, b, t = got[name], base.get(name), s['truth']
        c = Counter()
        for k, (st, note) in res.items():
            truth = t if isinstance(t, str) else t.get(k)
            v = judge(truth, st, note) if truth else 'wrong'                     # a markup the answer key does not have
            c[v] += 1
            if v == 'FALSE DONE': false_done += 1; diffs.append(f'- **FALSE DONE** {name} {k}: {st} {note}')
        if not isinstance(t, str):
            for k in t.keys() - res.keys(): c['wrong'] += 1
        changed = [] if b is None else [k for k in sorted(b.keys() | res.keys()) if b.get(k) != res.get(k)]
        if b is None: diffs.append(f'- {name}: no baseline saved yet')
        for k in changed:
            f = lambda x: ' / '.join(filter(None, x)) if x else '(no markup found)'
            diffs.append(f'- {name} {k}: {f(b.get(k))} -> {f(res.get(k))}')
        n = sum(c.values())
        summary[name] = dict(total=n, right=c['right'], to_check=c['to check'], wrong=c['wrong'], false_done=c['FALSE DONE'])
        lines.append(f'| {name} | {c["right"]} of {n} | {c["to check"]} | {c["wrong"]} | {c["FALSE DONE"]} | {"no baseline" if b is None else len(changed)} |')
    if problems: lines += ['', '## Failed'] + [f'- {k}: {v}' for k, v in problems.items()]
    if skipped: lines += ['', '## Skipped (NOT tested)'] + [f'- {k}: {v}' for k, v in skipped.items()]
    if diffs: lines += ['', '## Answers that changed or are wrong'] + diffs
    accept = '--accept' in a
    if accept:
        if problems or false_done: lines += ['', 'Baseline NOT saved: fix the failures above first.']; accept = False
        else:
            for f, group in (('baseline.json', public), ('local_baseline.json', local)):
                new = {**load(f), **{k: v for k, v in got.items() if k in group}}
                if new: json.dump(new, open(os.path.join(HERE, f), 'w', encoding='utf-8', newline='\n'), indent=1, sort_keys=True)
            lines += ['', 'Baseline saved.']
    ok = not problems and not false_done and (accept or not diffs)
    lines += ['', f'**{"PASS" if ok else "FAIL"}** in {time.time() - t0:.0f} s']
    text = '\n'.join(lines) + '\n'
    open(os.path.join(HERE, 'scorecard.md'), 'w', encoding='utf-8', newline='\n').write(text)
    json.dump(dict(ok=ok, versions=versions(), sets=summary, problems=problems, skipped=skipped), open(os.path.join(HERE, 'scorecard.json'), 'w'), indent=1)
    sys.stdout.reconfigure(encoding='utf-8'); print(text)
    sys.exit(0 if ok else 1)

if __name__ == '__main__': main()
