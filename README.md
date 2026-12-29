# Adjourn block lists

The four Safari block lists for the [Adjourn](https://adjourn.kayabutler.com) app, and the job that builds them. A GitHub job rebuilds them from the newest sources every day and puts them on **adjourn-lists.kayabutler.com**, where the app picks them up.

| List | What it blocks | Rules (27 Dec 2026) |
| --- | --- | --- |
| 1 | Ads (EasyList) | 75,555 |
| 2 | Trackers (EasyPrivacy) | 65,684 |
| 3 | Cookie banners (EasyList Cookie List) | 18,421 |
| 4 | Ads in 38 other languages | 101,020 |

## What the daily job does

[`.github/workflows/update.yml`](.github/workflows/update.yml), at 02:17 UTC:

1. Fetches every source list. If one can't be fetched, it uses the copy from the last run (kept in the job's cache), or else that list's last good commit from `tools/sources.json`, and carries on.
2. Converts each list with Brave's [adblock-rust](https://github.com/brave/adblock-rust), with every allow rule in all four files, then packs the hiding rules together. Hiding exceptions (`#@#`) are written into the hiding rules they cancel and never reach the converter, which would turn each one into a rule hiding that element on every other site.
3. Warns if a file passes 145,000 rules, and stops if one passes 148,000. Safari's limit is 150,000.
4. Loads all four into WebKit and checks that 14 common ad and tracker files are blocked and 10 normal files load.
5. If the lists changed, uploads the four files and the index to Cloudflare Pages in one deploy, then commits the source commits it used to `tools/sources.json` and `manifest.json`. The previous set's files stay up too, so an app that read the old index a few minutes earlier can still download them.

If any step fails, nothing is uploaded and the live lists stay as they are. It can also be run by hand from the Actions tab.

## On the host

```
v1/index.json                         the index the app reads (cached for 5 minutes)
v1/files/list1-<checksum>.json.gz     the lists, named by checksum (cached for good)
```

`index.json` lists each file's path, rule count, size and SHA-256 (of the unzipped file). The app refuses a file whose checksum or size doesn't match, or that holds more than 150,000 rules, and keeps the lists it had. If Safari refuses a new set, the app goes back to the last set that loaded. `format` goes up only for a change older apps can't read.

## Fixing a site the lists break

Add an allow rule to [`tools/exceptions.txt`](tools/exceptions.txt), with a note saying why. It goes into all four lists at the next run. Run the job by hand to send it out sooner.

## Running it on a computer

Needs git, Python 3 and [Rust](https://rustup.rs). The WebKit test runs on Linux only.

```
python3 tools/build.py fetch --latest
python3 tools/build.py build
xvfb-run -a python3 tools/check.py download/*.json.gz    # Linux: apt install xvfb gir1.2-webkit2-4.1 python3-gi
python3 tools/publish.py                                  # writes site/
```

`tools/build.py fetch` without `--latest` rebuilds exactly the lists recorded in `tools/sources.json`.

## Licences

The lists come from the authors in [CREDITS.md](CREDITS.md), and the converted lists are shared under the same licences as their sources. Most of the language lists in list 4 are GPL 3 only, which is why they're downloaded rather than packed inside the app. This is our reading of the licences, not legal advice.
