# TubeHaus review log

## 2026-12-13

Reviewed [ten main commits](https://github.com/biolend83/tubehaus/compare/3bf8ec45...5fba183c) through `5fba183ce8d3d0455141643bb642807208474f8e`. The two earlier ports are in `cdac527f`.

| Commit | Decision | Scope |
| --- | --- | --- |
| 91947c40 | Skip | Desktop packaging targets the original distribution. |
| 4d0a088c | Already ported | Store API responses as bytes with a 64 MiB limit. |
| b5fde37c | Adopt | Reuse playlist headers for up to 15 minutes during pagination. |
| a5ed9543 | Complete | Count keys and entry overhead in both heat and comments-off caches. |
| ce1a280b | Skip | The fork removed the original web music player that used this lyrics cache. |
| 5c102ada | Adapt | Document LRCLIB and translation requests in the privacy section. |
| 7b015e63 | Adapt | Import video links from text files. Preserve the extended Takeout index and recognize Italian list names. |
| 61d348b0 | Defer | Title lookup for guests and public instances falls outside the signed-in use case. |
| ec3b2665 | Adopt | Allow selecting the same file again and avoid duplicate playlists on repeat imports. |
| 5fba183c | Already ported | Pass the source language and bound subtitle translation URLs. |

The review merge uses `git merge -s ours` at the reviewed commit after applying selected changes. Its tree must match its first parent. Skipped commits are part of the ancestry, so revisit them by hash if requirements change.

Validation before merging passed on Linux with 534 Python tests. All 36 Node tests and the strict localization check passed. Regression cases cover repeat imports, Italian filenames and preservation of the Takeout watch index.

## 2026-12-13 — Selective integration on Baldeddu TV

Reviewed [20 server and web commits](https://github.com/biolend83/tubehaus/compare/5fba183c...c7777d78) through `c7777d781b5db865ca0989b6abc7a7560022ba31` and [11 app commits](https://github.com/biolend83/tubehaus/compare/8c37d270...274d1d5d) through `274d1d5d26fb45637bb6d26186b5237f211ef9b7`. These are development revisions. Stable releases were [server 2.9.0](https://github.com/biolend83/tubehaus/releases/tag/v2.9.0) and [app 2.9.0](https://github.com/biolend83/tubehaus/releases/tag/app-v2.9.0).

Use the review endpoints above for the next comparison. The outstanding phase 4 decisions stay open. The local ports do not change Git ancestry. The last review merge on main stops at `5fba183c`.

### Phase 1 — Applied locally

| # | Branch | SHA | Scope and checks |
| --- | --- | --- | --- |
| 1, 6, 7 | main | 974511f6, 7ccf7c0b, 829aabaa | Update web client and visitor lifetime. Test refresh after interruption, hourly expiry and fallback on refresh failure. |
| 3, 4, 5 | main | ee9b6145, b57895dd, c447e1d4 | Recover expired downloads and look up SABR sizes. Abort on size changes or an explicit audio URL that cannot be renewed safely. |
| 9 | main | e8b07d3a | Add proxy options to both Compose stacks. Caddy trusts no incoming proxy by default. Verify the actual chain before configuring addresses. |
| 11, 24 | main, android-app | 6e8a2b2f, 460803a0 | Deduplicate videos in order, cap lists at 5,000 and prefer stable IDs. Without an ID, require a unique title match and a shared video. Skip identical copies. |
| 25 | android-app | 6c7b946c | Handle unavailable file pickers, ignore edge swipes and restore removed entries at their previous position. |

### Phase 2 — Applied locally

| # | Branch | SHA | Scope and checks |
| --- | --- | --- | --- |
| 2 | main | 4c0b93e8 | Start live chat and replay on demand. Cancel requests when closed and respect hidden comments. Handle updated Shorts view counts. Require explicit evidence before treating a video as removed. |
| 15 | main | 44241723 | Reuse the fork's comment setting. Add automatic, manual and ignored SponsorBlock categories. |
| 16, 29 | main, android-app | 9c2fe948, 951518b7 | Show ungrouped subscriptions. Filter channels before limiting the server feed. |
| 22, 23 | android-app | 5931b635, cdc83f37 | Support plain lists of links, Takeout filename suffixes and Italian liked/watch-later names. |
| 30 | android-app | cda3fcc2 | Restart interrupted transfers from the beginning with track and caption choices. Respect metered network restrictions and manual cancellation. |

### Phase 3 — Applied locally

| # | Branch | SHA | Scope and checks |
| --- | --- | --- | --- |
| 17 | main | f4fabfb3 | Limit AppleCoreMedia to the current live window. Keep rewind for other players. |
| 20 | main | c7777d78 | Translate enabled controls and preserve fork-specific strings. |
| 21, 27 | android-app | 51939d7f, 85357f56 | Separate the video-only control from other rows. Move Jump ahead above the seek bar and ignore accidental taps for 1.2 seconds. |

### Decisions for subsequent reviews

| # | Branch | SHA | Decision |
| --- | --- | --- | --- |
| 8, 10 | main | 81357719, ac079598 | Phase 4B adapted locally. Independent opt-in warm-up and fast request paths with fallback. Keep the existing token handling and Shorts preloader. |
| 18 | main | 7894ba6c | Phase 4D adapted locally. Private subscription downloads require server and account opt-in. The shared manual library is never expired. |
| 31 | android-app | 274d1d5d | Phase 4C uses adaptive buffering locally. Keep the existing heap class. Revisit only after device measurements. |
| 12, 14 | main | fcaf7520, 5c52a18b | Skip. Keep independent release numbering and adaptive preloading of up to ten Shorts with the selected audio. |
| 26 | android-app | e2510db6 | Skip desktop navigation changes. |
| 13, 19, 28 | main, main, android-app | 93c5ae0c, 0f7d11c2, 99a320bc | Skip permanently. Baldeddu TV has no Music section. |

Always exclude Music features, settings, lyrics and song metadata from future ports. Review mixed commits for independent video changes only. The cleanup removes the dedicated clients, screens and server endpoints. Channel photos use a separate avatar route. Keep external format markers needed to exclude old Takeout records from recommendations, accept older clients and write existing statistics databases. No account data was deleted.

The fork includes the fixes for [link filtering](https://github.com/biolend83/tubehaus/security/advisories/GHSA-73mp-gj8j-h3vg) and [library access](https://github.com/biolend83/tubehaus/security/advisories/GHSA-hq7c-3gq3-pqcr). The local safe-link test and HouseholdAccounts.test_library_calls_need_a_sign_in passed on ef665f9a. No dependency manifest upgrades appeared in these ranges. Dependabot alerts were disabled on the fork. No device tests ran.

### Local validation

- Linux with Python 3.12 and Caddy 2.11.9 passed 555 tests, including the proxy configuration for both stacks and legacy statistics writes. The final run blocked external socket connections and recorded zero outbound attempts. A temporary loopback server returned HTTP 200 on health and 404 for the removed image, search and state endpoints.
- Node passed 39 tests, including simulated chat requests and replay timing. All 805 translation keys passed the strict check.
- Android passed 207 unit tests. Instrumentation tests compiled. No physical device or emulator was used.
- Desktop passed 204 of 205 tests on Windows. The Linux font symlink test failed there. All five tests in that class passed on Ubuntu with JDK 21. Seven affected desktop sync tests passed on the final sync changes.
- No live Apple playback, Raspberry deployment, Cloudflare address check or release build was performed. These results cover local source changes only.

### Phase 4 — 2026-12-13

4A shipped at `3afefa20`. The following changes build on that commit for Baldeddu TV 1.0.18.

| Phase | Change | Validation |
| --- | --- | --- |
| 4B | The helper learns public player metadata from either a normal page or an hourly warm-up. Fast requests revert to the standard page when metadata is missing, expired or unusable. Both flags default to off. | Tested all four flag combinations with fixtures. On isolated ARM64, Python read the Deno counters for one warm-up, one fast response and one fallback. No live YouTube latency comparison. |
| 4C | Media3 limits read-ahead based on the heap, available memory, playback speed and resolution. Pressure transitions go to the local diagnostic log. | 210 Android unit tests passed. Instrumentation tests compiled. No physical phone, memory stress run or release APK. |
| 4D | One worker rotates through opted-in accounts. It uses existing signals read-only, checks the extended history and applies a 10 GB automatic limit, a 20 GB free-space reserve and a 48-hour lifetime by default. | Tested per-account access, manual priority, duplicate prevention, expiry, retry and disk limits. Chromium saved the admin and user choices and restored them on mobile width. An isolated ARM64 container muxed synthetic H.264 and AAC streams with FFmpeg. No production library, subscription downloads or Cloudflare playback involved. |

The combined suite passed 573 Python tests under Linux and 50 JavaScript tests. The strict translation check passed. The new web controls use Italian and English fallback text. See [settings](IMPOSTAZIONI.md) for the controls and test sequence.

### Review closure and Android diagnostics — 2026-12-13

Baldeddu TV 1.0.19 records the review of the 20 main commits through `c7777d78` with a history-only merge. The decisions above still apply, including the Music exclusions. The merge retains the fork's tree. The separate Android review ends at `274d1d5d`.

The admin report and optional 24-hour capture now separate Android and browser playback by format and can isolate SABR events. The server helper counters still cover the whole service. An Android 15 emulator verified playback events with a local file. Live network performance requires measurements from updated clients.

## 2026-12-14 — Server 2.10.0 and app development

Compared Baldeddu TV 1.0.19 (`main` at `9b8dfb8e`) with [four main commits](https://github.com/biolend83/tubehaus/compare/c7777d78...010a1677) through `010a16779ef8a928e3b957e5b1d2cf02e5d258ba` and [four android-app commits](https://github.com/biolend83/tubehaus/compare/274d1d5d...ca91757c) through `ca91757c5c9b7813095602ee5776ff2dd14e668f`. Start the next comparison at these SHAs. [Server 2.10.0](https://github.com/biolend83/tubehaus/releases/tag/v2.10.0) is stable. The server notes link to app 2.10.0, but GitHub had no public app tag or release for it at review time. [App 2.9.0](https://github.com/biolend83/tubehaus/releases/tag/app-v2.9.0) remains the stable reference.

### Published in Baldeddu TV 1.0.20

[Release app-v1.0.20](https://github.com/GoryNickel9/baldeddu-tv/releases/tag/app-v1.0.20) and the Raspberry Pi server and web images use fork `main` commit [6390586d](https://github.com/GoryNickel9/baldeddu-tv/commit/6390586dcb6b6de5fd91bbff9ed8b48558b9d46f). The three TubeHaus fixes below and the fork's OkHttp 5.5.1 update are complete. Skip all four in future proposals, including when a later release repeats them. Revisit only if a new change or regression warrants it.

| Branch | SHA | Change and regression checks |
| --- | --- | --- |
| main | `10d897f5` [#513](https://github.com/biolend83/tubehaus/issues/513) | A mid-stream 403 on a URL expired or expiring within 30 seconds clears the video's caches without setting a six-hour SABR preference or refreshing the visitor. A missing player response delays further standard page requests for that video by 30 seconds. Tests cover true cut-offs, cached failures, the 500-entry limit and fast requests. |
| main | `a6cca15d` [#515](https://github.com/biolend83/tubehaus/pull/515) | Keep spoken text between sound cues. Tests cover cue-only lines, mixed delimiters and speech. |
| main | `ba959f05` [#510](https://github.com/biolend83/tubehaus/pull/510) | Back now reaches the fallback when the Tizen API is absent or throws. Simulated Tizen, webOS, Palm and browser tests cover exit and history navigation. Player keys keep their local behavior. |

### Pending decisions

| Branch | SHA | Recommendation and evidence |
| --- | --- | --- |
| android-app | [d6604d5e](https://github.com/biolend83/tubehaus/issues/512) | Keep per-channel RSS fallback and the local Italian, English and Korean date parser. All six Android SubscriptionFeedTest cases passed. Consider an English request only for unsupported locales after testing dates and translated titles. |
| android-app | [a549b087](https://github.com/biolend83/tubehaus/commit/a549b087) | Defer the desktop-only 720p rendering option until CPU use and picture quality can be measured. No Android playback change. |

### Existing behavior and release metadata

Keep independent version numbers for main `010a1677` and android-app `b0bfcf7f`. The app commit updates release metadata. The iPad change in android-app `ca91757c` replaces a JVM call absent from the fork's playlist matching code. Keep the existing ID and overlap checks. No repeat port of #485 or #504. The previous exclusions and the deferred guest title lookup still apply. The maintainer discussed [separate recommendations](https://github.com/biolend83/tubehaus/issues/484) and [older Takeout records](https://github.com/biolend83/tubehaus/issues/464) without merging either change in these ranges.

### Security and dependencies

No new [TubeHaus advisory](https://github.com/biolend83/tubehaus/security/advisories) appeared. Dependabot alerts remain disabled on the fork. The safe-link test and four Python tests covering library access, age gates and SABR passed in the local working tree. The probes above used simulated inputs. No device or live playback tests ran.

1. **Published in 1.0.20 on fork `main` at `6390586d`.** [OkHttp 5.5.1](https://github.com/lysine-dev/okhttp/blob/parent-5.5.1/CHANGELOG.md#version-551) replaces 5.4.0 and blocks eight compromised eMudhra intermediates. Gradle resolved 5.5.1 for Android release and desktop runtime. Both use Okio 3.18.1. The Android library requires compile SDK 37, which [requires Android Gradle Plugin 9.1.1](https://developer.android.com/build/releases/about-agp#api-level-support). The build uses Gradle 9.3.1 and Kotlin 2.2.10. The minimum and target APIs remain 25 and 36.
2. **Verify deployed images separately.** The server installs yt-dlp without a fixed version. [2026.12.12](https://github.com/yt-dlp/yt-dlp/releases/tag/2026.12.12) fixes YouTube extraction and changes live HLS selection. Check the installed version and test captions and live audio before updating. The previously tested Caddy 2.11.9 is above the [affected range through 2.11.4](https://github.com/advisories/GHSA-8qx7-j2v2-x6q5). Deployment versions remain unknown.

### Validation after the four changes

- The isolated release passed 578 server tests and 55 JavaScript tests. The earlier working tree included unrelated work and passed 584 and 67 respectively. The socket guard recorded zero external connection attempts. The strict localization check passed for 805 keys.
- With a simulated 429 page, concurrent track requests and a retry at 29,999 ms made one fetch in total. The next request at 30,000 ms made a second fetch.
- Android passed 213 unit tests, including TLS and account isolation. Gradle checked release dependencies and built the debug and instrumentation APKs. The debug APK contains the OkHttp certificate blocklist and reports minimum API 25 and target API 36. A separate OkHttp JVM check retrieved a byte range through a local HTTP proxy with status 206.
- Windows passed 207 of 208 desktop tests. The previously reported Linux font symlink case still fails on Windows. The same compiled tests passed 208 of 208 under Ubuntu with JRE 21 and the matching Linux Skiko runtime. No physical TV, live YouTube playback or instrumented device tests ran.

GitHub Actions passed for [server and web](https://github.com/GoryNickel9/baldeddu-tv/actions/runs/49281657434), [Android](https://github.com/GoryNickel9/baldeddu-tv/actions/runs/49281657402) and [ARM64](https://github.com/GoryNickel9/baldeddu-tv/actions/runs/49281869967). The published APK matched the signed build. An Android 15 emulator upgraded from 1.0.19 to 1.0.20 in place. Both Raspberry Pi services passed health and revision checks.

For the next comparison, review commits **after** `010a1677` on TubeHaus `main` and **after** `ca91757c` on `android-app`. The last history-only merge at `c7777d78` predates these selective ports.
