#!/usr/bin/env python3
"""Lays out the list host (adjourn-lists.kayabutler.com) from a finished build.

  python3 publish.py              write ../site from ../download and ../manifest.json
  python3 publish.py --changed    also exit with 0 only if the lists differ from the live ones

The app reads v1/index.json. Each file's name includes its checksum, so a file
never changes once published and can be cached for good. Only the index is
short-lived. Deploying the folder as a whole swaps the index and files together.
"""
import gzip, hashlib, json, os, shutil, sys, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.dirname(HERE)
SITE = os.path.join(OUT, 'site')
LIVE = 'https://adjourn-lists.kayabutler.com/v1/index.json'
FORMAT = 1  # bump only for changes older apps can't read


def build_index():
    manifest = json.load(open(os.path.join(OUT, 'manifest.json')))
    lists = []
    os.makedirs(os.path.join(SITE, 'v1', 'files'))
    for n, entry in enumerate(manifest['download'], 1):
        assert entry['file'] == 'list%d.json' % n, entry
        source = os.path.join(OUT, 'download', 'list%d.json.gz' % n)
        data = gzip.open(source).read()
        # The app checks these again, but don't publish anything that doesn't match.
        assert len(data) == entry['bytes'], 'list%d: size differs from manifest' % n
        assert hashlib.sha256(data).hexdigest() == entry['sha256'], 'list%d: checksum differs from manifest' % n
        path = 'files/list%d-%s.json.gz' % (n, entry['sha256'][:12])
        shutil.copyfile(source, os.path.join(SITE, 'v1', path))
        lists.append({'number': n, 'path': path, 'rules': entry['rules'],
                      'bytes': entry['bytes'], 'sha256': entry['sha256']})
    return {'format': FORMAT, 'built_from': manifest['built_from'], 'lists': lists}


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
                '  Content-Type: application/gzip\n')
    credits = open(os.path.join(OUT, 'CREDITS.md'), encoding='utf8').read()
    with open(os.path.join(SITE, 'CREDITS.md'), 'w', encoding='utf8') as f:
        f.write(credits)
    with open(os.path.join(SITE, 'index.html'), 'w', encoding='utf8') as f:
        f.write('<!doctype html><meta charset="utf-8"><title>Adjourn block lists</title>'
                '<p>Safari block lists for the Adjourn app, built from the lists credited in '
                '<a href="CREDITS.md">CREDITS.md</a>, under the same licences. '
                'Built from the sources of %s.' % index['built_from'])


def set_id(index):
    """The same name the app gives a set: from the four checksums."""
    joined = '\n'.join(e['sha256'].lower() for e in sorted(index['lists'], key=lambda e: e['number']))
    return hashlib.sha256(joined.encode()).hexdigest()[:16]


def live_index():
    try:
        with urllib.request.urlopen(LIVE, timeout=30) as r:
            return json.load(r)
    except Exception as e:  # nothing live yet, or the host is down: publish
        print('No live index (%s)' % e, flush=True)
        return None


def main():
    if os.path.exists(SITE):
        shutil.rmtree(SITE)
    index = build_index()
    write_site(index)
    print('Wrote', SITE, 'set', set_id(index), flush=True)
    if '--changed' in sys.argv:
        live = live_index()
        if live and set_id(live) == set_id(index):
            print('The live lists are the same. Nothing to publish.')
            sys.exit(1)


if __name__ == '__main__':
    main()
