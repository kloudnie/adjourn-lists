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


def checkout(d, ref):
    # Both steps need the network: the fetch, and the checkout, which
    # downloads the files themselves (--filter=blob:none).
    git('fetch', '-q', '--depth', '1', '--filter=blob:none', 'origin', ref, cwd=d)
    git('checkout', '-q', '--detach', 'FETCH_HEAD', cwd=d)


def has_checkout(d):
    return subprocess.run(['git', 'rev-parse', '--verify', '-q', 'HEAD'], cwd=d,
                          capture_output=True).returncode == 0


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
            checkout(d, 'HEAD' if latest else s['commit'])
        except subprocess.CalledProcessError:
            if not latest:
                raise
            # Carry on with the last good copy of this list: the one already
            # here (kept between runs by the job's cache), or else its last
            # recorded commit.
            if has_checkout(d):
                print('::warning::%s: the latest copy could not be fetched, so the copy from the last run is used'
                      % name, flush=True)
            else:
                print('::warning::%s: the latest copy could not be fetched, so the last good one (%s) is used'
                      % (name, s['commit'][:12]), flush=True)
                checkout(d, s['commit'])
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


# domains##selector and domains#@#selector, without AdGuard's [$...] modifiers.
HIDE = re.compile(r'^([^#\[\]$]*)##(.+)$')
UNHIDE = re.compile(r'^([^#\[\]$]*)#@#(.+)$')


def hiding_exceptions(lines):
    """Map each selector in a #@# line to the domains it's allowed on, or None for everywhere."""
    out = {}
    for line in lines:
        m = UNHIDE.match(line)
        if not m:
            continue
        domains, selector = m.groups()
        if not domains:
            out[selector] = None
        elif out.get(selector, ()) is not None:
            out.setdefault(selector, set()).update(d for d in domains.split(',') if d and d[0] != '~')
    return out


def apply_hiding_exceptions(lines, exceptions):
    """Write the #@# exceptions into the ## lines they cancel, and return those lines and the selectors used.

    The converter turns a#@#.x into a rule that hides .x on every site but a,
    the opposite of what it means, so #@# lines must never reach it.
    """
    out, used = [], set()
    covered = lambda d, allowed: any(d == a or d.endswith('.' + a) for a in allowed)
    for line in lines:
        m = HIDE.match(line)
        if not m or m.group(2) not in exceptions:
            out.append(line)
            continue
        domains, selector = m.groups()
        allowed = exceptions[selector]
        used.add(selector)
        if allowed is None:
            continue
        hidden_on = [d for d in domains.split(',') if d]
        only = [d for d in hidden_on if d[0] != '~']
        if only:
            # Hidden on some sites only: drop the allowed ones. A site that's
            # only partly allowed (a.com##.x, b.a.com#@#.x) can't be written in
            # Safari's rules, so it stays hidden there.
            keep = [d for d in only if not covered(d, allowed)]
            if not keep:
                continue
            hidden_on = keep + [d for d in hidden_on if d[0] == '~']
        else:
            hidden_on += ['~' + a for a in sorted(allowed) if '~' + a not in hidden_on]
        out.append(','.join(hidden_on) + '##' + selector)
    return out, used


_converter_built = False


def convert(lines):
    """Returns the Safari rules, and the filter lines the converter could use."""
    global _converter_built
    if not _converter_built:
        # Quick when nothing changed, and picks up any change to the converter.
        subprocess.run(['cargo', 'build', '--release', '--locked', '-q'], cwd=os.path.join(HERE, 'convert'), check=True)
        _converter_built = True
    exe = os.path.join(HERE, 'convert/target/release/conv')
    p = subprocess.run([exe], input='\n'.join(lines), capture_output=True, text=True, check=True)
    out = json.loads(p.stdout)
    return out['rules'], set(out['used'])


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
    # Hiding exceptions (#@#) are written into the hiding rules instead; see apply_hiding_exceptions.
    ours = exceptions()
    bad = [l for l in ours if '#@#' in l and not UNHIDE.match(l)]
    if bad:
        sys.exit('exceptions.txt: Safari can\'t do %s. Write it another way.' % bad[0])
    allow = unique([l for rules in lists for l in rules + ours if l.startswith('@@')])
    unhide = hiding_exceptions([l for rules in lists for l in rules + ours if '#@#' in l])
    ours_unhide = set(UNHIDE.match(l).group(2) for l in ours if '#@#' in l)
    unhidden = set()
    report = []
    for n, rules in enumerate(lists, 1):
        own, touched = apply_hiding_exceptions([l for l in rules if not is_allow(l)], unhide)
        unhidden |= touched
        converted, used = convert(unique(own + allow))
        # The converter drops what Safari can't do without saying so. Our own
        # exceptions must not vanish quietly.
        dropped = [l for l in ours if l.startswith('@@') and l not in used]
        if dropped:
            sys.exit('exceptions.txt: Safari can\'t do %s. Write it another way.' % dropped[0])
        packed = pack(converted)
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
    unused = sorted(ours_unhide - unhidden)
    if unused:
        sys.exit('exceptions.txt: no list hides %s, so its #@# line does nothing.' % unused[0])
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
             for d in json.load(open(os.path.join(HERE, 'sources.json')))]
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
