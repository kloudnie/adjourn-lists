#!/usr/bin/env python3
"""Loads block lists into WebKit (Safari's engine) and checks that they block ads and leave normal files alone.

  xvfb-run -a python3 check.py ../packed/list1.json ../packed/list2.json ...

Linux only: apt install xvfb gir1.2-webkit2-4.1 python3-gi. .json and .json.gz both work.
It exits with 1 if a list is refused, an ad or tracker file loads, or a normal file is blocked.
Nothing goes to the internet: every request is answered by a small local server.
This is the same engine family as Safari on iPhone, but not the same memory limits, so test on a device too.
"""
import gzip, http.server, shutil, sys, tempfile, threading, time
import gi
gi.require_version('Gtk', '3.0'); gi.require_version('WebKit2', '4.1')
from gi.repository import GLib, Gtk, WebKit2

AD_OR_TRACKER = [
    'securepubads.g.doubleclick.net/tag/js/gpt.js', 'pagead2.googlesyndication.com/pagead/js/adsbygoogle.js',
    'cdn.taboola.com/libtrc/x/loader.js', 'widgets.outbrain.com/outbrain.js', 'ib.adnxs.com/ut/v3/prebid.js',
    'static.criteo.net/js/ld/publishertag.js', 'c.amazon-adsystem.com/aax2/apstag.js',
    'www.google-analytics.com/analytics.js', 'www.googletagmanager.com/gtag/js?id=G-1',
    'connect.facebook.net/en_US/fbevents.js', 'static.hotjar.com/c/hotjar-1.js',
    'sb.scorecardresearch.com/beacon.js', 'bat.bing.com/bat.js', 'cdn.mxpnl.com/libs/mixpanel-2-latest.min.js']
NORMAL = [
    'code.jquery.com/jquery-3.7.1.min.js', 'cdnjs.cloudflare.com/ajax/libs/react/18.2.0/umd/react.production.min.js',
    'js.stripe.com/v3/x.js', 'www.gstatic.com/recaptcha/x/recaptcha__en.js', 'maps.googleapis.com/maps/api/js',
    'player.vimeo.com/api/player.js', 'news.example.org/images/header.gif', 'news.example.org/js/app.js',
    'upload.wikimedia.org/a.gif', 'assets.nflxext.com/a.js']
PORT = 8899
seen = set()


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        seen.add(self.path)
        self.send_response(200)
        self.send_header('Content-Type', 'image/gif' if self.path.endswith('.gif') else 'application/javascript')
        self.end_headers()

    def log_message(self, *a):
        pass


def main(paths):
    threading.Thread(target=http.server.ThreadingHTTPServer(('127.0.0.1', PORT), Handler).serve_forever, daemon=True).start()
    tag = lambda u: '<img src="http://%s">' % u if u.endswith('.gif') else '<script src="http://%s"></script>' % u
    page = '<body>' + ''.join(map(tag, AD_OR_TRACKER + NORMAL))
    ctx = WebKit2.WebContext.new_ephemeral()
    ctx.set_sandbox_enabled(False)
    ctx.get_website_data_manager().set_network_proxy_settings(
        WebKit2.NetworkProxyMode.CUSTOM, WebKit2.NetworkProxySettings.new('http://127.0.0.1:%d' % PORT, None))
    content = WebKit2.UserContentManager()
    view = WebKit2.WebView(web_context=ctx, user_content_manager=content)
    window = Gtk.OffscreenWindow(); window.add(view); window.show_all()
    folder = tempfile.mkdtemp()
    store = WebKit2.UserContentFilterStore.new(folder)
    loop, todo, refused = GLib.MainLoop(), list(enumerate(paths)), []

    def next_list():
        if not todo:
            view.load_html(page, 'http://news.example.org/story')
            GLib.timeout_add(6000, loop.quit)
            return
        i, path = todo.pop(0)
        data = (gzip.open if path.endswith('.gz') else open)(path, 'rb').read()
        started = time.time()

        def done(s, result):
            try:
                content.add_filter(s.save_finish(result))
                print('loaded  %-34s %.1f s' % (path, time.time() - started), flush=True)
            except GLib.Error as e:
                refused.append(path)
                print('REFUSED', path, e.message[:200], flush=True)
            next_list()
        store.save('list%d' % i, GLib.Bytes.new(data), None, done)

    next_list()
    loop.run()
    shutil.rmtree(folder, ignore_errors=True)
    hit = lambda u: any(u in s for s in seen)
    ads, normal = [u for u in AD_OR_TRACKER if hit(u)], [u for u in NORMAL if hit(u)]
    print('ad and tracker files blocked: %d of %d' % (len(AD_OR_TRACKER) - len(ads), len(AD_OR_TRACKER)), ads or '')
    print('normal files loaded: %d of %d' % (len(normal), len(NORMAL)), [u for u in NORMAL if u not in normal] or '')
    return 1 if refused or ads or len(normal) < len(NORMAL) else 0


if __name__ == '__main__':
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    sys.exit(main(sys.argv[1:]))
