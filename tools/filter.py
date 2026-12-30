#!/usr/bin/env python3
"""Builds the list for blocking in other apps, from the finished Safari lists.

  python3 filter.py              write ../filter/entries.txt and ../filter/prefilter.plist
  python3 filter.py --self-test  only check the Bloom filter code

Reads the downloaded Safari lists 1 (ads), 2 (trackers) and 4 (other languages)
from ../download, and AdGuard's mobile ads list, which covers the ad networks
apps use. List 3 is cookie banners, which need a page to hide them on.

  entries.txt      the blocked addresses, one per line. Adjourn's server turns
                   it into its lookup database.
  prefilter.plist  a Bloom filter of the same addresses, which the app hands to
                   iOS. An address that misses it loads straight away; a
                   possible match is looked up on the server.

The two must come from the same run, so they're published together.

It exits with 1 if the Bloom filter code is wrong, the list is much smaller
than expected, a known ad or tracker address isn't blocked, or a normal one is.

The Bloom filter code follows Apple's SwiftBloomFilter from the SimpleURLFilter
sample (MIT licence, Copyright 2026 Apple Inc.), so iOS reads it the same way.
The rules for which Safari rules become entries were tested on an iPhone on
29 Dec 2026 (adjourn repo, server/local-test/make-test-data.py).
"""
import gzip, hashlib, json, math, os, plistlib, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.dirname(HERE)
DOWNLOAD = os.path.join(OUT, 'download')
FILTER = os.path.join(OUT, 'filter')
MOBILE = os.path.join(HERE, 'sources', 'filtersregistry', 'platforms', 'ios', 'filters', '11.txt')
LISTS = (1, 2, 4)
TOLERANCE = 0.001  # share of normal addresses that get looked up on the server

# Apple's check of the server looks this one up. The server always adds it too.
APPLE_TEST = 'www.apple.com/url-filter-test'

# The list had about 143,000 entries on 29 Dec 2026. Far fewer means something broke.
FEWEST = 60_000

HEADER = ('# Adjourn: addresses blocked in other apps. Built from the lists in\n'
          '# https://adjourn-lists.kayabutler.com/CREDITS.md, under the same licences.\n')

# Checked against the entries the way iOS looks them up (see blocked()).
AD_OR_TRACKER = [
    'securepubads.g.doubleclick.net/tag/js/gpt.js', 'pagead2.googlesyndication.com/pagead/js/adsbygoogle.js',
    'cdn.taboola.com/libtrc/x/loader.js', 'ib.adnxs.com/ut/v3/prebid.js', 'static.criteo.net/js/ld/publishertag.js',
    'c.amazon-adsystem.com/aax2/apstag.js', 'www.google-analytics.com/analytics.js', 'sb.scorecardresearch.com/beacon.js',
    'googleads.g.doubleclick.net', 'app-measurement.com', 'ads.mopub.com', 'an.facebook.com']
NORMAL = [
    'www.apple.com', 'www.icloud.com', 'www.google.com', 'maps.googleapis.com', 'www.gstatic.com',
    'www.facebook.com', 'graph.facebook.com', 'www.instagram.com', 'web.whatsapp.com', 'api.twitter.com',
    'www.dbs.com.sg', 'www.singpass.gov.sg', 'www.grab.com', 'www.paypal.com', 'js.stripe.com',
    'www.channelnewsasia.com', 'www.straitstimes.com', 'code.jquery.com', 'cdnjs.cloudflare.com',
    'upload.wikimedia.org', 'www.netflix.com', 'open.spotify.com']

MASK = 0xFFFFFFFF


# --- Bloom filter, as in Apple's SwiftBloomFilter ---------------------------

def fnv1a(data):
    h = 0x811C9DC5
    for byte in data:
        h = (0x01000193 * (h ^ byte)) & MASK
    return h


def rotl(x, r):
    return ((x << r) | (x >> (32 - r))) & MASK


