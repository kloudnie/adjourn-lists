#!/usr/bin/env python3
"""Lays out the list host (adjourn-lists.kayabutler.com) from a finished build.

  python3 publish.py              write ../site from ../download, ../filter and ../manifest.json
  python3 publish.py --changed    the same, then exit with 3 if everything matches the live host

Any other non-zero exit is a real failure.

The app reads v1/index.json. Each file's name includes its checksum, so a file
never changes once published and can be cached for good. Only the index is
short-lived. Deploying the folder as a whole swaps the index and files together,
so the files of the live set are carried over too: an app that read the old
index a few minutes ago can still download what it names.

The list for blocking in other apps (from filter.py) goes in v1/filter/:
entries.txt for Adjourn's server and prefilter.plist for the app, at fixed
addresses, with info.json saying which run they came from.
"""
import gzip, hashlib, json, os, shutil, sys, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.dirname(HERE)
SITE = os.path.join(OUT, 'site')
FILTER = os.path.join(OUT, 'filter')
FILTER_FILES = ('entries.txt', 'prefilter.plist')
HOST = 'https://adjourn-lists.kayabutler.com/v1/'
FORMAT = 1  # bump only for changes older apps can't read
UNCHANGED = 3


def get(url):
    request = urllib.request.Request(url, headers={'User-Agent': 'adjourn-lists-publish'})
    with urllib.request.urlopen(request, timeout=60) as r:
        return r.read()


def build_index():
    manifest = json.load(open(os.path.join(OUT, 'manifest.json')))
    lists = []
    for n, entry in enumerate(manifest['download'], 1):
        if entry['file'] != 'list%d.json' % n:
            sys.exit('manifest.json: expected list%d.json, found %s' % (n, entry['file']))
        source = os.path.join(OUT, 'download', 'list%d.json.gz' % n)
        data = gzip.open(source).read()
        # The app checks these again, but don't publish anything that doesn't match.
        if len(data) != entry['bytes'] or hashlib.sha256(data).hexdigest() != entry['sha256']:
            sys.exit('list%d: size or checksum differs from manifest.json' % n)
        path = 'files/list%d-%s.json.gz' % (n, entry['sha256'][:12])
        shutil.copyfile(source, os.path.join(SITE, 'v1', path))
        lists.append({'number': n, 'path': path, 'rules': entry['rules'],
                      'bytes': entry['bytes'], 'sha256': entry['sha256']})
    return {'format': FORMAT, 'built_from': manifest['built_from'], 'lists': lists}


def copy_filter(built_from):
    """Copies the list for other apps into the site, and returns its info.json."""
    info = {'built_from': built_from}
    for name in FILTER_FILES:
        source = os.path.join(FILTER, name)
        if not os.path.exists(source):
            sys.exit('%s is missing. Run tools/filter.py first.' % os.path.relpath(source, OUT))
        data = open(source, 'rb').read()
        shutil.copyfile(source, os.path.join(SITE, 'v1', 'filter', name))
        info[name] = {'bytes': len(data), 'sha256': hashlib.sha256(data).hexdigest()}
    with open(os.path.join(SITE, 'v1', 'filter', 'info.json'), 'w') as f:
        json.dump(info, f, indent=2)
    return info


def carry_over(live):
    """Copies the live set's files into the new site, so they stay available."""
    for entry in live.get('lists', []):
        path = entry.get('path', '')
        if not path.startswith('files/') or '..' in path:
            continue
        target = os.path.join(SITE, 'v1', path)
        if os.path.exists(target):
            continue
        try:
            data = get(HOST + path)
        except Exception as e:
            print('::warning::could not carry over %s (%s)' % (path, e), flush=True)
            continue
        with open(target, 'wb') as f:
            f.write(data)
        print('Carried over', path, flush=True)


def write_site(index):
    with open(os.path.join(SITE, 'v1', 'index.json'), 'w') as f:
        json.dump(index, f, indent=2)
    # Cloudflare Pages reads this file for response headers.
    with open(os.path.join(SITE, '_headers'), 'w') as f:
        f.write('/v1/index.json\n'
                '  Cache-Control: public, max-age=300\n'
                '  Access-Control-Allow-Origin: *\n'
                '/v1/files/*\n'
                '  Cache-Control: public, max-age=31536000, immutable\n'
                '  Content-Type: application/gzip\n'
                '/v1/filter/*\n'
                '  Cache-Control: public, max-age=300\n'
                '/v1/filter/entries.txt\n'
                '  Content-Type: text/plain; charset=utf-8\n'
                '/v1/filter/prefilter.plist\n'
                '  Content-Type: application/octet-stream\n')
    # Without a 404 page, Pages answers a missing file with index.html and status 200.
    with open(os.path.join(SITE, '404.html'), 'w', encoding='utf8') as f:
        f.write('<!doctype html><meta charset="utf-8"><title>Not found</title><p>Not found.')
    shutil.copyfile(os.path.join(OUT, 'CREDITS.md'), os.path.join(SITE, 'CREDITS.md'))
    with open(os.path.join(SITE, 'index.html'), 'w', encoding='utf8') as f:
        f.write('<!doctype html><meta charset="utf-8"><title>Adjourn block lists</title>'
                '<p>Safari block lists for the Adjourn app, built from the lists credited in '
                '<a href="CREDITS.md">CREDITS.md</a>, under the same licences. '
                'The list for blocking in other apps is in v1/filter/. '
                'Built from the sources of %s.' % index['built_from'])


def set_id(index):
    """The same name the app gives a set: from the four checksums."""
    joined = '\n'.join(e['sha256'].lower() for e in sorted(index['lists'], key=lambda e: e['number']))
    return hashlib.sha256(joined.encode()).hexdigest()[:16]


def live_index():
    try:
        live = json.loads(get(HOST + 'index.json'))
        set_id(live)  # make sure it has the expected shape
        return live
    except Exception as e:  # nothing live yet, or unreadable: publish
        print('::warning::no readable live index (%s)' % e, flush=True)
        return None


def same_filter(info):
    """Whether the live list for other apps has the same files."""
    try:
        live = json.loads(get(HOST + 'filter/info.json'))
        return all(live[n]['sha256'] == info[n]['sha256'] for n in FILTER_FILES)
    except Exception as e:  # nothing live yet, or unreadable: publish
        print('::warning::no readable live filter info (%s)' % e, flush=True)
        return False


def main():
    if os.path.exists(SITE):
        shutil.rmtree(SITE)
    os.makedirs(os.path.join(SITE, 'v1', 'files'))
    os.makedirs(os.path.join(SITE, 'v1', 'filter'))
    index = build_index()
    info = copy_filter(index['built_from'])
    live = live_index()
    if live:
        carry_over(live)
    write_site(index)
    print('Wrote', SITE, 'set', set_id(index), flush=True)
    if '--changed' in sys.argv and live and set_id(live) == set_id(index) and same_filter(info):
        print('The live lists are the same. Nothing to publish.')
        sys.exit(UNCHANGED)


if __name__ == '__main__':
    main()
