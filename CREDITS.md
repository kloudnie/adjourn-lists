# Credits and licences

Adjourn's block lists are built from the work of these authors. They're credited at [adjourn.kayabutler.com/credits](https://adjourn.kayabutler.com/credits), and the converted lists are shared under the same licence where it asks for that.

## Packed inside the app

| List | Languages | Licence |
| --- | --- | --- |
| [EasyList, EasyPrivacy and EasyList Cookie List](https://easylist.to/) | English and general | GPL 3 or CC BY-SA 3.0 |
| [EasyList Germany](https://github.com/easylist/easylistgermany) | German | GPL 3 or CC BY-SA 3.0 |
| [EasyList Italy](https://github.com/easylist/easylistitaly) | Italian | GPL 3 or CC BY-SA 3.0 |
| [EasyList Dutch](https://github.com/easylist/easylistdutch) | Dutch | EasyList licence |
| [EasyList China](https://github.com/easylist/easylistchina) | Chinese | EasyList licence |
| [EasyList Spanish](https://github.com/easylist/easylistspanish) | Spanish | EasyList licence, assumed (see below) |
| [EasyList Portuguese](https://github.com/easylist/easylistportuguese) | Portuguese | EasyList licence, assumed (see below) |
| [Liste FR](https://github.com/easylist/listefr) | French | CC BY-SA 3.0 |
| [RU AdList](https://github.com/easylist/ruadlist) | Russian, Ukrainian | CC BY 3.0 |
| [Liste AR](https://github.com/easylist/listear) | Arabic | CC BY-SA 3.0 |
| [EasyList Hebrew](https://github.com/easylist/EasyListHebrew) | Hebrew | EasyList licence |
| [IndianList](https://github.com/mediumkreation/IndianList) | Hindi and other Indian languages | EasyList licence |
| [EasyList Czech and Slovak](https://github.com/tomasko126/easylistczechandslovak) | Czech, Slovak | CC BY-SA 4.0 |
| [Latvian List](https://github.com/Latvian-List/adblock-latvian) | Latvian | CC BY-SA 4.0 |
| [Hufilter](https://github.com/hufilter/hufilter) | Hungarian | CC BY 4.0 |
| [Estonian List](https://github.com/sander85/uBO-et) | Estonian | CC0 |
| [Adblock List for Finland](https://github.com/finnish-easylist-addition/finnish-easylist-addition) | Finnish | Unlicense |
| [EasyList Thailand](https://github.com/easylist-thailand/easylist-thailand) | Thai | Apache 2.0 |
| [Macedonian adBlock Filters](https://github.com/DeepSpaceHarbor/Macedonian-adBlock-Filters) | Macedonian | MIT |
| [Dandelion Sprout's Nordic Filters](https://github.com/DandelionSprout/adfilt) | Norwegian, Danish, Icelandic, Faroese | Dandelicence |
| [Dandelion Sprout's Serbo-Croatian List](https://github.com/DandelionSprout/adfilt) | Serbian, Croatian | Dandelicence |

"EasyList licence" means the list points to [EasyList's licence page](https://easylist.to/pages/licence.html): GPL 3 or CC BY-SA 3.0.

EasyList Spanish and EasyList Portuguese state no licence in their own files. Both are run by the EasyList team, so we treat them as under the EasyList licence and ship them packed. Kay decided this on 28 Dec 2026.

The converter, [adblock-rust](https://github.com/brave/adblock-rust) (MPL 2.0), is a build tool and isn't part of the app.

## In the downloaded lists

List 4 on the list host takes its language lists from [AdGuard's FiltersRegistry](https://github.com/AdguardTeam/FiltersRegistry), in the versions AdGuard prepares for iOS. It includes many of the lists above, and these, which are never packed inside the app. Most are GPL 3 only, Persian is AGPL 3, and Bulgarian states no licence.

| List | Languages | Licence |
| --- | --- | --- |
| [AdGuard language filters](https://adguard.com/kb/general/ad-filtering/adguard-filters/) | Chinese, Dutch, French, German, Italian, Japanese, Polish, Russian, Spanish and Portuguese, Turkish, Ukrainian | GPL 3 |
| [Bulgarian list](https://github.com/RealEnder/adblockbg/) | Bulgarian | None stated |
| [AdBlockID](https://github.com/realodix/AdBlockID) | Indonesian | See the list |
| [filterslist-KO](https://github.com/FilteringDev/filterslists-KO) | Korean | See the list |
| [EasyList Lithuania](https://github.com/EasyList-Lithuania/easylist_lithuania) | Lithuanian | See the list |
| [Persian Blocker](https://github.com/PersianBlocker/PersianBlocker/) | Persian, Tajik, Pashto | AGPL 3 |
| [Frellwit's Swedish Filter](https://github.com/lassekongo83/Frellwit-s-filter-lists) | Swedish | See the list |
| [ABPVN List](https://abpvn.com/) | Vietnamese | See the list |

## In the list for other apps

`v1/filter/` on the list host holds the addresses Adjourn blocks in other apps. They're taken from lists 1, 2 and 4 above, and from this list, which is used nowhere else:

| List | What it covers | Licence |
| --- | --- | --- |
| [AdGuard Mobile Ads filter](https://github.com/AdguardTeam/AdGuardFilters) | Ad networks used inside apps | GPL 3 |

The Bloom filter code in `tools/filter.py` follows Apple's SwiftBloomFilter from the SimpleURLFilter sample (MIT licence, Copyright 2026 Apple Inc.).

The converted lists, and the code that converts them, are public at the list host and in this repository.

This is our reading of the licences, not legal advice.