def murmur3(data, seed):
    c1, c2 = 0xCC9E2D51, 0x1B873593
    h = seed & MASK
    n = len(data) // 4
    for i in range(n):
        k = int.from_bytes(data[i * 4:i * 4 + 4], 'little')
        k = (k * c1) & MASK
        k = rotl(k, 15)
        k = (k * c2) & MASK
        h ^= k
        h = rotl(h, 13)
        h = (h * 5 + 0xE6546B64) & MASK
    tail = data[n * 4:]
    k = 0
    if len(tail) >= 3:
        k ^= tail[2] << 16
    if len(tail) >= 2:
        k ^= tail[1] << 8
    if len(tail) >= 1:
        k ^= tail[0]
        k = (k * c1) & MASK
        k = rotl(k, 15)
        k = (k * c2) & MASK
        h ^= k
    h ^= len(data)
    h ^= h >> 16
    h = (h * 0x85EBCA6B) & MASK
    h ^= h >> 13
    h = (h * 0xC2B2AE35) & MASK
    h ^= h >> 16
    return h


def positions(item, seed, bit_count, hash_count):
    data = item.encode('utf-8')
    fnv, mur = fnv1a(data), murmur3(data, seed)
    return [((fnv + ((i * mur) & MASK)) & MASK) % bit_count for i in range(hash_count)]


