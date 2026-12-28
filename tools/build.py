#!/usr/bin/env python3
"""Builds Adjourn's four Safari block lists.

  python3 build.py fetch            download the source lists at the commits in sources.json
  python3 build.py fetch --latest   download the newest source lists and record their commits.
                                    If one can't be fetched, its last good commit is used instead.
  python3 build.py build            write ../packed/list1-4.json and ../download/list1-4.json.gz

Needs git and Rust (https://rustup.rs). The converter in convert/ is built on first use.
Read ../README.md before changing which list goes where: some licences don't allow packing.
"""
import collections, glob, gzip, hashlib, json, os, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, 'sources')
EXCEPTIONS = os.path.join(HERE, 'exceptions.txt')
OUT = os.path.dirname(HERE)
SAFARI_LIMIT, WARN_AT, STOP_AT = 150_000, 145_000, 148_000
SELECTORS_PER_RULE = 250

# AdGuard FiltersRegistry ids whose licence allows packing inside the app. See ../CREDITS.md.
PACKABLE_REGISTRY_IDS = (105, 108, 111, 112, 202, 203, 218, 233, 249, 252, 253, 254)


def git(*args, cwd=None):
    subprocess.run(['git', *args], cwd=cwd, check=True)


def fetch(latest):
    path = os.path.join(HERE, 'sources.json')
    sources = json.load(open(path))
    for name, s in sources.items():
        d = os.path.join(SRC, name)
        if not os.path.isdir(os.path.join(d, '.git')):
            os.makedirs(d, exist_ok=True)
            git('init', '-q', cwd=d)
            git('remote', 'add', 'origin', s['repo'], cwd=d)
        if s.get('only'):
            git('sparse-checkout', 'set', *s['only'], cwd=d)
        try:
            git('fetch', '-q', '--depth', '1', '--filter=blob:none', 'origin', 'HEAD' if latest else s['commit'], cwd=d)
        except subprocess.CalledProcessError:
            if not latest:
                raise
            # Carry on with the last good copy of this list.
            print('::warning::%s: the latest copy could not be fetched, so the last good one (%s) is used'
                  % (name, s['commit'][:12]), flush=True)
            git('fetch', '-q', '--depth', '1', '--filter=blob:none', 'origin', s['commit'], cwd=d)
        git('checkout', '-q', '--detach', 'FETCH_HEAD', cwd=d)
        s['commit'] = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=d, text=True).strip()
        print(name, s['commit'][:12], flush=True)
    json.dump(sources, open(path, 'w'), indent=2)


def src(*p):
    return os.path.join(SRC, *p)


def template(name):
    """Expand an EasyList .template file into its rules."""
    out = []
    for line in open(src('easylist', name + '.template'), encoding='utf8'):
        m = re.match(r'%include [\w-]+:(.+?)%', line.strip())
        if m:
            if 'template_header' not in m.group(1):
                out += [x.rstrip('\n') for x in open(src('easylist', m.group(1)), encoding='utf8')]
        elif not line.startswith('['):
            out.append(line.rstrip('\n'))
    return [l for l in out if l.strip() and not l.startswith('!')]


def files(pattern):
    paths = sorted(glob.glob(src(pattern)))
    assert paths, 'no files match ' + pattern
    return [l.rstrip('\n') for p in paths for l in open(p, encoding='utf8', errors='ignore')
            if l.strip() and l[0] not in '![%']


def registry(i):
    return [l.rstrip('\n') for l in open(src('filtersregistry/platforms/ios/filters/%d.txt' % i), encoding='utf8')
            if l.strip() and l[0] != '!']


def registry_language_ids():
    meta = json.load(open(src('filtersregistry/platforms/ios/filters.json')))
    group = {g['groupId']: g['groupName'].lower() for g in meta['groups']}
    return [f['filterId'] for f in meta['filters'] if f.get('languages') and group[f['groupId']].startswith('language')
            and os.path.exists(src('filtersregistry/platforms/ios/filters/%d.txt' % f['filterId']))]


def exceptions():
    """Our own allow rules, for when a list breaks a site. They go in all four files."""
    if not os.path.exists(EXCEPTIONS):
        return []
    lines = [l.strip() for l in open(EXCEPTIONS, encoding='utf8')]
    lines = [l for l in lines if l and not l.startswith('!')]
    bad = [l for l in lines if not is_allow(l)]
    if bad:
        sys.exit('exceptions.txt may only hold allow rules (@@ or #@#), not: %s' % bad[0])
    return lines


def unique(lines):
    return list(dict.fromkeys(lines))


def is_allow(line):
    return line.startswith('@@') or '#@#' in line