def bloom(items, seed, tolerance=TOLERANCE):
    count = len(items)
    bit_count = math.ceil(-(count * math.log(tolerance) / (math.log(2) ** 2)))
    hash_count = math.ceil((bit_count / count) * math.log(2))
    bits = bytearray((bit_count + 7) // 8)
    for item in items:
        for index in positions(item, seed, bit_count, hash_count):
            bits[index // 8] |= 1 << (index % 8)
    return {'itemCount': count, 'falsePositiveTolerance': tolerance, 'murmurSeed': seed,
            'bitCount': bit_count, 'byteCount': len(bits), 'hashCount': hash_count, 'data': bytes(bits)}


def contains(f, item):
    return all(f['data'][i // 8] >> (i % 8) & 1 for i in positions(item, f['murmurSeed'], f['bitCount'], f['hashCount']))


def self_test():
    """Must give the same bits as bloom_filter.plist in Apple's sample."""
    items = ['example%s.com' % n for n in ['', 2, 3, 4, 5, 6, 7, 8, 9]]
    items.append('example10.com/resource?query=bugs')
    f = bloom(items, seed=624656550)
    return f['bitCount'] == 144 and f['hashCount'] == 10 and f['data'] == bytes.fromhex('76b4df1fdadd4d4c61f0c33238c1dd8f4d26')


# --- Entries from the Safari rules ------------------------------------------

PREFIX = '^[^:]+:(//)?([^/]+\\.)?'
DOMAIN = re.compile(r'^((?:[a-z0-9-]+\\\.)+[a-z0-9-]+)$')
ADDRESS = re.compile(r'^((?:[a-z0-9-]+\\\.)+[a-z0-9-]+)(/(?:[A-Za-z0-9_~-]|\\[.+]|/)*[A-Za-z0-9_~/-])\$?$')
MOBILE_RULE = re.compile(r'^(@@)?\|\|((?:[a-z0-9-]+\.)+[a-z0-9-]+)\^(\$third-party)?$')


def plain_url_filter(rule):
    """The rule's url-filter after the any-subdomain prefix, if the rule has no other conditions."""
    trigger = rule['trigger']
    url = trigger.get('url-filter', '')
    if not url.startswith(PREFIX):
        return None
    if set(trigger) - {'url-filter', 'load-type'} or trigger.get('load-type', ['third-party']) != ['third-party']:
        return None
    return url[len(PREFIX):]


def whole_domain(rule):
    """The domain, if the rule covers a whole domain and nothing narrower."""
    url = plain_url_filter(rule)
    m = DOMAIN.match(url) if url else None
    return m.group(1).replace('\\.', '.') if m else None


def exact_address(rule):
    """The address, if the rule blocks a plain path like site.com/ad.js or site.com/ads/.

    iOS also looks up every shorter path of an address, so site.com/ads/ blocks
    site.com/ads/x.js too. It can't match part of a name: site.com/ad doesn't
    block site.com/ad.js, as the Safari rule would. Checked on an iPhone.
    """
    url = plain_url_filter(rule)
    m = ADDRESS.match(url) if url else None
    return (m.group(1) + m.group(2)).replace('\\', '').lower() if m else None


def parents(host):
    """host and every domain above it, but not the bare top-level domain."""
    parts = host.split('.')
    return ['.'.join(parts[i:]) for i in range(len(parts) - 1)]


def entries():
    blocked, allowed, addresses, counts = set(), set(), set(), []
    for n in LISTS:
        before = len(blocked)
        for rule in json.load(gzip.open(os.path.join(DOWNLOAD, 'list%d.json.gz' % n))):
            kind = rule['action']['type']
            if kind == 'block':
                d = whole_domain(rule)
                if d:
                    blocked.add(d)
                else:
                    a = exact_address(rule)
                    if a:
                        addresses.add(a)
            elif kind == 'ignore-previous-rules':
                # A rule that allows a whole domain everywhere keeps it, and the
                # domains above it, out: the filter blocks every address under a
                # listed domain. Allow rules for one site or one path don't count,
                # since apps have no page to match them against.
                d = whole_domain(rule)
                if d:
                    allowed.add(d)
        counts.append(('Safari list %d' % n, len(blocked) - before))
    before = len(blocked)
    for line in open(MOBILE, encoding='utf-8'):
        m = MOBILE_RULE.match(line.strip())
        if m:
            (allowed if m.group(1) else blocked).add(m.group(2))
    counts.append(("AdGuard's mobile ads list", len(blocked) - before))

    kept_out = {p for d in allowed for p in parents(d)}
    domains = sorted(d for d in blocked if d not in kept_out)
    covered = set(domains)
    # An address on a blocked domain is covered already.
    paths = sorted(a for a in addresses
                   if not set(parents(a.split('/', 1)[0])) & covered and a.split('/', 1)[0] not in kept_out)
    counts.append(('addresses with a path', len(paths)))
    found = domains + paths
    return [APPLE_TEST] + [e for e in found if e != APPLE_TEST], len(blocked) - len(domains), counts


def blocked(address, listed):
    """Whether iOS would find the address: it looks up the host and each domain
    above it, each with the address's path cut back one segment at a time."""
    host, _, path = address.partition('/')
    segments = [s for s in path.split('/') if s] if path else []
    for h in parents(host):
        if h in listed:
            return True
        for i in range(1, len(segments) + 1):
            p = h + '/' + '/'.join(segments[:i])
            if p in listed or p + '/' in listed:
                return True
    return False


def main():
    if not self_test():
        sys.exit('The Bloom filter code no longer matches Apple\'s sample.')
    if '--self-test' in sys.argv:
        print('Self-test against Apple\'s sample passed')
        return 0

    found, dropped, counts = entries()
    for name, count in counts:
        print('  %-28s %7d new' % (name, count))
    print('%d entries (%d domains left out because an allow rule covers them)' % (len(found), dropped))

    listed = set(found)
    missed = [a for a in AD_OR_TRACKER if not blocked(a, listed)]
    wrong = [a for a in NORMAL if blocked(a, listed)]
    print('ad and tracker addresses blocked: %d of %d' % (len(AD_OR_TRACKER) - len(missed), len(AD_OR_TRACKER)), missed or '')
    print('normal addresses left alone: %d of %d' % (len(NORMAL) - len(wrong), len(NORMAL)), wrong or '')
    if len(found) < FEWEST:
        sys.exit('Only %d entries, fewer than %d. Something went wrong.' % (len(found), FEWEST))
    if missed or wrong:
        sys.exit('The list for other apps failed its check.')

    text = HEADER + '\n'.join(found) + '\n'
    # The seed comes from the entries, so the same entries always make the same file.
    seed = int.from_bytes(hashlib.sha256(text.encode()).digest()[:4], 'little')
    f = bloom(found, seed)
    if not all(contains(f, e) for e in found):
        sys.exit('The Bloom filter is missing an entry.')
    os.makedirs(FILTER, exist_ok=True)
    with open(os.path.join(FILTER, 'entries.txt'), 'w', encoding='utf-8') as out:
        out.write(text)
    with open(os.path.join(FILTER, 'prefilter.plist'), 'wb') as out:
        plistlib.dump(f, out, fmt=plistlib.FMT_BINARY)
    print('Wrote filter/entries.txt (%d KB) and filter/prefilter.plist (%d KB, %d hashes)'
          % (len(text) // 1024, f['byteCount'] // 1024, f['hashCount']))
    return 0


if __name__ == '__main__':
    sys.exit(main())