def convert(lines):
    exe = os.path.join(HERE, 'convert/target/release/conv')
    if not os.path.exists(exe):
        subprocess.run(['cargo', 'build', '--release', '--locked'], cwd=os.path.join(HERE, 'convert'), check=True)
    p = subprocess.run([exe], input='\n'.join(lines), capture_output=True, text=True, check=True)
    return json.loads(p.stdout)['rules']


def pack(rules):
    """Join hiding rules so each Safari rule carries up to 250 selectors. Allow rules must stay last."""
    everywhere, by_domain, other, block, allow = [], collections.OrderedDict(), [], [], []
    for r in rules:
        a, t = r['action'], r['trigger']
        for k in ('if-domain', 'unless-domain', 'resource-type', 'load-type'):
            if t.get(k):
                t[k] = sorted(t[k])  # the converter's order varies from run to run
        if a['type'] == 'css-display-none':
            if t.get('if-domain') and len(t['if-domain']) == 1 and not t.get('unless-domain'):
                by_domain.setdefault(t['if-domain'][0], []).append(a['selector'])
            elif not t.get('if-domain') and not t.get('unless-domain'):
                everywhere.append(a['selector'])
            else:
                other.append(r)
        elif a['type'].startswith('ignore'):
            allow.append(r)
        else:
            block.append(r)
    chunk = lambda l: [l[i:i + SELECTORS_PER_RULE] for i in range(0, len(l), SELECTORS_PER_RULE)]
    hide = lambda sel, trigger: {'action': {'type': 'css-display-none', 'selector': ', '.join(sel)}, 'trigger': trigger}
    css = [hide(c, {'url-filter': '.*'}) for c in chunk(everywhere)]
    css += [hide(c, {'url-filter': '.*', 'if-domain': [d]}) for d, s in by_domain.items() for c in chunk(s)]
    return css + other + block + allow


def build_set(name, lists, write):
    # Safari keeps each blocker separate, so every file has to carry the allow rules from all four.
    allow = unique([l for rules in lists for l in rules if is_allow(l)] + exceptions())
    report = []
    for n, rules in enumerate(lists, 1):
        packed = pack(convert(unique([l for l in rules if not is_allow(l)] + allow)))
        data = json.dumps(packed, separators=(',', ':')).encode()
        if len(packed) > STOP_AT:
            sys.exit('%s list%d has %d rules, over the %d stop line' % (name, n, len(packed), STOP_AT))
        if len(packed) > WARN_AT:
            print('::warning::%s list%d has %d rules, close to the Safari limit of %d'
                  % (name, n, len(packed), SAFARI_LIMIT), flush=True)
        write(n, data)
        report.append({'file': 'list%d.json' % n, 'rules': len(packed), 'bytes': len(data),
                       'sha256': hashlib.sha256(data).hexdigest()})
        print(name, 'list%d' % n, len(packed), 'rules', round(len(data) / 1e6, 1), 'MB', flush=True)
    return report


def build():
    ads, trackers, cookies = template('easylist'), template('easyprivacy'), template('easylist-cookie')
    packable = [files(p) for p in (
        'easylistgermany/easylistgermany/*.txt', 'easylistitaly/easylistitaly/*.txt',
        'easylistspanish/easylistspanish/*.txt', 'easylistportuguese/easylistportuguese/*.txt',
        'easylistdutch/easylistdutch/*.txt', 'easylistchina/easylistchina.txt',
        'listefr/liste_fr.txt', 'ruadlist/advblock/*.txt')]
    packable += [registry(i) for i in PACKABLE_REGISTRY_IDS]
    everything = [registry(i) for i in registry_language_ids()]

    for folder in ('packed', 'download'):
        os.makedirs(os.path.join(OUT, folder), exist_ok=True)

    def plain(n, data):
        open(os.path.join(OUT, 'packed', 'list%d.json' % n), 'wb').write(data)

    def zipped(n, data):
        with open(os.path.join(OUT, 'download', 'list%d.json.gz' % n), 'wb') as f:
            with gzip.GzipFile(filename='', mode='wb', fileobj=f, mtime=0) as z:
                z.write(data)

    dates = [subprocess.check_output(['git', 'log', '-1', '--format=%cs'], cwd=src(d), text=True).strip()
             for d in os.listdir(SRC)]
    report = {'built_from': max(dates),
              'packed': build_set('packed', [ads, trackers, cookies, sum(packable, [])], plain),
              'download': build_set('download', [ads, trackers, cookies, sum(everything, [])], zipped)}
    json.dump(report, open(os.path.join(OUT, 'manifest.json'), 'w'), indent=2)


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else ''
    if cmd == 'fetch':
        fetch('--latest' in sys.argv)
    elif cmd == 'build':
        build()
    else:
        sys.exit(__doc__)
