# TubeHaus review log

## 2026-12-13

Reviewed [ten main commits](https://github.com/biolend83/tubehaus/compare/3bf8ec45...5fba183c) through `5fba183ce8d3d0455141643bb642807208474f8e`. The two earlier ports are in `cdac527f`.

| Commit | Decision | Scope |
| --- | --- | --- |
| 4d0a088c | Already ported | Store API responses as bytes with a 64 MiB limit. |
| b5fde37c | Adopt | Reuse playlist headers for up to 15 minutes during pagination. |
| a5ed9543 | Complete | Count keys and entry overhead in both heat and comments-off caches. |
| 5c102ada | Adapt | Document LRCLIB and translation requests in the privacy section. |
| 7b015e63 | Adapt | Import video links from text files. Preserve the extended Takeout index and recognize Italian list names. |
| ec3b2665 | Adopt | Allow selecting the same file again and avoid duplicate playlists on repeat imports. |
| 5fba183c | Already ported | Pass the source language and bound subtitle translation URLs. |

The review merge used `git merge -s ours` after the selected ports. Its tree matches the first parent.

Validation before merging passed on Linux with 534 Python tests. All 36 Node tests and the strict localization check passed. Regression cases cover repeat imports, Italian filenames and preservation of the Takeout watch index.

## 2026-12-13 — Selective integration on Baldeddu TV

Reviewed [20 server and web commits](https://github.com/biolend83/tubehaus/compare/5fba183c...c7777d78) through `c7777d781b5db865ca0989b6abc7a7560022ba31` and [11 app commits](https://github.com/biolend83/tubehaus/compare/8c37d270...274d1d5d) through `274d1d5d26fb45637bb6d26186b5237f211ef9b7`. These are development revisions. Stable releases were [server 2.9.0](https://github.com/biolend83/tubehaus/releases/tag/v2.9.0) and [app 2.9.0](https://github.com/biolend83/tubehaus/releases/tag/app-v2.9.0).

### Phase 1 — Integrated in `81a9b4eb`

| # | Branch | SHA | Scope and checks |
| --- | --- | --- | --- |
| 1, 6, 7 | main | 974511f6, 7ccf7c0b, 829aabaa | Update web client and visitor lifetime. Test refresh after interruption, hourly expiry and fallback on refresh failure. |
| 3, 4, 5 | main | ee9b6145, b57895dd, c447e1d4 | Recover expired downloads and look up SABR sizes. Abort on size changes or an explicit audio URL that cannot be renewed safely. |
| 9 | main | e8b07d3a | Add proxy options to both Compose stacks. Caddy trusts no incoming proxy by default. Verify the actual chain before configuring addresses. |
| 11, 24 | main, android-app | 6e8a2b2f, 460803a0 | Deduplicate videos in order, cap lists at 5,000 and prefer stable IDs. Without an ID, require a unique title match and a shared video. Skip identical copies. |
| 25 | android-app | 6c7b946c | Handle unavailable file pickers, ignore edge swipes and restore removed entries at their previous position. |

### Phase 2 — Integrated in `81a9b4eb`

| # | Branch | SHA | Scope and checks |
| --- | --- | --- | --- |
| 2 | main | 4c0b93e8 | Start live chat and replay on demand. Cancel requests when closed and respect hidden comments. Handle updated Shorts view counts. Require explicit evidence before treating a video as removed. |
| 15 | main | 44241723 | Reuse the fork's comment setting. Add automatic, manual and ignored SponsorBlock categories. |
| 16, 29 | main, android-app | 9c2fe948, 951518b7 | Show ungrouped subscriptions. Filter channels before limiting the server feed. |
| 22, 23 | android-app | 5931b635, cdc83f37 | Support plain lists of links, Takeout filename suffixes and Italian liked/watch-later names. |
| 30 | android-app | cda3fcc2 | Restart interrupted transfers from the beginning with track and caption choices. Respect metered network restrictions and manual cancellation. |

### Phase 3 — Integrated in `81a9b4eb`

| # | Branch | SHA | Scope and checks |
| --- | --- | --- | --- |
| 17 | main | f4fabfb3 | Limit AppleCoreMedia to the current live window. Keep rewind for other players. |
| 20 | main | c7777d78 | Translate enabled controls and preserve fork-specific strings. |
| 21, 27 | android-app | 51939d7f, 85357f56 | Separate the video-only control from other rows. Move Jump ahead above the seek bar and ignore accidental taps for 1.2 seconds. |

### Phase 4 ports in Baldeddu TV 1.0.18

| # | Branch | SHA | Scope |
| --- | --- | --- | --- |
| 8, 10 | main | 81357719, ac079598 | Phase 4B added independent opt-in warm-up and fast requests with fallback. It preserves token handling and the Shorts preloader. |
| 18 | main | 7894ba6c | Phase 4D requires server and account opt-in for private subscription downloads. The shared manual library never expires. |
| 31 | android-app | 274d1d5d | Phase 4C added adaptive buffering with the existing heap class. |

Always exclude Music features, settings, lyrics and song metadata from future ports. Review mixed commits for independent video changes only. The cleanup removes the dedicated clients, screens and server endpoints. Channel photos use a separate avatar route. Keep external format markers needed to exclude old Takeout records from recommendations, accept older clients and write existing statistics databases. No account data was deleted.

The fork includes the fixes for [link filtering](https://github.com/biolend83/tubehaus/security/advisories/GHSA-73mp-gj8j-h3vg) and [library access](https://github.com/biolend83/tubehaus/security/advisories/GHSA-hq7c-3gq3-pqcr). The local safe-link test and HouseholdAccounts.test_library_calls_need_a_sign_in passed on ef665f9a. No dependency manifest upgrades appeared in these ranges. Dependabot alerts were disabled on the fork. No device tests ran.

### Local validation

- Linux with Python 3.12 and Caddy 2.11.9 passed 555 tests, including the proxy configuration for both stacks and legacy statistics writes. The final run blocked external socket connections and recorded zero outbound attempts. A temporary loopback server returned HTTP 200 on health and 404 for the removed image, search and state endpoints.
- Node passed 39 tests, including simulated chat requests and replay timing. All 805 translation keys passed the strict check.
- Android passed 207 unit tests. Instrumentation tests compiled. No physical device or emulator was used.
- Desktop passed 204 of 205 tests on Windows. The Linux font symlink test failed there. All five tests in that class passed on Ubuntu with JDK 21. Seven affected desktop sync tests passed on the final sync changes.
- No live Apple playback, Raspberry deployment, Cloudflare address check or release build was performed. These results cover local source changes only.

### Phase 4 — 2026-12-13

4A shipped at `3afefa20`. Baldeddu TV 1.0.18 shipped phases 4B, 4C and 4D at `3c457f33`.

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

Compared Baldeddu TV 1.0.19 (`main` at `9b8dfb8e`) with [four main commits](https://github.com/biolend83/tubehaus/compare/c7777d78...010a1677) through `010a16779ef8a928e3b957e5b1d2cf02e5d258ba` and [four android-app commits](https://github.com/biolend83/tubehaus/compare/274d1d5d...ca91757c) through `ca91757c5c9b7813095602ee5776ff2dd14e668f`. [Server 2.10.0](https://github.com/biolend83/tubehaus/releases/tag/v2.10.0) is stable. The server notes link to app 2.10.0, but GitHub had no public app tag or release for it at review time. [App 2.9.0](https://github.com/biolend83/tubehaus/releases/tag/app-v2.9.0) remains the stable reference.

### Published in Baldeddu TV 1.0.20

[Release app-v1.0.20](https://github.com/GoryNickel9/baldeddu-tv/releases/tag/app-v1.0.20) and the Raspberry Pi server and web images use fork `main` commit [6390586d](https://github.com/GoryNickel9/baldeddu-tv/commit/6390586dcb6b6de5fd91bbff9ed8b48558b9d46f). The three TubeHaus fixes below and the fork's OkHttp 5.5.1 update are complete. Skip all four in future proposals, including when a later release repeats them. Revisit only if a new change or regression warrants it.

| Branch | SHA | Change and regression checks |
| --- | --- | --- |
| main | `10d897f5` [#513](https://github.com/biolend83/tubehaus/issues/513) | A mid-stream 403 on a URL expired or expiring within 30 seconds clears the video's caches without setting a six-hour SABR preference or refreshing the visitor. A missing player response delays further standard page requests for that video by 30 seconds. Tests cover true cut-offs, cached failures, the 500-entry limit and fast requests. |
| main | `a6cca15d` [#515](https://github.com/biolend83/tubehaus/pull/515) | Keep spoken text between sound cues. Tests cover cue-only lines, mixed delimiters and speech. |
| main | `ba959f05` [#510](https://github.com/biolend83/tubehaus/pull/510) | Back now reaches the fallback when the Tizen API is absent or throws. Simulated Tizen, webOS, Palm and browser tests cover exit and history navigation. Player keys keep their local behavior. |

### Security and dependencies

No new [TubeHaus advisory](https://github.com/biolend83/tubehaus/security/advisories) appeared. Dependabot alerts remain disabled on the fork. The safe-link test and four Python tests covering library access, age gates and SABR passed in the local working tree. The probes above used simulated inputs. No device or live playback tests ran.

**Published in 1.0.20 on fork `main` at `6390586d`.** [OkHttp 5.5.1](https://github.com/lysine-dev/okhttp/blob/parent-5.5.1/CHANGELOG.md#version-551) replaces 5.4.0 and blocks eight compromised eMudhra intermediates. Gradle resolved 5.5.1 for Android release and desktop runtime. Both use Okio 3.18.1. The Android library requires compile SDK 37, which [requires Android Gradle Plugin 9.1.1](https://developer.android.com/build/releases/about-agp#api-level-support). The build uses Gradle 9.3.1 and Kotlin 2.2.10. The minimum and target APIs remain 25 and 36.

### Validation after the four changes

- The isolated release passed 578 server tests and 55 JavaScript tests. The earlier working tree included unrelated work and passed 584 and 67 respectively. The socket guard recorded zero external connection attempts. The strict localization check passed for 805 keys.
- With a simulated 429 page, concurrent track requests and a retry at 29,999 ms made one fetch in total. The next request at 30,000 ms made a second fetch.
- Android passed 213 unit tests, including TLS and account isolation. Gradle checked release dependencies and built the debug and instrumentation APKs. The debug APK contains the OkHttp certificate blocklist and reports minimum API 25 and target API 36. A separate OkHttp JVM check retrieved a byte range through a local HTTP proxy with status 206.
- Windows passed 207 of 208 desktop tests. The previously reported Linux font symlink case still fails on Windows. The same compiled tests passed 208 of 208 under Ubuntu with JRE 21 and the matching Linux Skiko runtime. No physical TV, live YouTube playback or instrumented device tests ran.

GitHub Actions passed for [server and web](https://github.com/GoryNickel9/baldeddu-tv/actions/runs/49281657434), [Android](https://github.com/GoryNickel9/baldeddu-tv/actions/runs/49281657402) and [ARM64](https://github.com/GoryNickel9/baldeddu-tv/actions/runs/49281869967). The published APK matched the signed build. An Android 15 emulator upgraded from 1.0.19 to 1.0.20 in place. Both Raspberry Pi services passed health and revision checks.

## 2026-12-17 — Published in Baldeddu TV 1.0.24

[Release server-v1.0.24](https://github.com/GoryNickel9/baldeddu-tv/releases/tag/server-v1.0.24) and both Raspberry Pi images use fork commit [ca64dbdb](https://github.com/GoryNickel9/baldeddu-tv/commit/ca64dbdb7aa4f9e478744065900a3bfd5a58cdbe). This release covers server and web. The server API stays at 2.9.0. [Android 1.0.23](https://github.com/GoryNickel9/baldeddu-tv/releases/tag/app-v1.0.23) already ships Media3 1.11.1 at `31f531eb`.

| TubeHaus main | Change shipped in 1.0.24 |
| --- | --- |
| [#572](https://github.com/biolend83/tubehaus/pull/572) `cba4b294` | Public and guest requests must match an allowed HTTP method and exact path. The fork preserves DeArrow video metadata, Shorts audio, direct audio redirects without a download title and guest Takeout import. |
| [#557](https://github.com/biolend83/tubehaus/pull/557) `b54e00f1` | Before saving, the server checks the proposed settings together with environment overrides. Public mode without accounts requires a settings password or a usable admin token. Rejected changes leave the previous configuration intact. The web page receives only a token availability flag. |
| [#535](https://github.com/biolend83/tubehaus/pull/535) `e1c69831` and [#564](https://github.com/biolend83/tubehaus/pull/564) `fabf09fc` | The server resumes from the actual response range, checks the next byte against the replacement response's `Content-Range` and stops at the promised length. It closes the stream if the offset is ambiguous. The reconnect threshold is three times the average stream rate, bounded between 256,000 and 3,000,000 B/s. Server read-ahead remains disabled. |

### Release checks

- All 65 targeted server tests passed, including 13 for slow connections and interrupted streams. The access filter blocked all 15 reported cases and four additional cases in both public and guest modes.
- All 55 web tests and the strict check for 807 translation keys passed. An offline Edge test covered the Italian admin page with and without credentials.
- The isolated Python suite passed 621 of 625 tests. Three Caddy checks passed separately with 2.11.9. The intermittent history-cache failure at `test_taxonomy.py:85` also occurred on the unchanged baseline.
- GitHub Actions passed on [main](https://github.com/GoryNickel9/baldeddu-tv/actions/runs/50042243179), the [release tag](https://github.com/GoryNickel9/baldeddu-tv/actions/runs/50042243399) and [ARM64](https://github.com/GoryNickel9/baldeddu-tv/actions/runs/50042448332). Both Raspberry Pi services passed health and revision checks.

## 2026-12-18 — Server and app review

Compared fork `main` at `ca64dbdb` with [two main commits](https://github.com/biolend83/tubehaus/compare/cba4b294...b0904959) and [93 android-app commits](https://github.com/biolend83/tubehaus/compare/41355ad3...bab0e06f), including eight merges. The latest [stable releases](https://github.com/biolend83/tubehaus/releases) are still server 2.10.0 and app 2.9.0. The app branch declares 3.0.0 in development. No changes were integrated. The proposals below await approval.

### Server and web

| Source | Finding and recommendation |
| --- | --- |
| main · [new report on SABR](https://github.com/biolend83/tubehaus/issues/513#issuecomment-7824526288) · fork `ca64dbdb` | **Playback, reproduced offline.** The helper caches a refused player response for four hours. A missing player response also suppresses the server's immediate retry after an address change. Give failed sessions a shorter lifetime and allow one explicit retry after a confirmed change. Retain the 30-second limit for repeated track requests. The earlier expired-URL fix still applies. |
| main · [#576](https://github.com/biolend83/tubehaus/issues/576) · fork `ca64dbdb` | **Shorts, reproduced in standard ranking.** With seed 42, four subscription candidates and one popular candidate from a channel scored −4, the fourth position showed that channel. An explicit block and the personalized ranking each excluded it. Apply the same negative-score threshold before drawing popular items. Test bare IDs separately and preserve the fork's Takeout filters, topic scores and audio selection. |
| main · [#588](https://github.com/biolend83/tubehaus/pull/588) · `b0904959` | **Security, configuration-dependent.** Both Compose stacks already pass the proxy settings. Flisk manifests omit them. Clarify that only public proxy hops visible to Caddy count and every counted hop must be mandatory. Overcounting can invalidate client IP limits. Add a private-gateway regression test. The deployed route was not inspected. |
| main · [#578](https://github.com/biolend83/tubehaus/issues/578) · fork `ca64dbdb` | **Compatibility.** An ES2019 parser rejects optional chaining in the startup modules `i18n.js` and `main.js`. Check the shell, library and player on [webOS 6](https://webostv.developer.lge.com/develop/specifications/web-api-and-web-engine) before offering a legacy bundle. No TV test ran. |

### Common code, Android and desktop

| android-app source | Finding and recommendation |
| --- | --- |
| [`87901b93`](https://github.com/biolend83/tubehaus/commit/87901b93) | **Privacy and playback.** The fork keeps the in-memory incognito flag across profile changes. Reset it on an actual switch and preserve each profile's history setting. The same commit offers Auto on playback errors. Test the existing `playWith` path on phones and TV with a failing forced method. |
| [#586](https://github.com/biolend83/tubehaus/pull/586) `d62e4882` and [#583](https://github.com/biolend83/tubehaus/pull/583) `22e3e31a` | **Navigation.** The fork's TV page lacks a key per destination. Its pager marks a cancelled initial load as started. Test two consecutive searches, Back, channel tabs and leaving a loading list. Adapt these fixes independently of the 3.0 redesign. |
| [`88f4e824`](https://github.com/biolend83/tubehaus/commit/88f4e824) | **Desktop stability.** The fork closes QuickJS directly. Upstream schedules closure on the engine thread after pending work. Reproduce shutdown with active jobs before adopting the change. No local crash was observed during this review. |
| [#581](https://github.com/biolend83/tubehaus/pull/581) `ea910509` | **Video audio.** Upstream infers silence from a small Opus track relative to a dub. File size alone cannot prove silence. Keep manual and original audio choices on videos and Shorts until multilingual tests cover false positives. |
| [Playback engine](https://github.com/biolend83/tubehaus/commit/54cf5a0d) `74432631`, `d0f1610f`, `173472a9`, `7c79a7fb`, `9c86e1a9`, `acb6a31b` | **Recovery and startup.** Evaluate app-side cut-off detection separately from concurrent client requests, new visitor handling and combined media requests. Test expired URLs, live video, selected audio and fallback before changing SABR. |
| [Android networking](https://github.com/biolend83/tubehaus/commit/d5415288) `d5415288`, `e07946f6`, `40af8a59` | **Performance.** Measure startup, wasted traffic, battery and peak heap before enabling Cronet, extra Shorts downloads or a larger heap. The fork already prepares adjacent streams and adapts memory use. Four-row pagination shipped in 1.0.30. Server read-ahead stays disabled. |
| [TV sign-in](https://github.com/biolend83/tubehaus/commit/6504248e) `6504248e`, `dd79ef03`, `78cecf37`, `67c27f82`, `3a689958` | **Features.** Keep TV sign-in separate until token storage is isolated per profile. Evaluate channel and charging options for smart downloads, native app chat, simple mode and TV screens individually. The web chat fix and seek controls shipped in 1.0.30. |

### Evidence and limits

The [TubeHaus advisories](https://github.com/biolend83/tubehaus/security/advisories) were unchanged. The GitHub Maven and Python advisory updates since December 17 did not match the direct dependencies checked. Dependabot alerts are disabled on the fork. The app branch adds embedded Cronet 143.7445.0. Keep the fork's OkHttp 5.5.1 and the Media3 1.11.1 shipped in Android 1.0.23. The server image uses unpinned tools, so source inspection cannot establish installed versions.

An isolated export of `ca64dbdb` passed 47 Python tests including Caddy 2.11.9, proxy settings, library access, Shorts and imports, plus 19 Node tests covering SABR, audio, preload, links, history, recommendations and TV exit. Separate simulated-clock checks reused a refusal at 14,399,999 ms and fetched again at 14,400,000 ms. After a missing response, the immediate retry and the retry at 29,999 ms made no additional fetch. The next fetch occurred at 30,000 ms. These checks used synthetic data. No live playback, network rotation or app build ran.

## 2026-12-19 — SABR, video playback and dependency review

Reviewed [one main commit](https://github.com/biolend83/tubehaus/compare/b0904959...d7545696) and [five android-app commits](https://github.com/biolend83/tubehaus/compare/bab0e06f...d9018525). TubeHaus [stable releases](https://github.com/biolend83/tubehaus/releases) remain server 2.10.0 and app 2.9.0. All changes below are in development. The fork's [Android 1.0.25](https://github.com/GoryNickel9/baldeddu-tv/releases/tag/app-v1.0.25) is at `f6a3d57d`. Tests used an isolated export of [origin/main at 00daae14](https://github.com/GoryNickel9/baldeddu-tv/commit/00daae14997791a68fe9cf95662bca6ab98eae8f), three commits ahead of local `main` at `ca64dbdb`. No integration was approved or applied. Earlier open items remain pending.

### Security and compatibility

[Node.js](https://nodejs.org/en/blog/vulnerability/december-2026-json-parse-vulnerability) and [GHSA-x786-6gw9-p85p](https://github.com/advisories/GHSA-x786-6gw9-p85p) identify a critical JSON parsing flaw in Node 26 before 26.15.1. The standard and public Compose files and the Flisk manifest reference [bgutil latest](https://hub.docker.com/r/brainicism/bgutil-ytdlp-pot-provider/tags). Both published image configurations reported Node 26.10.0 on December 19 (AMD64 manifest `e19ed26b0ea9`, ARM64 `27260e217704`). The [build workflow](https://github.com/Brainicism/bgutil-ytdlp-pot-provider/blob/2.0.2/.github/workflows/release.yml) assigns latest to the Node image. For deployments using that service, verify the running version, test live playback and pin an image with Node 26.15.1 or later in the 26.x line. The homelab Compose file has no bgutil service. No running image or external exposure was verified. CI uses Node 22 and local checks used 24.19.0, both outside the affected range.

[TubeHaus advisories](https://github.com/biolend83/tubehaus/security/advisories) were unchanged. Dependabot alerts remain disabled on the fork. The other Maven, Python, Go and npm advisory updates checked did not match the direct dependencies reviewed. The maintainer [confirmed the Chromium 85 baseline](https://github.com/biolend83/tubehaus/issues/578#issuecomment-7865752197) for the web app. Support for webOS 6 remains undecided.

### Changes awaiting approval

| Branch and source | Evidence and recommendation |
| --- | --- |
| main · [`d7545696`](https://github.com/biolend83/tubehaus/commit/d754569621f2603f6f01ab04b8464c948d7a87e2) | **Playback recovery.** This [follow-up to #513](https://github.com/biolend83/tubehaus/issues/513#issuecomment-7865741301) addresses the two failures reproduced on December 18. Expire refused sessions after two minutes. Upstream lets every explicit lookup bypass the 30-second wait. In the fork, adapt `player-options.mjs` to allow a single immediate retry after a confirmed address change. Preserve track throttling, concurrent request sharing and the fast path. |
| android-app · [#614](https://github.com/biolend83/tubehaus/pull/614) `ff1d62cc` | **Video playback.** Add a playback method selector under Quality alongside the proposed Auto button on error. Use the player's position only for the same video and keep paused playback paused. Preserve the fork's saved queue and cross-device resume from 1.0.25. |
| android-app · [#591](https://github.com/biolend83/tubehaus/pull/591) `b85d1959` | **Navigation.** Extend the pending #583 review. A cancelled retry leaves an empty list marked as started in the fork. Propagate cancellation, restart an empty list on return and restore channel headers with cached lists. Check tab errors and Back on a device. |
| android-app · [#616](https://github.com/biolend83/tubehaus/pull/616) `d9018525` | **Video durations.** Accept dotted Indonesian durations in the common video parser and badge filter. The fork's new web playlist total uses numeric seconds and does not fix app parsing. Keep existing colon and plain-second handling. |
| android-app · [#592](https://github.com/biolend83/tubehaus/pull/592) `7178fb11` | **Completed in 1.0.30** with #544. Previous restores the playlist and restarts finished videos. |

### Offline checks

- All 45 selected Python tests and 28 Node tests passed on `00daae14`, including SABR, live DVR, Shorts, audio, Takeout, playlist duration, watch progress, chat and library access.
- With a simulated clock, the upstream helper fetched again at 120 seconds after a refusal and immediately on an explicit lookup after a missing response. The fork reused both failures. Both helpers shared concurrent requests, retained successful sessions for four hours and throttled track retries for 30 seconds.
- JVM probes used extracted Kotlin functions with stubbed dependencies. Switching playback methods with the previous video's position at 73 seconds passed 73 to the fork and no explicit position upstream. Only upstream preserved pause. A cancelled empty retry left `started` true in the fork and false upstream. The fork returned zero for `15.59` and `1.02.03`. Upstream returned 959 and 3,723 seconds. No app build, device test, live network rotation or deployment ran.

## 2026-12-19 — Baldeddu TV 1.0.26

[Baldeddu TV 1.0.26](https://github.com/GoryNickel9/baldeddu-tv/releases/tag/app-v1.0.26) includes the six changes below on top of `00daae14`. This section supersedes the corresponding December 18 and 19 proposals. All other decisions remain unchanged.

| Branch and source | Adaptation in the fork | Regression coverage |
| --- | --- | --- |
| main · [#513 follow-up](https://github.com/biolend83/tubehaus/commit/d7545696) `d7545696` | Expire refused SABR sessions after 120 seconds and successful sessions after four hours. Allow one immediate retry after confirmed WARP rotation. Keep the 30-second delay for repeated track failures. | Session boundaries, simultaneous requests, retry after rotation, failed rotation and repeated errors. |
| android-app · [#548](https://github.com/biolend83/tubehaus/pull/548) `8d53d2b5` | Save each profile before switching, recover interrupted changes and cancel stale sync requests. Clear prior Home, Shorts, search and window state. Preserve the fork's separate reminders, statistics IDs, Takeout handling and recommendation filters. | File failures, interrupted switches, late network responses, Home snapshots and multiple windows. |
| android-app · [`87901b93`](https://github.com/biolend83/tubehaus/commit/87901b93) | End incognito only on a successful profile change. Offer Auto on the playback error screen on phones and TV when a forced method fails. | Successful, failed and same-profile switches. |
| android-app · [#614](https://github.com/biolend83/tubehaus/pull/614) `ff1d62cc` | Offer the playback method under Quality. Keep pause and the current position when changing methods on the same video. Otherwise consult the current video's synced position. Preserve the saved playlist. | Playing, paused and failed video loads with a previous video still in the player. |
| android-app · [#547](https://github.com/biolend83/tubehaus/pull/547) `152fc690` | Track the folder of each saved video in the shared device index. Keep unavailable drives in the index, preserve captions and avoid overwriting existing files or directories during moves. Downloads remain device-wide. | Folder migration, multiple windows, duplicate names, unavailable storage, rollback, cancellation and exports. |
| main · [#576](https://github.com/biolend83/tubehaus/issues/576) · local fix based on `00daae14` | Exclude channels scored −3 or below from the standard Shorts discovery slot. Keep personalized scoring and explicit blocks intact. A bare ID alone supplies no channel score. | Fourth position with scores −4, −3 and −2 and an explicit block. |

### Validation before publication

- The Linux run passed 644 of 647 Python tests. All three skipped proxy tests passed separately with Caddy 2.11.9. The invite permission check that failed on Windows passed on Linux.
- The development checkout passed 78 Node tests. The isolated release checkout passed all 60 Node tests, the strict localization check for 807 keys and 17 targeted server tests. A simulated clock verified the integrated SABR helper's two cache lifetimes, shared concurrent requests, rotation retry and track throttling.
- On Windows, the isolated release passed 247 Android tests and 260 desktop tests. Android skipped one permission test and desktop skipped two. All 32 profile storage and download tests passed under Linux with JRE 21, including both permission cases.
- The signed Android APK reports version 1.0.26 and code 20. Its signing certificate matches the 1.0.25 APK. Instrumentation tests compiled. Physical device testing and live WARP rotation remain unverified.

## 2026-12-19 — Published in Baldeddu TV 1.0.27

[Release app-v1.0.27](https://github.com/GoryNickel9/baldeddu-tv/releases/tag/app-v1.0.27) and both Raspberry Pi images use [`300c40ea`](https://github.com/GoryNickel9/baldeddu-tv/commit/300c40eac6ec6c4d7a5e5c8b447bd74eefcda03a). The signed Android APK has version code 21. The server API remains at 2.9.0. These five changes originated in the fork. Compare future TubeHaus changes by behavior even if their commit IDs differ.

| Area | Shipped behavior | Regression coverage |
| --- | --- | --- |
| Web playback and DASH | Skip optional AVC index requests when the browser confirms a supported, indexed VP9 or AV1 track and the server verifies it. Retry the standard manifest on codec rejection. Bound stalled Shorts preloads and show Play after blocked autoplay without muting the video. | DASH compatibility, preload cancellation, startup timeouts and autoplay. |
| Android TV layout | Keep touch navigation below 600 dp on the shorter side of a touch window, including landscape. Retain the saved TV preference and allow remote-only devices at any resolution. | Layout threshold tests and Home rotation on an Android 16 emulator. |
| Browser diagnostics | Separate failed starts and timeouts from successful starts. Report observed phases through the first frame only with statistics enabled and server support. | Event validation, deduplication, older servers and playback in Chromium with Shaka. |
| Interest cache | Keep only the latest catalog and history cache entry per path. Detect atomic replacements even when timestamps and sizes match. | Reused file identifiers and 100 consecutive catalog replacements on Linux. |
| SponsorBlock | The web image takes its reporting version from `app.version` in `gradle.properties`. Unpackaged sources use `BaldedduTV/dev`. | Packaging tests and the deployed web module reporting 1.0.27. |

See the [release checks and synthetic DASH benchmark](RELEASE-1.0.27.md). [Android](https://github.com/GoryNickel9/baldeddu-tv/actions/runs/50491219535), [server and web](https://github.com/GoryNickel9/baldeddu-tv/actions/runs/50491219576) and [ARM64](https://github.com/GoryNickel9/baldeddu-tv/actions/runs/50491378359) passed. Both deployed containers reported the release revision and passed their health checks.

## 2026-12-19 — Published in Baldeddu TV 1.0.28

[Release app-v1.0.28](https://github.com/GoryNickel9/baldeddu-tv/releases/tag/app-v1.0.28) and both Raspberry Pi images use [`eb8db37a`](https://github.com/GoryNickel9/baldeddu-tv/commit/eb8db37a5860765222a4b6f8a1efb6030046fb38). The signed Android APK has version code 22. The server API remains at 2.9.0. These six changes close the corresponding December 18 and 19 proposals, including the navigation items left open after 1.0.27.

| TubeHaus source | Shipped behavior | Regression coverage |
| --- | --- | --- |
| android-app · [`1283537a`](https://github.com/biolend83/tubehaus/commit/1283537a) | Android keeps the manually selected resolution when stream URLs refresh for the same video. Auto and a different video restore the configured limit. | Media3 track selection on Android 16, including paused playback. |
| android-app · [`68dcbcac`](https://github.com/biolend83/tubehaus/commit/68dcbcac) | The full-screen seek bar clears the system gesture area. A drag starting in that area does not seek. | Gesture boundary tests on Android and desktop. |
| android-app · [#583](https://github.com/biolend83/tubehaus/pull/583) `22e3e31a` and [#591](https://github.com/biolend83/tubehaus/pull/591) `b85d1959` | Returning to a list resumes interrupted loads and retries. The app discards late results and restores the channel header with cached tabs. | Nine pager tests per platform cover cancellation, retry, pagination and binding the restored screen's loader. |
| android-app · [#586](https://github.com/biolend83/tubehaus/pull/586) `d62e4882` (issue #585) | Each TV destination has its own state. Back restores the previous search and the Search menu reopens the current query. | Two consecutive searches, Back and menu navigation in desktop Compose. |
| android-app · [#616](https://github.com/biolend83/tubehaus/pull/616) `d9018525` | The shared parser and badge filter accept Indonesian durations such as `15.59` and `1.02.03`. Existing colon and plain-second parsing still work. | Valid durations, unrelated badges, mixed separators and out-of-range dotted fields. |
| main · [#518](https://github.com/biolend83/tubehaus/pull/518) `845ae9f4` | Only POSIX systems check mode `0600` on the invite file. Windows still checks reservation recovery and invite reuse. | Password and SSO invite tests on Windows and Linux. Server behavior is unchanged. |

See the [local checks and device limits](RELEASE-1.0.28.md). [Android](https://github.com/GoryNickel9/baldeddu-tv/actions/runs/50495771834), [server and web](https://github.com/GoryNickel9/baldeddu-tv/actions/runs/50495771894), [ARM64](https://github.com/GoryNickel9/baldeddu-tv/actions/runs/50495886183) and the [release tag](https://github.com/GoryNickel9/baldeddu-tv/actions/runs/50496421169) passed. The published APK matched the signed build and upgraded 1.0.27 in place on an Android 16 emulator. Both containers passed health checks. Local and public endpoints reported the expected web version and revision.

The [main change](https://github.com/biolend83/tubehaus/compare/d7545696...d3407b99) only updates TubeHaus packages and documentation. Of the [three app commits](https://github.com/biolend83/tubehaus/compare/d9018525...1283537a), two shipped in 1.0.28. [#617](https://github.com/biolend83/tubehaus/pull/617) `8169462c` only adjusts timing in `KeyScrollTest`. Review it with desktop keyboard scrolling if that feature is ported.

## 2026-12-19 — Published in Baldeddu TV 1.0.29

[Release app-v1.0.29](https://github.com/GoryNickel9/baldeddu-tv/releases/tag/app-v1.0.29) and both Raspberry Pi images use [`8e513e43`](https://github.com/GoryNickel9/baldeddu-tv/commit/8e513e430e0625607917ebb018377dea3f0b007c). The signed Android APK has version code 23. The server API remains at 2.9.0. All five ports below came from TubeHaus `android-app`.

| TubeHaus source | Shipped behavior | Regression coverage |
| --- | --- | --- |
| [#523](https://github.com/biolend83/tubehaus/pull/523) `6c97032f` | A failed background task no longer cancels other work or freezes the screen. Leaving the screen cancels its tasks. The profile chooser reports save failures, unreadable cache files are treated as missing and failed screenshots or download moves release the controls. | Compose redraws, sibling tasks, cancellation on disposal, unreadable files and profile switching. |
| [#542](https://github.com/biolend83/tubehaus/pull/542) `f8ce0e88` | Retry reloads video details without restarting playback. Closing or reopening the video discards stale results. The fork's related-video filters still apply. | Four tests cover retry, closing the player, reopening the same video and a late failure after switching videos. |
| [#540](https://github.com/biolend83/tubehaus/pull/540) `2b8b6303` | Eligible video requests use only mirrors listed in the Google Video URL. Connection failures and 5xx responses trigger failover. A second request can start after two seconds without a response. Byte ranges are preserved. Requests with credentials, cookies or an explicit Host header stay on the original path. | 22 local network tests cover delays, refusals, cancellation, partial responses and credential handling. |
| [#549](https://github.com/biolend83/tubehaus/pull/549) `75cda7aa` | On TV, Up and Down leave text fields. Left and Right still move the cursor. This includes the fork's category, statistics and DeArrow fields. | Desktop Compose focus tests and simulated key presses between fields on Android 16. |
| [#559](https://github.com/biolend83/tubehaus/pull/559) `6de24aaa` | When Android cannot open a folder picker, the app explains why the download destination cannot change and keeps the existing folder. | File and folder picker messages checked in every supported language. The emulator had a folder picker. |

See the [local checks and limits](RELEASE-1.0.29.md). [Android](https://github.com/GoryNickel9/baldeddu-tv/actions/runs/50499907974), [ARM64](https://github.com/GoryNickel9/baldeddu-tv/actions/runs/50500050904) and the [release tag](https://github.com/GoryNickel9/baldeddu-tv/actions/runs/50500764644) passed. The published APK matched the signed build and upgraded 1.0.28 in place on an Android 16 emulator. Both containers passed their health checks. The local and public endpoints served the release revision.

### TubeHaus changes reviewed after app-v3.0.0

On [main](https://github.com/biolend83/tubehaus/compare/d3407b99...41edb3dc), #620 (`69f19113`) reorganizes documentation and updates the proxy tests to read the new files. #623 (`41edb3dc`) removes a duplicate warning. Neither changes runtime behavior. On [android-app](https://github.com/biolend83/tubehaus/compare/1283537a...ab535258), #618 (`ab535258`) replaces the Hindi language name `हिन्दी` with the greeting `नमस्ते`. Keep the fork's language name.

## 2026-12-19 — Published in Baldeddu TV 1.0.30

[Release app-v1.0.30](https://github.com/GoryNickel9/baldeddu-tv/releases/tag/app-v1.0.30) and both Raspberry Pi images use [`8ce1bf4e`](https://github.com/GoryNickel9/baldeddu-tv/commit/8ce1bf4ee359fc6e2c3fd0f20ab1dcf2021b5216). The signed Android APK has version code 24. The server API remains at 2.9.0.

| TubeHaus source | Shipped behavior | Regression coverage |
| --- | --- | --- |
| main · [#530](https://github.com/biolend83/tubehaus/pull/530) `b89463bd` | For an audio seek past the start, SABR requests the lowest-bitrate video-only track alongside the selected audio and discards the picture. Startup stays audio-only. If the first read stalls for eight seconds, the server retries with audio alone. | Track selection, missing video, timeout and concurrent requests. On the Pi, both final seeks returned the expected bytes. First-byte times varied from 2.20 to 52.16 seconds. Monitor stalls separately from the completed port. |
| main · [#554](https://github.com/biolend83/tubehaus/pull/554) `c3f63e0c` | Calm mode keeps the web chat control visible. A late live response clears the unavailable message, including after returning from the mini player. Closing chat stops polling. Hiding comments still hides chat. | Live and replay requests, delayed metadata, stale responses, navigation and calm-mode layout rules. Native app chat is a separate feature. |
| android-app · [#546](https://github.com/biolend83/tubehaus/pull/546) `bab0e06f` | Grids request the next page four rows from the end. Another request waits until the new page enters view. The loading indicator does not count as a page. | Single and multiple columns, rotation, short pages and repeated requests. |
| android-app · [#544](https://github.com/biolend83/tubehaus/issues/544) `d7f7a602` and [#592](https://github.com/biolend83/tubehaus/pull/592) `7178fb11` | With the option enabled, Previous in the first three seconds returns to the prior video and restores its playlist and repeat setting. Finished or nearly finished videos restart. A manual queue takes precedence. The option defaults to off. | Ten playback tests cover the time boundary, resume, restart, queue order, saved lists and closing the player. |
| android-app · [#545](https://github.com/biolend83/tubehaus/issues/545) `d7f7a602` | Double-tap seek on touch screens supports 10, 15, 20 or 30 seconds. The default is 10 seconds. Remote-control arrows keep their existing interval. | Repeated taps, direction, playback bounds, invalid settings and translated labels. |

See the [local tests and Raspberry Pi measurements](RELEASE-1.0.30.md). GitHub checks passed for [server and web](https://github.com/GoryNickel9/baldeddu-tv/actions/runs/50505904640), [Android](https://github.com/GoryNickel9/baldeddu-tv/actions/runs/50505904618), [ARM64](https://github.com/GoryNickel9/baldeddu-tv/actions/runs/50506013575) and the [tag](https://github.com/GoryNickel9/baldeddu-tv/actions/runs/50506490010). The published APK matched the signed build and upgraded 1.0.29 in place on an Android 16 emulator. Both containers passed their health checks. Local and public endpoints served the release revision.

## 2026-12-20 — TubeHaus app 3.0.1 and server development

The fork's [history-only merge](https://github.com/GoryNickel9/baldeddu-tv/commit/9a2c4943) kept the tree of `8a7f1813`. The table covers [10 main commits](https://github.com/biolend83/tubehaus/compare/41edb3dc...96fcd1fa) and [9 android-app commits](https://github.com/biolend83/tubehaus/compare/ab535258...8fda389d). [App 3.0.1](https://github.com/biolend83/tubehaus/releases/tag/app-v3.0.1) ends at `f752e839`. The stable [server 2.10.0](https://github.com/biolend83/tubehaus/releases/tag/v2.10.0) is unchanged. All new server and web changes are development work. No port or merge approved.

| Branch and SHA | Status | Impact and checks before adoption |
| --- | --- | --- |
| android-app `836029bb` | Published in 1.0.33 | Android media controls (#631, #633). Media3 now grants playback commands and Like. |
| android-app `6044c70b` | Published in 1.0.33 | Library startup (#626, #629). Background processing and a single automatic pull preserve manual sync. |
| main `095af10c` | Published in 1.0.33 | Streaming connections (#642). An unreachable host now triggers a bounded retry on alternate hosts. |
| main `cfe540f2` | Medium · pending · input validation | [Cast and watch parties](https://github.com/biolend83/tubehaus/pull/625). Check invalid playback times and expire absent members before counting room capacity. Test rejoining a full room and account isolation. |
| main `96fcd1fa` | Medium · partial · recommendations | [Shorts variety](https://github.com/biolend83/tubehaus/issues/576). The fork already filters skipped channels in discovery and has a separate personal ranking path. Evaluate topic diversity and negative keywords against both paths, including duplicate IDs, sparse lists and Takeout filters. |
| android-app `d30264b3` | Medium · pending · functionality | [Hidden channels](https://github.com/biolend83/tubehaus/pull/630). The fork keeps separate preferences for videos and Shorts. Test undo, profile isolation and cross-device changes before sharing a single block list. |
| main `050e4db8` | Low · pending · web | Show the full Shorts title on hover. |
| android-app `f372381b` | Low · pending · usability | Keep the Shorts subscription button on one line (#638). Test long translations and TV focus. |
| android-app `8fda389d` | Development · no direct port | [Shorts preload](https://github.com/biolend83/tubehaus/pull/641) follows 3.0.1. The fork prefetches stream information and lacks the player preload method this patch forwards. Keep its current behavior. |
| android-app `83f75636`, `abd2fc90`, `f752e839` and main `6f368f98` | No action | Simple mode is absent. The fork already reads app.version and maintains independent release metadata. |
| main `1db78099`, `381c7cea`, `32598860`, `93f940ec` | Excluded | Public multi-server workers and the x86 Whisper fallback do not apply to the ARM64 Pi. Music stays excluded. |

[TubeHaus advisories](https://github.com/biolend83/tubehaus/security/advisories) remain unchanged. No match among the reviewed GitHub advisories updated since December 19 and the direct dependencies checked. Dependabot alerts are disabled. Running container versions and transitive dependencies were not verified. The maintainer repeats the warning about unofficial downloads in the release notes.

Baseline on `9a2c4943` passed 20 Python tests for streaming, Shorts and account boundaries and five Node test files for safe links, audio, Home, Shorts and Takeout. These checks cover the fork before any port. No Android device or Raspberry Pi tests ran.

## 2026-12-21 — Development changes since the December 20 review

Compared Baldeddu TV [`1ff8ebba`](https://github.com/GoryNickel9/baldeddu-tv/commit/1ff8ebba) with [13 main commits](https://github.com/biolend83/tubehaus/compare/96fcd1fa...07f8e138) and [6 android-app commits](https://github.com/biolend83/tubehaus/compare/8fda389d...3a153995). The stable [server 2.10.0](https://github.com/biolend83/tubehaus/releases/tag/v2.10.0) and [app 3.0.1](https://github.com/biolend83/tubehaus/releases/tag/app-v3.0.1) are unchanged. All new changes below are in development. No port or merge approved.

| Branch and SHA | Status | Impact and checks before adoption |
| --- | --- | --- |
| android-app `3e38494b` | Published in 1.0.33 | Post-live playback (#454, #659). The device retries unplayable replays after checking for a saved copy. |
| android-app `086b12d5` | Published in 1.0.33 | Subscription feeds (#626, #658). Matching requests share a read. Weak devices limit parallel reads and defer live tabs. |
| main `0930e47d` | Medium · pending · compatibility | [#643](https://github.com/biolend83/tubehaus/issues/643) and [#647](https://github.com/biolend83/tubehaus/issues/647) move login and signup routes outside the auto-auth block and retry an unavailable backend for up to 10 seconds. The home stack defaults to auto, which already serves those routes. Check each auth mode, access controls, restart recovery and duplicate writes before changing Caddy. |
| main `924880a7` and android-app `3a153995` | Review with #667 · recommendations | [#662](https://github.com/biolend83/tubehaus/pull/662) and [#663](https://github.com/biolend83/tubehaus/pull/663) share individual hidden videos across devices. The fork keeps browser state locally and separates video and Shorts preferences in the app. [#667](https://github.com/biolend83/tubehaus/pull/667) has since merged upstream and covers failed writes, reloads and import counts. Test undo, profiles, Takeout round trips and older servers separately from hidden channels. |
| main `24f56610` | Conditional · TV compatibility | [#578](https://github.com/biolend83/tubehaus/issues/578#issuecomment-7907567945) targets webOS 5/6. If needed, generate older-browser scripts from the fork's own web sources. Check login, playback, remote navigation and notifications on a TV. Exclude upstream generated assets and Music. |
| main `a730e4ff` | Low · pending · web | [Fullscreen pinch zoom](https://github.com/biolend83/tubehaus/commit/a730e4ff) would add a two-finger gesture. Verify it leaves single-finger seek, Shorts and the mini player alone. |
| main `fb4fdb56`, `625a7087`, `5100e74f`, `24122a00`, `3ec3ea64`, `07f8e138` | No action · deployment | Worker limits, public signup, usage reporting, account storage and deletion, and public proxy reloads target a different deployment. Keep the home server's account and library boundaries. |
| main `7bfc85a3`, `d04030f1`, `72bd8697` | No action | Keep the fork's server selection and documentation. These changes promote the upstream hosted service. |
| android-app `30cf1d7e`, `63b26963`, `06b679d5` | Excluded | The desktop filter matched changed paths, including tests. None enters the candidate list. |

The [#642 reporter](https://github.com/biolend83/tubehaus/issues/642#issuecomment-7886047173) saw 17 of 39 successful starts without WARP before the patch and 30 of 39 after it. The original build with WARP reached 39 of 39. These external results leave the Pi impact open. Baldeddu TV shipped `095af10c` in 1.0.33. The external figures are not measurements of this installation.

[TubeHaus advisories](https://github.com/biolend83/tubehaus/security/advisories) were unchanged. The GitHub advisory updates since December 20 showed no match to the direct runtime dependencies checked. [GHSA-9239-v992-p74f](https://github.com/advisories/GHSA-9239-v992-p74f) lists npm tar 8.0.0 as the first patched version. The TV packaging workflow installs the webOS CLI. Check its resolved dependencies before packaging. Dependabot alerts are disabled and no installed transitive version was verified.

Baseline on `1ff8ebba` passed 48 Python and 21 Node tests covering live feeds, streaming, Shorts, account access, Takeout, notifications, preferences, playback history and web startup. No proposed changes were applied. No Android, TV or Raspberry Pi tests ran.

## 2026-12-22 — Web Shorts, server memory and playback

Compared Baldeddu TV [`1ff8ebba`](https://github.com/GoryNickel9/baldeddu-tv/commit/1ff8ebba) with [12 main commits](https://github.com/biolend83/tubehaus/compare/07f8e138...c331ce13) and [8 android-app commits](https://github.com/biolend83/tubehaus/compare/3a153995...1e5e9f4e). The [stable releases](https://github.com/biolend83/tubehaus/releases) remain server 2.10.0 and app 3.0.1. All changes below are in development. No port or merge approved.

| Branch and SHA | Status | Impact and checks before adoption |
| --- | --- | --- |
| main `4bad2d5a` | Published in 1.0.35 · Shorts | [#679](https://github.com/biolend83/tubehaus/pull/679). The web player checks the channel before playing queued Shorts and when delayed author data arrives. |
| main `f889041d` | Published in 1.0.35 · server memory | [Cache changes](https://github.com/biolend83/tubehaus/commit/f889041d8887268a96bf66af8ab6fd16b0aa8e3a). The fork adopted the channel, video, public feed and topic cache limits only. |
| main `f889041d` | Conditional · TV compatibility | [#684](https://github.com/biolend83/tubehaus/issues/684#issuecomment-7946420571). Consider native HLS on LG webOS with Shaka fallback after 25 seconds. Verify 4K, audio languages and live playback on hardware. Exclude the unrelated radio change. |
| main `17093003` | Medium · ready for review · sync | [#667](https://github.com/biolend83/tubehaus/pull/667) merged upstream. This clears the December 21 hold on #662 and #663. Evaluate all three together. The fork lacks the shared hidden-video list. Test failed restores, pending writes during library reload, the 5,000-item limit, profile separation and Takeout counts. |
| main `c331ce13` | Medium · pending · saved videos | [#555](https://github.com/biolend83/tubehaus/issues/555#issuecomment-7946894371). The fork can play a saved file once metadata arrives. Save local details and thumbnails so its page also opens when YouTube is unavailable. Test deletion, account boundaries and storage quotas. Keep offline search separate. |
| main `c331ce13` | Optional · web and accounts | Evaluate [mini player continuity](https://github.com/biolend83/tubehaus/issues/688), [screen-based quality limits](https://github.com/biolend83/tubehaus/issues/561) and [shared playlists](https://github.com/biolend83/tubehaus/issues/668) separately. Preserve manual quality, Shorts resolution and queue state. Review invitations, revocation and account isolation before enabling collaboration. |
| main `4c081341` | Low · pending · mobile web | [#693](https://github.com/biolend83/tubehaus/pull/693). The fork still scales the glow horizontally and uses a fixed header group. Check long server names and account access on narrow screens. |
| main `28796963`, `5df0ee97`, `014dddde`, `98a48df1`, `064b0bf6` | No action | Worker deployments, issue triage and upstream documentation do not change home playback. |
| main `03bced4a`, `cc1d206f` | Excluded | Music only. |
| android-app `b85bf665`, `711ea122`, `e4c9ea27`, `d3fe7a09`, `a60fcebf`, `d6fafd86`, `62d3151b`, `1e5e9f4e` | Excluded | All eight matched the desktop rule, including commits touching only tests for that platform. |

The [upstream engine check #691](https://github.com/biolend83/tubehaus/issues/691) reported failures for streams, Shorts, alternate audio and offline retrieval. The check found no better client configuration. Verify on the home network before changing playback. These failures have not been reproduced on the fork.

[TubeHaus advisories](https://github.com/biolend83/tubehaus/security/advisories) remain unchanged. The [Docker Engine advisory](https://github.com/moby/moby/security/advisories/GHSA-7cfq-22r6-qp73) covers registry trust during image pulls. Check the Pi's daemon version before the next deployment. Upstream fixed this in 29.8.2. The installed version and any distribution backport are unknown. No direct application dependency match surfaced in the reviewed GitHub updates. Dependabot alerts remain disabled and transitive dependencies were not verified.

On the unchanged fork, 85 Python tests passed and one glibc-only test was skipped on Windows. All 45 Node tests passed. Coverage included caches, feeds, playback, SABR, audio, Shorts, Takeout, notifications, playlists and access controls. The separate Shorts simulation used a mock player. No device, live network playback or Raspberry Pi tests ran.

## 2026-12-22 — Initial validation before 1.0.35

Both changes were first tested against `1ff8ebba` and shipped in [1.0.35](https://github.com/GoryNickel9/baldeddu-tv/releases/tag/server-v1.0.35). The measurements below describe the initial trials.

The full path and PR note check also supersedes earlier classifications for main `7f42cade` and android-app `83f75636`, `da1e8b5e`, `8fda389d`. The desktop exclusion applies to all four. Keep them out of future proposals.

| Branch and SHA | Status | Scope |
| --- | --- | --- |
| main `4bad2d5a` | Published in 1.0.35 | Web Shorts check queued and resolved authors against the library. Blocking a channel removes its slides and stops stale playback. Explicit links and the channel's own list remain available. Seven tests cover delayed metadata, cancellation, blocked queues, personal recommendations and fallback pages. |
| main `f889041d` | Cache changes published in 1.0.35 | The server keeps 40 serialized channel pages and at most 400 video bodies within 96 MiB. Oversized responses bypass storage. Public feed timestamps and topic results prune at 2,000 and 60 entries. Four regression tests cover eviction, replacement and data isolation. The release excludes LG playback (#684) and radio (#687). |

### Raspberry Pi 5 cache measurements

Three isolated processes per version ran on ARM64 with Python 3.13.5. Each used the fork's channel lookup and video insertion functions with synthetic responses. Each loaded 64 different 649,904-byte pages, revisited the last 16 four times then the oldest eight once, and inserted 192 video responses of about 700 KiB. No production cache, network requests or user data were involved.

| Median per run | Before | Initial cache changes |
| --- | ---: | ---: |
| Peak process RSS | 311.5 MiB | 136.9 MiB |
| CPU time | 0.705 s | 1.576 s |
| Cached channel lookup | 0.0011 ms | 5.4101 ms |
| Repeat channel hits | 72/72 | 64/72 |
| Video entries retained | 192 | 140 |

The synthetic workload used 56% less peak memory. Decoding JSON on hits costs CPU and older pages may require another request. These figures do not predict production latency or total server memory. Feed and topic eviction were unit-tested separately.

The Raspberry runs Docker Engine 29.10.1, above the [29.8.2 fix](https://github.com/moby/moby/security/advisories/GHSA-7cfq-22r6-qp73). For [#691](https://github.com/biolend83/tubehaus/issues/691), the last 24 hours of server logs showed no matching bot challenge or SABR failure. One 403 was outside the identified engine lines. No live playback or device reproduction was attempted.

Validation on Windows passed 655 Python tests and 94 Node tests, with five Python skips and one Node skip. Strict translations, JavaScript syntax and Git whitespace checks passed. The Python suite also reported existing file-handle warnings in the translation module.

## 2026-12-22 — Published in Baldeddu TV 1.0.33

[Release 1.0.33](https://github.com/GoryNickel9/baldeddu-tv/releases/tag/app-v1.0.33) ships the five ports below in [`a6e08c4a`](https://github.com/GoryNickel9/baldeddu-tv/commit/a6e08c4a22d00e6a6c4cdd14e6250b9762aa2d2f). The signed Android APK has version code 27 and the same signing certificate as 1.0.32. See the [release notes](RELEASE-1.0.33.md). The tag also includes [`1ff8ebba`](https://github.com/GoryNickel9/baldeddu-tv/commit/1ff8ebba), which orders channel uploads newest first and puts notification settings in the web subscription menu.

| TubeHaus commit | Behavior in Baldeddu TV |
| --- | --- |
| Android `836029bb` (#631, #633) | Media3 uses the connected controller's default commands and retains Like. |
| Android `6044c70b` (#626, #629) | Decode and merge the library off the UI thread. Combine startup pulls, allow manual sync and recheck the account, profile and local edits before applying a result. Honor remote playlist and saved-list deletions. |
| Android `086b12d5` (#658) | Share concurrent feed reads for matching subscriptions and filters. Weak devices read three channels at a time and postpone live tabs until after the first full refresh. Other devices keep the limit of eight. |
| Android `3e38494b` (#454, #659) | For a recently ended stream without a DASH index, HLS or a saved copy, retry playback on the device. Keep ongoing broadcasts and playable replays on the server. |
| Server `095af10c` (#642) | Limit each new connection to eight seconds or the caller's shorter timeout. On connection failure try up to two distinct Googlevideo alternatives from `mn`, preserving the query and byte range. HTTP errors and slow reads do not trigger this switch. |

The [deployment fix](https://github.com/GoryNickel9/baldeddu-tv/commit/1b31cfcd94a0d322c8f2d83537c40939f3224fec) changed only the publication workflow and its script. The [ARM64 run](https://github.com/GoryNickel9/baldeddu-tv/actions/runs/51070569851) recovered from a GHCR upload failure. Both containers on the Pi serve 1.0.33 from `latest` with matching registry digests. WUD monitors both. The API remains 2.9.0. Server read-ahead (#529) stays disabled.

The release build passed 316 JVM tests with one skip. Three Android 36 emulator tests passed on the debug build. The isolated release checkout passed 87 web tests with one skip. ARM64 passed 649 Python tests with three skips. The earlier Windows totals of 658 Python and 94 Node passes included local work outside the tag. The existing cold-cache concurrency test is timing-sensitive. Some runs started the last caller after the 300 ms mock request ended. Five runs with a synchronized start each fetched the video once. The original test remains unchanged.

In the emulator, four concurrent callers shared 500 synthetic feeds of 15 uploads each. With a 5 ms delay per feed and the weak-device setting, the first load took 2.08 s. Process PSS rose from 135,964 KiB to a sampled peak of 143,091 KiB. This measures the feed alone. Physical Fire TV startup, Android Auto, lock-screen controls and live playback through WARP on the Raspberry Pi still need device tests.

## 2026-12-22 — Review after 1.0.33

[Six more main commits](https://github.com/biolend83/tubehaus/compare/c331ce13...fb5f5c77) and no new Android commits. None adds a high-priority change for the current single-server installation.

| TubeHaus main | Decision for this fork |
| --- | --- |
| `20dfd11c` | Conditional. Revisit WARP startup and player errors only if the home deployment uses WARP. The running Pi has `HT_WARP=0` and no proxy configured. This is separate from the connection timeout fix in #642. |
| `44d91f03`, `37317405`, `e72af99a`, `fb5f5c77` | No action on the single Pi. These cover shared stream workers, host limits, load distribution and selection between multiple stream servers. |
| `42868cd5` (#697) | No action. The fork already directs Android users to the latest stable app release. |

## 2026-12-22 - Baldeddu TV 1.0.34 and review closure

[Release 1.0.34](https://github.com/GoryNickel9/baldeddu-tv/releases/tag/app-v1.0.34) shipped hidden video sync, undo and backup handling (#662, #667, #663), hidden channel sync (#630), invite routes (#643) and backend retries (#647). See the [release notes](RELEASE-1.0.34.md).

[History-only merge 4cd24dae](https://github.com/GoryNickel9/baldeddu-tv/commit/4cd24daee92b60ee4ec87dafa30300b680bd4ec1) recorded the 41 TubeHaus main commits through `fb5f5c77` as ancestors. Its tree matches `68f21a9d` exactly. The review also covers the 23 commits on `android-app` since `ab535258`.

## 2026-12-22 — Published in Baldeddu TV 1.0.35

[Server and web 1.0.35](https://github.com/GoryNickel9/baldeddu-tv/releases/tag/server-v1.0.35) shipped the Shorts channel filter (#679, `4bad2d5a`) and the server cache limits from `f889041d` in [`88a4006c`](https://github.com/GoryNickel9/baldeddu-tv/commit/88a4006c6d75345d5e50b91e87ad5a7f11b0c44c). Android and Android TV stayed on 1.0.34. The server API stayed on 2.9.0.

The [ARM64 build](https://github.com/GoryNickel9/baldeddu-tv/actions/runs/51089169383) passed 656 Python tests with three skips. All 99 web tests passed locally. On the Raspberry Pi, all eight deployed source files matched the release commit.

Three synthetic runs per version on the Pi 5 compared 1.0.34 with 1.0.35. Median peak RSS fell from 311.5 to 137.6 MiB. Median CPU time rose from 0.704 to 1.600 seconds and repeat channel cache hits fell from 72 to 64 out of 72.

## 2026-12-23 — Web mini player and dependency review

Baldeddu TV `main` was at [`35c3d715`](https://github.com/GoryNickel9/baldeddu-tv/commit/35c3d715529b103cbe2d435e96e508e7afc99a23). TubeHaus had no new commits on `main` (`fb5f5c77`) or `android-app` (`1e5e9f4e`). The latest [stable server](https://github.com/biolend83/tubehaus/releases/tag/v2.10.0) and [stable app](https://github.com/biolend83/tubehaus/releases/tag/app-v3.0.1) remain 2.10.0 and 3.0.1.

**Medium priority, pending approval.** [Issue #705](https://github.com/biolend83/tubehaus/issues/705) concerns the SponsorBlock skip button. [PR #706](https://github.com/biolend83/tubehaus/pull/706) targets `main` from `2d82c9a2` and is still open. A Node simulation of the fork's `initMini()` capture handler called `expandMini()` once for a skip click, once for a video click and never for the bottom controls. The mobile CSS places the button 84 px from the bottom of a 90 px video, leaving 6 px for the button. No browser or device test yet. Exempt the skip button from expansion and adjust its placement in mini mode only. Test skip, highlight, normal expansion, Shorts and audio continuity. This is separate from #688.

**Performance and compatibility.** The fork bundles Shaka 4.16.51. [4.16.61](https://github.com/shaka-project/shaka-player/releases/tag/v4.16.61) addresses interrupted loads, preloads and backward seeks across codec changes. No related failure was reproduced here. If symptoms appear, compare both versions with rapid Shorts swipes, audio switching and DASH seeks. [Deno 2.9.10](https://github.com/denoland/deno/releases/tag/v2.9.10) also changes HTTP handling and module caching. The Dockerfile installs Deno without a version pin. The installed version was not checked.

**Security and maintenance.** The [TubeHaus advisories](https://github.com/biolend83/tubehaus/security/advisories) were unchanged. No new match surfaced among the direct dependencies checked against GitHub advisory updates since December 22. Dependabot alerts remain disabled. Transitive packages were not verified. The [engine check passed again](https://github.com/biolend83/tubehaus/issues/691#issuecomment-7975431877), and the [notification report](https://github.com/biolend83/tubehaus/issues/690#issuecomment-7974774120) was traced to Fitbit mirroring.

## 2026-12-24 — Duplicate Shorts and Android download folders

Reviewed [five main commits](https://github.com/biolend83/tubehaus/compare/fb5f5c77...9bfe54a3) and [15 android-app commits](https://github.com/biolend83/tubehaus/compare/1e5e9f4e...abc82c36) against Baldeddu TV `35c3d715`. All 20 are development changes. The latest stable releases remain [server 2.10.0](https://github.com/biolend83/tubehaus/releases/tag/v2.10.0) and [app 3.0.1](https://github.com/biolend83/tubehaus/releases/tag/app-v3.0.1). No code changes, merge or deployment.

### High priority at review time — both shipped in 1.0.37

1. **Server recommendations.** [Open PR #716](https://github.com/biolend83/tubehaus/pull/716) targets `main` from `6f42f62a` and falls outside the five commits. In the fork's standard `shorts_next`, a blocked Short reappeared when a second source supplied the same ID without channel data. Both input orders failed. Removing the duplicate left only the unrelated control. Direct ranking also reproduced the problem with a channel score of −4. Personalized ranking already checks both copies. Apply the block and rejection rules to the whole ID within the batch, preserving unrelated bare IDs, Takeout filters, audio and the existing discovery threshold. This differs from #576 and the web playback check in #679.
2. **Android storage.** [`bdf55476`](https://github.com/biolend83/tubehaus/commit/bdf55476775a9294776034567f2fa7700cf097a6) handles the Downloads picker. The fork's `MainActivity.treePath` maps the ID `downloads` to `/storage/downloads` and treats `raw:` and `home:` as volume names. Resolve known providers, report unsupported IDs and verify write access before saving. Test internal storage, SD cards, Documents, Downloads, opaque IDs and denied writes. Source review only.

### Other development changes

| Branch and commit | Assessment and action |
| --- | --- |
| main · `630fcebd` [#708](https://github.com/biolend83/tubehaus/pull/708#issuecomment-7995467093) | No action. The last Pi check showed WARP disabled. The maintainer notes that search retries share the existing retry budget. |
| main · `956c25f7` [#699](https://github.com/biolend83/tubehaus/pull/699) | Medium, optional. A web language filter could remove relevant recommendations when titles mix languages. Keep all languages by default. Test unknown titles, autoplay, Shorts, queue order and video audio tracks. |
| main · [`62313900`](https://github.com/biolend83/tubehaus/commit/62313900) | Medium, pending. The fork already logs sign-ins and limits attempts. Check whether stale saved credentials throttle valid logins. Evaluate clearer rate-limit errors and owner-only diagnostics with redaction and account isolation tests. No incident confirmed. Defer session controls, multiple SSO origins, previews, voice-over and Samsung playback. |
| main · `95f3e39f`, `9bfe54a3` | Low, optional chapter shortcuts. Preserve five-second seeking and browser shortcuts and test videos without chapters. The contribution policy needs no port. |
| android-app · `663ed822` [#639](https://github.com/biolend83/tubehaus/issues/639) | The fork already minimizes on pull-down. Optional portrait fullscreen setting and cutout handling need rotation and gesture tests. |
| android-app · `cfe00c47`, `3f31c473` | Retain the configurable 480p mobile default and metered download protections. Starting at maximum quality can raise data use. See the [maintainer's explanation](https://github.com/biolend83/tubehaus/issues/712#issuecomment-8016360324). |
| android-app · `61edc3a3`, `d4b16a3d` | No action for the private Pi. Public sign-in and library placement depend on the same server capability. Test profile isolation before considering either. |
| android-app · `bc63bc85`, `c72ca95d` | Medium, optional. Show why smart downloads stopped while retaining charging and network safeguards. Assess date filters and channel audio defaults separately against existing profile and track selections. Defer manual overrides, offline feeds, profile merging, history scoring, voice-over and network changes. Keep offline search separate. |
| android-app · `3f5c91ab`, `c81babae`, `e825bfa7`, `92c27ac4`, `e710232c`, `abc82c36` | Excluded in full under the desktop rule, including linked issue labels and notes. Music remains excluded. Skip `7c3f8e8b` because its translations require the excluded clip feature. |

**Checks.** All 12 focused Python tests and eight web tests passed on the unchanged fork. The separate duplicate-ID probe exposed the gap in standard ranking. No live playback, Android device or Pi tests. [#706](https://github.com/biolend83/tubehaus/pull/706) remains open at `2d82c9a2` for #705.

**Security and dependencies.** [TubeHaus advisories](https://github.com/biolend83/tubehaus/security/advisories) were unchanged. No new [GitHub advisory](https://github.com/advisories) matched the direct dependencies checked since December 23. Dependabot alerts remain disabled and transitive dependencies were not verified. [Shaka 5.4.0](https://github.com/shaka-project/shaka-player/releases/tag/v5.4.0) changes when buffering allows a quality increase. Keep the fork on 4.16.51 pending playback tests before any major upgrade.

## 2026-12-25 — TubeHaus 3.1.0 and stalled SABR downloads

TubeHaus published stable [server 3.1.0](https://github.com/biolend83/tubehaus/releases/tag/v3.1.0) at `5554cb1e` and [app 3.1.0](https://github.com/biolend83/tubehaus/releases/tag/app-v3.1.0) at `ab1a7f88`. Both tags matched their branch tips. Reviewed [19 main commits](https://github.com/biolend83/tubehaus/compare/9bfe54a3...5554cb1e) and [10 android-app commits](https://github.com/biolend83/tubehaus/compare/abc82c36...ab1a7f88) against [Baldeddu TV `1bbbf0d1`](https://github.com/GoryNickel9/baldeddu-tv/commit/1bbbf0d1a4531747404bd9d8bfc83bf6615930d6), including its new viewing statistics. The fork is 618 commits ahead and 24 behind TubeHaus main, including yesterday's five. No port, merge or deployment.

### Priority items reviewed before release — all shipped in 1.0.37

| Branch and source | Impact and recommendation |
| --- | --- |
| main · [`5b1a8e14`](https://github.com/biolend83/tubehaus/commit/5b1a8e1407a34fc297a668fc570b972aa8e87672) | **High, bandwidth and resource use.** A synthetic video stream remained active after 40 replies without media. After a seek replaced it and the idle track was swept, neither pending stream had been aborted. Both stopped when the mock ended the reads. Adapt cancellation on replacement, eviction and repeated replies without new bytes. Check idle live streams separately. Preserve paused readers, concurrent requests, #530 audio fallback and the disabled #529 setting. No evidence yet of excess traffic on the Pi. |
| main · `29dd0491` [#716](https://github.com/biolend83/tubehaus/pull/716) | **High, Shorts.** Now released upstream. The duplicate-ID failure reproduced on December 24 still applies. Extend the fork's existing block and rejection checks to both input orders. Keep its personalized scores, Takeout filtering, web playback check and unrelated bare IDs. |
| android-app · [`bdf55476`](https://github.com/biolend83/tubehaus/commit/bdf55476775a9294776034567f2fa7700cf097a6) | **High, storage.** The December 24 Downloads picker fix is now in the stable app. The fork still treats provider IDs as volume names. Device validation remains open. |
| main · `4acf41cb` [#706](https://github.com/biolend83/tubehaus/pull/706) | **Medium, web.** The fix for [#705](https://github.com/biolend83/tubehaus/issues/705) shipped upstream. Port only the mini player click handling and button placement. Use the Windows test adjustment from `87370f48`. |

### Other changes in the stable releases

| Branch and commits | Assessment and action |
| --- | --- |
| main · `1d5c7802` [#683](https://github.com/biolend83/tubehaus/pull/683), `87370f48` | Medium, playback. Consider both changes together for short rewinds. At 69 Mbps the fork's TV calculation requested 11 seconds ahead and three behind, equivalent to 120.75 MB against a 120 MB target. This is a calculation, not measured memory use. Test explicit buffer settings, live playback and rapid seeks. |
| main · `983374d5` | Medium, web startup. Benchmark parallel module loading, minification and caching versioned assets on cold and repeat visits. Check cache invalidation, custom statistics and the web player before adoption. |
| main · `5ebb9b0e` [#684](https://github.com/biolend83/tubehaus/issues/684), `1e2056a2` [#723](https://github.com/biolend83/tubehaus/issues/723) | Conditional, TV compatibility. Assess LG stall recovery, image proxy fallback and control timeout on hardware. Check resume position, audio, pause, menus and remote focus. The maintainer still lists 4K and remote seeking as open. |
| main · `dc0305b8` [#715](https://github.com/biolend83/tubehaus/pull/715) | Low, count accuracy. The fork returned 114,999 for 1.15 lakh instead of 115,000. Consider integer scaling with localized decimal and suffix tests. |
| main · `3983b06a`, `b1c06d60`, `46ca70a7` | Optional, guest registration and video library migration. Defer until profile isolation, interrupted transfers, duplicate imports and preservation of local Takeout history can be tested. |
| main · `f8ed55b5` [#711](https://github.com/biolend83/tubehaus/pull/711), `c51d7d5c` [#718](https://github.com/biolend83/tubehaus/pull/718) | No action. The legacy script flagged by CodeQL is absent. The x86 Whisper binary selector does not apply to the ARM64 Pi. |
| android-app · `609bfa87`, `61f8d9db` | No action. The fork uses Media3 with OkHttp rather than Cronet. The other change targets iPad only. |
| main · `e1a796cd`, `08cc729d`, `c5d0f879`, `462d1856` | Excluded under the desktop rule, including linked issue labels or review notes for #709, #720, #710 and #466. |
| android-app · `c5553bd5`, `ebee4a1a`, `aa309d25`, `0d120ad2`, `3fc21391`, `7543312e`, `6255b1d4` | Excluded in full under the desktop rule, including shared code, settings and linked issue labels. Keep the release metadata separate from the fork's versioning. |

**Still in development.** [PR #721](https://github.com/biolend83/tubehaus/pull/721) targets main from `28f44c2c`. It adds a regression test for resuming a stream after an expired URL returns 403. The maintainer reports passing tests. No new runtime fix. [Report #727](https://github.com/biolend83/tubehaus/issues/727) concerns WARP behind a VPN and awaits triage. The last Pi check had WARP off.

**Security and dependencies.** [TubeHaus advisories](https://github.com/biolend83/tubehaus/security/advisories) were unchanged. No new [reviewed GitHub advisory](https://github.com/advisories) surfaced since December 24. Dependabot returned 403 because alerts are disabled. Transitive packages remain unverified. No new stable dependency release surfaced in the projects checked. [Media3 1.11.2](https://github.com/androidx/media/releases/tag/1.11.2) fixes position reporting across consecutive offloaded audio tracks. The fork pins 1.11.1 and does not explicitly enable offload. Verify that path before attributing any video position drift to it.

**Local checks.** All 52 focused Python and 38 Node tests passed on the unchanged fork, covering stream resume, SABR, audio, Shorts, Takeout, statistics, player controls and TV exit. The separate SABR, buffer and count probes above exercised the fork only. No live playback, Android build, hardware tests or Raspberry Pi measurements.

## 2026-12-25 — Published in Baldeddu TV 1.0.37

[Release 1.0.37](https://github.com/GoryNickel9/baldeddu-tv/releases/tag/app-v1.0.37) shipped seven changes from TubeHaus `main` and one from `android-app` in [`f2deccf2`](https://github.com/GoryNickel9/baldeddu-tv/commit/f2deccf2073744d07b57034d7cdafb13a256c264). The folder picker fix first shipped in the signed 1.0.37 APK (version code 30). Android 1.0.36 shipped the statistics changes. See the [release notes](RELEASE-1.0.37.md).

| Branch | Source | Published behavior |
| --- | --- | --- |
| main | `5b1a8e14` | Stop SABR reads after eviction, replacement or repeated replies without new bytes. Keep paused readers, live audio and #530 fallback. Server read-ahead (#529) remains disabled. |
| main | `29dd0491` (#716), `dc0305b8` (#715) | Block duplicate Shorts in both input orders and retain the fork's personalized topic rules. Scale abbreviated counts with integer arithmetic. |
| main | `1d5c7802` (#683), `87370f48`, `4acf41cb` (#706) | Keep rewind data within the target buffer budget and let SponsorBlock handle mini player clicks. This covers #705. |
| main | `983374d5` | Preload revision-specific modules, minify the build copy and cache fonts and versioned Shaka for 30 days. Caddy 2.11.9 passed seven local header checks. Across 77 JS and CSS files, size fell from 2,042,786 to 1,747,974 bytes and from 648,877 to 577,930 bytes with gzip level 6. Page load time was not measured. |
| android-app | `bdf55476` | Resolve Downloads, Documents, phone and SD card paths. Reject invalid paths and unknown providers. All three folder tests passed. |

Local validation passed 659 Python tests with two platform skips, 107 Node tests and 348 Android unit tests with one skip. A concurrent cold-cache test failed on the first run, then passed five times each on the original and modified code and in the full rerun. The release APK passed signature and alignment checks. Its signing certificate matches 1.0.36.

GitHub [checks](https://github.com/GoryNickel9/baldeddu-tv/actions/runs/51780421680), [Android build](https://github.com/GoryNickel9/baldeddu-tv/actions/runs/51780421670) and [ARM64 build and publication](https://github.com/GoryNickel9/baldeddu-tv/actions/runs/51780586536) passed. Both Raspberry Pi containers reported `f2deccf2` and passed health checks. The three changed server files matched the commit. The deployed HTML referenced 22 revision-specific modules. The server API stayed at 2.9.0, WUD stayed active and #529 stayed disabled. Live playback and the Android picker on a physical device remain unverified.

The [main commit `24ebe8f4`](https://github.com/biolend83/tubehaus/commit/24ebe8f478a88a0cac5ae79c4a7bba8fce73c941) updates upstream packages and README files. No port needed. Of the 25 main commits reviewed since the last history merge, seven shipped in 1.0.37 and 18 remain outside the integration.

## 2026-12-25 — TubeHaus main review closed through 24ebe8f4

The [25 main commits after fb5f5c77](https://github.com/biolend83/tubehaus/compare/fb5f5c77...24ebe8f4) are accounted for. Seven shipped in Baldeddu TV 1.0.37. The owner excluded the remaining 18 from integration and future recommendations. This decision supersedes earlier priority, optional and conditional entries for these changes.

| Excluded main commits | Scope |
| --- | --- |
| `62313900`, `956c25f7`, `1e2056a2` | Account management and bundled player features, recommendation languages (#699) and TV controls (#723). |
| `5ebb9b0e`, `95f3e39f`, `b1c06d60`, `46ca70a7`, `630fcebd` | LG recovery (#684), chapter shortcuts, guest registration and library transfer, WARP retries (#708). |
| `c51d7d5c`, `f8ed55b5`, `3983b06a`, `9bfe54a3`, `5554cb1e`, `24ebe8f4` | x86 Whisper selection, legacy scripts, documentation, contributor policy, versioning and packages. |
| `e1a796cd`, `08cc729d`, `c5d0f879`, `462d1856` | Group and membership filters, store templates, changelog and server module migration. The desktop exclusion also applies. |

The `ours` merge records ancestry only. The release tree remains unchanged outside this review log. The decision covers TubeHaus `main` only. Later security fixes need their own review.

## 2026-12-25 — [Baldeddu TV 1.0.38](https://github.com/GoryNickel9/baldeddu-tv/releases/tag/server-v1.0.38) (server and web)

Server and web 1.0.38 shipped in [`cd038340`](https://github.com/GoryNickel9/baldeddu-tv/commit/cd038340790bb8b2101c708ceacb55ce10ccbecc). The [four reviewed commits](https://github.com/biolend83/tubehaus/compare/24ebe8f4...bddf86bd) include [TubeHaus 3.1.1](https://github.com/biolend83/tubehaus/releases/tag/v3.1.1) through `62d78bbc` and two later refinements to the memory test.

| Commit | Decision for Baldeddu TV |
| --- | --- |
| `62211b4b` | Restrict the authentication namespace to the fork's sign-in routes. Require the startup invite for the first owner when accounts are enabled without the setup wizard, including single sign-on. Bound Googlevideo mirror names. The fork has no upstream worker routes. |
| `62d78bbc` | Keep the 1.0.37 SABR reader. It already clears each read's cancellation callback. Add the memory regression test to CI. |
| `6946d0f4` | Count only buffers written to the simulated file. |
| `bddf86bd` | Read sequentially and verify that the same download stays active throughout the test. |

The fork records the verified owner with the new account so a second registration in the same second cannot change ownership. Existing accounts keep their current owner. Server read-ahead (#529) remains disabled. No Android changes.

On Windows, 665 Python tests passed and two platform-specific tests skipped (POSIX directory sync and glibc). All 107 Node tests passed. After garbage collection, one of 265 written 1 MB buffers remained reachable during the simulated SABR stream. This check measures buffer retention only. It does not measure memory use during playback on a Raspberry Pi.

The [Linux checks](https://github.com/GoryNickel9/baldeddu-tv/actions/runs/51790687465) and [ARM64 build](https://github.com/GoryNickel9/baldeddu-tv/actions/runs/51790902061) each passed 664 Python tests and skipped three. All 107 Node tests passed on ARM64. Both Raspberry Pi containers reported `cd038340` and passed their health checks. Checksums matched all seven deployed server files after accounting for the API version set during the build. WUD remained active, the API stayed at 2.9.0 and Android stayed at 1.0.37.

## 2026-12-26 — Replay immediately after a live stream ends

The [history merge `3674281d`](https://github.com/GoryNickel9/baldeddu-tv/commit/3674281d1ce5cfccf7e221b5d81ecb7bbb30e885) closed the previous four commits through `bddf86bd` without changing the fork's tree. [Server 3.1.1](https://github.com/biolend83/tubehaus/releases/tag/v3.1.1) and [app 3.1.0](https://github.com/biolend83/tubehaus/releases/tag/app-v3.1.0) remain the latest stable TubeHaus releases. All [five main commits](https://github.com/biolend83/tubehaus/compare/bddf86bd...49654a75) and [three android-app commits](https://github.com/biolend83/tubehaus/compare/ab1a7f88...ce38256e) below are development changes. The fork is 627 commits ahead and five behind main.

| Branch and commit | Decision and evidence |
| --- | --- |
| main · [`4958dff6`](https://github.com/biolend83/tubehaus/commit/4958dff6bc5d6779d4f1c9e582328b67852d18b1) | **High, pending approval.** Support numbered DASH and HLS segments while a recording still lacks an index. In a simulated 500-second replay with 100 available segments, DASH timed out and HLS found no usable formats. Neither requested a numbered segment. Keep the fork's index probing for ordinary videos and its audio language, description and DRC choices. Test long recordings, seeking, transition to indexed playback and memory use before adopting playlist compression. The fork has no upstream worker pool. |
| main · [`979f48c6`](https://github.com/biolend83/tubehaus/commit/979f48c6185bde698de36f53a932e9d79b85c1ab) · [#721](https://github.com/biolend83/tubehaus/pull/721) | **Low, optional regression test.** A simulated transfer stopped after 1 MiB. The retry received HTTP 403 on an expired URL. The fork closed the connection and cleared the video, HLS and engine caches without preferring SABR. Keep the existing #513 handling. |
| main · `30b407a5` | Excluded in full under the desktop rule because of the [maintainer's test note](https://github.com/biolend83/tubehaus/issues/578#issuecomment-8084827145). |
| main · `38dd5c4e`, `49654a75` | No action. These [one-time scripts](https://github.com/biolend83/tubehaus/tree/49654a75/scripts/server-modules) document the excluded module migration and ignore a generated file. Neither runs in production. |
| android-app · `ecadf83f`, `94707e08`, `ce38256e` | Excluded in full. All three touch desktop test paths. No shared or Android portion carried forward. |

**Security and dependencies.** No new [TubeHaus advisory](https://github.com/biolend83/tubehaus/security/advisories) or [reviewed GitHub advisory](https://github.com/advisories?query=type%3Areviewed+updated%3A%3E%3D2026-12-25) surfaced since December 25. Dependabot alerts remain disabled on the fork (HTTP 403). Transitive dependencies remain unverified. No new stable fixes surfaced for the checked playback and server dependencies. [Media3 1.11.2](https://github.com/androidx/media/releases/tag/1.11.2) remains a separate audio offload check. The [maintainer's SABR report](https://github.com/biolend83/tubehaus/issues/727#issuecomment-8079099612) concerns WARP, which the Pi configuration disables.

**Validation.** All 70 focused Python tests and 33 Node tests passed on the unchanged fork, covering resume, live DVR, audio, SABR, Shorts, recommendations and Takeout. The two offline playback probes above ran separately. No live service, device or Raspberry Pi tests. No integration or merge authorized.

## 2026-12-27 — Server memory, playback and newly published advisories

Compared Baldeddu TV [`3674281d`](https://github.com/GoryNickel9/baldeddu-tv/commit/3674281d1ce5cfccf7e221b5d81ecb7bbb30e885) with [15 new main commits](https://github.com/biolend83/tubehaus/compare/49654a75...35fb1875) and [three new android-app commits](https://github.com/biolend83/tubehaus/compare/ce38256e...6c8dddbc). All 18 are in development. TubeHaus stable releases remain [server 3.1.1](https://github.com/biolend83/tubehaus/releases/tag/v3.1.1) and [app 3.1.0](https://github.com/biolend83/tubehaus/releases/tag/app-v3.1.0). The fork is 627 ahead and 20 behind main, including yesterday's five.

### Security

GitHub published five TubeHaus advisories covering three issues. The fork already includes the corresponding fixes. The version ranges in the advisories refer to TubeHaus.

| GitHub advisories | Fork coverage |
| --- | --- |
| [6x2j-c7cm-2mqv](https://github.com/biolend83/tubehaus/security/advisories/GHSA-6x2j-c7cm-2mqv) (high), [792m-ffq7-fxrg](https://github.com/biolend83/tubehaus/security/advisories/GHSA-792m-ffq7-fxrg) and [6mgc-2h8j-554g](https://github.com/biolend83/tubehaus/security/advisories/GHSA-6mgc-2h8j-554g) | Three reports of the same public-mode access problem. Release 1.0.24 included #572. Exact path and method tests passed for public and guest requests. |
| [4hpm-prrr-pwhw](https://github.com/biolend83/tubehaus/security/advisories/GHSA-4hpm-prrr-pwhw) and [x6r3-3pjj-fj83](https://github.com/biolend83/tubehaus/security/advisories/GHSA-x6r3-3pjj-fj83) | Release 1.0.38 restricted authentication routes and protected the first owner account. Route, password and single sign-on tests passed. |

No additional [reviewed GitHub advisory](https://github.com/advisories?query=type%3Areviewed+updated%3A%3E%3D2026-12-26) matched the checked dependencies. Dependabot alerts remain disabled (HTTP 403). Transitive dependencies remain unverified.

### Development changes

| Branch and commit | Priority, evidence and decision |
| --- | --- |
| main · [`5658ca81`](https://github.com/biolend83/tubehaus/commit/5658ca81cbaba98349606124201e3b089728e859) | **Published in 1.0.39.** SABR closes failed, discarded and superseded windows and restores the selected window. Each subprocess limits V8 old space to 256 MiB. The [#744 measurements](https://github.com/biolend83/tubehaus/issues/744#issuecomment-8112138828) used two processes upstream. The fork retains its three-process default. Peak memory and startup time on the Pi remain unmeasured. |
| main · [`cffde0ff`](https://github.com/biolend83/tubehaus/commit/cffde0ffb6afcf7d22b6151d3415a72e1c390eb4) | **Adapted and published in 1.0.39.** Shaka and the player use the same audio codec order at startup and when changing quality or audio. A global codec preference removed an English AAC track in Edge. Applying the preference inside Shaka's language and role selection preserved that track. |
| main · [`f5fddce7`](https://github.com/biolend83/tubehaus/commit/f5fddce7131d92b31fa41d2905f32d30ae3b9898) | **Published in 1.0.39.** Updated [Shaka 4.16.61](https://github.com/shaka-project/shaka-player/releases/tag/v4.16.61) from 4.16.51 and kept the revision-specific asset path. The compiled file matches the official npm package byte for byte. |
| main · `cb11b72c` | **High, captions.** Selecting a live transcript changed the saved language from `it` to `au` in the fork. Preserve the prior language and repair the invalid saved value. Test live-to-recorded transitions and regional languages. |
| main · `98216a4a` | Medium, throughput. The proxy passed a simulated 12 MiB range through whole. Benchmark splitting large closed ranges at 10 MiB. Verify byte continuity, interrupted requests, audio and 4K seeking. No measured Pi speedup yet. Keep #529 disabled. |
| main · `3d7cfaa5` | Medium, networking. Ten mocked feed requests made ten opener calls. Check connection reuse with proxies, redirects and stale sockets. Actual DNS traffic remains unmeasured. |
| main · `a4cdfca1` [#735](https://github.com/biolend83/tubehaus/pull/735) | Medium, watch parties. With one visible member and 19 inactive for 75 seconds, the fork refused a new join. Consider the new active count while retaining absent members for reconnection. Test full rooms and time validation. Keep the older #625 proposal closed. |
| main · `c844c9c9` [#729](https://github.com/biolend83/tubehaus/pull/729) | Low, metadata. The parser returned zero for 13d, 2w, 3mo and 1y followed by “ago”. Require that suffix and preserve localized dates and recommendation order. |
| main · `144eee13` | Optional, compatibility. Native HLS quality selection on iPhone and iPad needs hardware checks for resume position, portrait video and audio. |
| main · `034ce4d3` [#464](https://github.com/biolend83/tubehaus/issues/464#issuecomment-8108991812) | Already covered. Home filtered an older history item and a Takeout-only ID while keeping a partial and an unseen video. The fork extended the per-account archive and watched-video filters in 1.0.39. |
| main · `eade9880`, `bdae9e5c` | Public deployments only. The Pi uses Caddyfile.docker. Defer public log redaction and optional per-member library encryption. Reassess storage migration, recovery and backups before any public deployment. |
| main · `29a599e9`, `ef6b3486` [#734](https://github.com/biolend83/tubehaus/pull/734) | No action for this deployment. The fork lacks the upstream worker pool, already tests one retry after successful rotation and disables WARP on the Pi. |
| main · `35fb1875` | Excluded under the Music rule. |
| android-app · `696badfc` | Medium, conditional. Older Fire TV devices still use TextureView in the fork. Check the reported red/blue swap on Fire OS 7 and test SurfaceView with the mini player and frame capture. |
| android-app · `6c8dddbc` [#738](https://github.com/biolend83/tubehaus/issues/738#issuecomment-8112805368) | Low, layout. The fork applies the full bottom gesture inset. Check controls, seeking and gesture navigation on a phone before reducing it. |
| android-app · `3bec9b36` | Excluded in full under the desktop rule, including shared and Android files. |

**Validation.** An isolated archive of the fork's main branch passed 665 Python tests with two platform skips and all 107 Node tests. The offline probes above exercised the existing fork only. No upstream changes were applied. No live playback, Android build, hardware or Raspberry Pi measurements.

### 1.0.39 pre-release checks

The three approved TubeHaus changes were `5658ca81`, `cffde0ff` and `f5fddce7`. Server read-ahead (#529) stayed disabled.

An isolated copy of main with these changes passed 113 Node tests and 665 Python tests. Two platform-specific Python tests were skipped. Simulated SABR failures closed all 60 windows. The serial and worker tests retained only the selected window. In offline Edge playback, a regular video and a preloaded Short started with Italian Opus and retained Italian and English AAC alternatives. The local working tree with the separate Home changes passed 27 focused Node and 19 Python checks. Live playback, physical TVs and Raspberry Pi memory use remain unverified.

## 2026-12-28 — Manual video quality on Android

TubeHaus `main` stayed at `35fb1875`. The two new `android-app` commits are in development. The stable releases remain [server 3.1.1](https://github.com/biolend83/tubehaus/releases/tag/v3.1.1) and [Android 3.1.0](https://github.com/biolend83/tubehaus/releases/tag/app-v3.1.0).

| Branch and commit | Decision and evidence |
| --- | --- |
| android-app · [`710175be`](https://github.com/biolend83/tubehaus/commit/710175be35a24c882d6ed81f869dfc3887453c77) [#732](https://github.com/biolend83/tubehaus/pull/732) | **Pending, medium priority — playback compatibility.** In [#712](https://github.com/biolend83/tubehaus/issues/712), playback stayed at 480p after a higher manual selection. Some phones report that they cannot decode higher VP9 qualities at 60 fps. The fork sets size constraints only. Test a video track override for an explicit pick on an affected phone. Fall back on decoder errors or sustained frame drops. Preserve Auto, the mobile data cap, audio selection and the separate SABR path. Clear the override on Auto or a different video. |
| android-app · [`b8ded5ee`](https://github.com/biolend83/tubehaus/commit/b8ded5ee5b086e98a9099022c4baba8dfc62ed6a) [#741](https://github.com/biolend83/tubehaus/pull/741) | **Closed, inapplicable on Android.** The change adjusts the inactive Ask AI icon in dark mode. The fork's `TubeApp` identifies as Android and `TranscriptPanel` hides the button on that platform. |

**Security and dependencies.** No new [TubeHaus advisory](https://github.com/biolend83/tubehaus/security/advisories) or [reviewed GitHub advisory](https://github.com/advisories?query=type%3Areviewed+updated%3A%3E%3D2026-12-27) matched the components checked since December 27. Dependabot alerts remain disabled on the fork. Transitive dependencies remain unverified. The [Media3 1.11.2](https://github.com/androidx/media/releases/tag/1.11.2) audio offload timestamp fix covers a separate playback issue.

**Validation.** Both affected files matched fork `3674281d`. The upstream diff passed `git diff --check`. A dry run with `git apply --check` failed for #732 at `AndroidPlayer.kt:372` and passed for #741. Reviewed the fork's quality selection, same-video replay and transcript visibility. Neither patch was applied. No Android build or device test. The 480p symptom remains unconfirmed on Baldeddu TV.

## 2026-12-28 — Baldeddu TV 1.0.39 released

The V7 trial ended before deployment. V7 remains disabled. The [release notes](RELEASE-1.0.39.md) cover both revisions.

| Fork release | Shipped changes |
| --- | --- |
| [Android 1.0.39](https://github.com/GoryNickel9/baldeddu-tv/releases/tag/app-v1.0.39) · [`2dfd938c`](https://github.com/GoryNickel9/baldeddu-tv/commit/2dfd938ccec634b6f1f699f22b470fa1c6b13070) | The signed APK (version code 31), web and server share the fork's [Home and Related changes](HOME-REFRESH.md). The server retains watched IDs beyond the 20,000 recent entries. Clearing resume positions preserves history. Home and Related filter watched and Takeout IDs even when a resume position exists. |
| [Server and web 1.0.39](https://github.com/GoryNickel9/baldeddu-tv/releases/tag/server-v1.0.39) · [`ff627a67`](https://github.com/GoryNickel9/baldeddu-tv/commit/ff627a674abc31e0ae1adbcc89227c236c4abd92) | Includes the Home changes plus SABR window cleanup (`5658ca81`, #744), consistent audio codec selection with AAC alternatives preserved (`cffde0ff`) and Shaka Player 4.16.61 (`f5fddce7`). |

On web and Android, refreshing All or New to you prioritizes videos absent from the last five batches. At least 16 of the first 20 videos change when enough alternatives exist. The client can request one extra batch if needed. Channel groups and Recently uploaded retain chronological order.

**Validation.** The final server and web build passed 114 Node tests and 666 Python tests locally, with five Python skips. [GitHub checks](https://github.com/GoryNickel9/baldeddu-tv/actions/runs/52292709544) and the [ARM64 build and smoke tests](https://github.com/GoryNickel9/baldeddu-tv/actions/runs/52292930042) passed. Both Raspberry Pi containers reported healthy at `ff627a67`. The data volume stayed unchanged. The APK signature matched 1.0.37 and its SHA-256 matched the published digest. Physical Android playback remains unverified.

## 2026-12-29 — Baldeddu TV 1.0.41 for server and web

**Included in [server-v1.0.41](https://github.com/GoryNickel9/baldeddu-tv/releases/tag/server-v1.0.41).** These six changes from TubeHaus `main` build on fork revision `b4713d4e`. Server read-ahead (#529) remains disabled. The Android app, Home ranking and Takeout filters are unchanged. See the [release notes](RELEASE-1.0.41.md).

| TubeHaus commit | Adaptation and regression coverage |
| --- | --- |
| [`cb11b72c`](https://github.com/biolend83/tubehaus/commit/cb11b72c) | Live transcripts preserve the preferred subtitle language. The web player repairs the old `au` value using the interface language and accepts three-letter language codes. |
| [`4958dff6`](https://github.com/biolend83/tubehaus/commit/4958dff6) | DASH and HLS use numbered pieces for direct post-live streams without an index. Tests cover a shortened DVR window, concurrent requests, audio descriptions, DRC, malformed timelines and the transition to indexed media. Ordinary DASH probes and SABR keep their existing paths. The upstream worker changes do not apply. |
| [`98216a4a`](https://github.com/biolend83/tubehaus/commit/98216a4a) | The proxy splits closed ranges over 10 MiB into sequential requests. Tests verify byte continuity, cancellation, expired URLs, mismatched responses and the absence of requests ahead of the client. |
| [`3d7cfaa5`](https://github.com/biolend83/tubehaus/commit/3d7cfaa5) | Subscription feeds reuse HTTPS connections. Tests cover stale sockets, redirects, configured proxies and HTTP errors. Other downloads retain their previous opener. |
| [`a4cdfca1`](https://github.com/biolend83/tubehaus/commit/a4cdfca1) · #735 | Rooms count members active in the last 60 seconds. Inactive members can reconnect without reserving a seat. Tests cover the 20-member limit, reconnects and invalid cast times. Guest access rules remain unchanged. |
| [`c844c9c9`](https://github.com/biolend83/tubehaus/commit/c844c9c9) · #729 | The server recognizes abbreviated dates such as `13d ago` and `3mo ago`. Tests preserve localized dates and reject bare channel names such as `1D`. |

**Validation.** The Pi passed all 717 Python checks on the candidate and all 694 on the baseline, including three checks run separately with Caddy 2.11.9 on each tree. Windows passed 712 Python tests with five skips. All 139 Node tests passed, including subtitle preference recovery, audio and Shorts. The translation check passed. The two production containers stayed healthy at `b4713d4e`.

### Raspberry Pi 5 measurements

The [HTTPS benchmark](../scripts/benchmark_streaming.py) ran on a Raspberry Pi 5 with 8 GiB RAM, Linux ARM64 and Python 3.13.5. Run `python3 scripts/benchmark_streaming.py BASE CANDIDATE` with two source trees. Each result is the median of five trials with alternating order and a fresh client process. The fixture ran on loopback. Each transfer matched the expected SHA-256 digest.

| Workload | Base | Candidate | Change |
| --- | ---: | ---: | ---: |
| 30 sequential feed requests | 90.57 ms | 13.11 ms | 30 TLS connections reduced to one |
| 12 MiB at 150 Mbit/s for every request | 676.30 ms | 677.54 ms | +0.18% |
| 12 MiB at 30 Mbit/s above 10 MiB per request, otherwise 150 Mbit/s | 3,360.69 ms | 677.64 ms | −79.84% under simulated throttling |

The proxy kept one TLS connection for both pieces. In the separate public RSS check, three feeds required one connection and one resolver call instead of three each. Network timings varied widely across the two runs per version. The loopback timings do not predict YouTube throughput or the number of DNS packets.

For a synthetic 12-hour HLS replay with 8,640 pieces, compressing batches of 64 reduced peak Python allocations from 24.11 MiB to 1.09 MiB compared with assembling the full playlist before compression. The 12,113,730-byte playlist compressed to 102,943 bytes. These values measure the test operation only. Playback immediately after a real broadcast and playback on physical TVs remain unverified.

## 2026-12-29 — TubeHaus main review closed through `e585a9d1`

All [23 commits since `bddf86bd`](https://github.com/biolend83/tubehaus/compare/bddf86bd...e585a9d1) are closed. Version 1.0.39 covered four (`5658ca81`, `cffde0ff`, `f5fddce7` and the existing behavior for `034ce4d3`). Version 1.0.41 adapted six (`cb11b72c`, `4958dff6`, `98216a4a`, `3d7cfaa5`, `a4cdfca1` and `c844c9c9`).

The maintainer excluded the remaining 13 commits from future comparisons. This decision supersedes earlier recommendations for these changes.

| Excluded commits | Scope |
| --- | --- |
| `979f48c6` (#721), `144eee13` | Separate expired-URL resume test and native HLS quality selection on iPhone and iPad. |
| `30b407a5` (#578) | The desktop exclusion covers the entire change, including the LG TV controls. |
| `38dd5c4e`, `49654a75` | One-time module migration scripts and the ignore rule for their output. |
| `29a599e9`, `ef6b3486` (#734) | Stream worker connection reuse and WARP retries. The fork lacks the worker pool and the Pi has WARP disabled. |
| `eade9880`, `bdae9e5c` | Public-instance error logging and per-member library encryption. |
| `35fb1875`, `a3f9d328` ([#756](https://github.com/biolend83/tubehaus/pull/756)) | Music listening rooms and missing dates on Home keyword results. Keep the existing Home behavior. |
| `8059fed7` ([#747](https://github.com/biolend83/tubehaus/pull/747)) | Playlist row removal and focus handling after deletion. |
| `e585a9d1` ([#750](https://github.com/biolend83/tubehaus/pull/750)) | Guest access to rooms. The member count fix in #735 leaves guest permissions unchanged. |

The `ours` merge records TubeHaus ancestry and retains the first parent's tree. Only this review log differs from `server-v1.0.41`. Decisions on `android-app` remain unchanged.

## Next comparison

**Published in 1.0.39.** Close `5658ca81` (#744), `cffde0ff` and `f5fddce7` on TubeHaus `main`. Skip equivalent fixes for SABR window cleanup, startup audio and Shaka 4.16.61 under other hashes or release notes. Also skip duplicate proposals for watched-ID retention, separate resume history, Home and Related filtering, first-page rotation and extra candidates. Keep `034ce4d3` (#464) marked as already covered. Revisit only new behavior or a reproduced regression.

**Included in 1.0.41.** Skip `cb11b72c`, `4958dff6` (DASH and HLS only), `98216a4a`, `3d7cfaa5`, `a4cdfca1` (#735) and `c844c9c9` (#729), including equivalent changes under new hashes. Revisit only on request, new behavior or a new regression. Keep the deferred Android proposals from December 26–27 open.

**Published in 1.0.38.** Close `62211b4b`, `62d78bbc`, `6946d0f4` and `bddf86bd`. Skip equivalent proposals for sign-in routes, first-owner verification, Googlevideo mirror limits and SABR buffer retention, even under new commit IDs. The 1.0.37 reader already released written buffers. The 1.0.38 release added regression coverage. Revisit only new behavior or a reproduced regression.

**Published in 1.0.37.** Do not propose `5b1a8e14`, `29dd0491` (#716), `dc0305b8` (#715), `1d5c7802` (#683), `87370f48`, `4acf41cb` (#705/#706), `983374d5` or Android `bdf55476` again. Match by behavior even if a later commit or release uses a different SHA. Revisit only new behavior or a reproduced regression.

**Review boundaries.** All `main` proposals through `e585a9d1` are closed. Skip the 13 exclusions above and the 18 earlier exclusions through `24ebe8f4` even if they reappear under new hashes or in release notes. Keep the outstanding Android options from December 24 and 25 visible. Earlier decisions through December 22 remain closed on both branches.

Do not propose the 1.0.35 Shorts channel filter (#679, `4bad2d5a`) or the cache limits from `f889041d` again, even under new commit IDs. Revisit them only for new behavior or a reproduced regression.

### 2027-01-01 — Review against Baldeddu TV 1.0.43 (`0abd69df`)

TubeHaus stable releases remain at server 3.1.1 and app 3.1.0. The five approved main changes are included in [server/web 1.0.44](RELEASE-1.0.44.md).

| Branch and commit | Decision and checks |
|---|---|
| main `9743433a` [#762](https://github.com/biolend83/tubehaus/pull/762) | **High, web security.** The link filter now rejects mixed leading separators. The Node regression test also checks valid internal links. |
| main `06b35a3b` [#765](https://github.com/biolend83/tubehaus/pull/765) | **Medium, backup compatibility.** Server backups already exported blocked channels. Restore them without replacing local names. Tests cover round trips, malformed data, public mode, Takeout and the 5,000 limit. |
| main `8c9754b4` [#766](https://github.com/biolend83/tubehaus/pull/766) | **Medium, subscriptions.** Reuse the Live tab's durations for archived streams without extra per-video requests. Tests cover overlapping RSS refresh, active and scheduled streams, known durations and Shorts. |
| main `6ff67700` [#777](https://github.com/biolend83/tubehaus/pull/777) and `2fc1ff06` [#778](https://github.com/biolend83/tubehaus/pull/778) | **Low, localization.** Portuguese counts and months, Indonesian weeks. Localized tests passed, including Italian “Mi piace” and decomposed accents. |

**Validation.** An isolated copy of `0abd69df` with these changes passed 724 Python tests (5 skipped) and 148 Node tests (1 skipped). The working tree with the separate changes passed 55 focused Python tests and the link filter suite. The sequential streaming tests passed. Server read-ahead (#529) remains disabled. Live YouTube playback was outside the test scope.

**#766 on Raspberry Pi 5.** Run `python3 scripts/benchmark_feed.py BASE CANDIDATE` with two source trees differing only in the feed patch. On ARM64 Python 3.13.5, nine alternating trials of 100 refreshes each used 40 channels, 15 RSS items and 30 simulated Live entries per channel. Median time per 40-channel refresh rose from 0.490 to 0.957 ms. The patch recovered 40 of 40 missing durations versus zero before. Both made 40 simulated tab calls and no per-video requests. Separate traced Python allocation peaks were 142,304 and 142,992 bytes. These timings exclude the network.

### 2027-01-01 — TubeHaus main review closed through `c5cd3069`

All [seven main commits](https://github.com/biolend83/tubehaus/compare/e585a9d1...c5cd3069) are closed. Server/web 1.0.44 includes #762, #765, #766, #777 and #778. The validation results above apply to those five changes.

Exclude main [`6f903414` (#759)](https://github.com/biolend83/tubehaus/pull/759) and [`c5cd3069` (#780)](https://github.com/biolend83/tubehaus/pull/780) because both TV reviews mention desktop. The same exclusion applies to android-app [`243410d2` (#702)](https://github.com/biolend83/tubehaus/pull/702) by title. No code or tests from these three commits were imported. The history-only merge covers main alone. Server read-ahead (#529) remains disabled.

[#772](https://github.com/biolend83/tubehaus/issues/772#issuecomment-8258146120) closed after a successful rerun with another IP address. [#771](https://github.com/biolend83/tubehaus/pull/771) closed without merging. Keep the existing playback client order.

### Baldeddu TV 1.0.45 — Channel memberships

[Server/web 1.0.45](RELEASE-1.0.45.md) includes the fork's members-only filter. The server caches restrictions for one hour and skips restricted entries in subscriptions, Home and playlists. The web player advances immediately on recognized membership errors. The feed test covers expiry and public titles. The offline browser check covers playlist navigation. Keep server read-ahead (#529) disabled.

### 2027-01-02 — TubeHaus 3.1.2 against Baldeddu TV `e47fddef`

[Server 3.1.2](https://github.com/biolend83/tubehaus/releases/tag/v3.1.2) covers 21 of the [25 new main commits](https://github.com/biolend83/tubehaus/compare/c5cd3069...a8fdfc95) through `4eab7669`. [App 3.1.2](https://github.com/biolend83/tubehaus/releases/tag/app-v3.1.2) covers all [18 new android-app commits](https://github.com/biolend83/tubehaus/compare/243410d2...5b4c9f25). The two counts are separate. Six main commits and four Android commits shipped in 1.0.46.

#### Published in [Baldeddu TV 1.0.46](https://github.com/GoryNickel9/baldeddu-tv/releases/tag/app-v1.0.46)

[Commit `b943c8bd`](https://github.com/GoryNickel9/baldeddu-tv/commit/b943c8bd) shipped on the Raspberry Pi and in the signed Android APK. See the [release notes](RELEASE-1.0.46.md) and [validation report](VALIDATION-1.0.46.md). Keep these ten ports out of future recommendations, including equivalent changes under new commit IDs. Revisit only new behavior or a reproduced regression.

| Branch | TubeHaus commit | Shipped behavior |
|---|---|---|
| main | `7119d14a` | Video rooms mark each viewer's own playback commands and reactions without exposing other participants' identifiers. |
| main | `bdff4b93` | Server and web prefer plain audio while preserving languages available only with voice boost or DRC. |
| main | `8e1ad20f` | SABR resumes interrupted segments and retries from the start when offsets disagree. Server read-ahead (#529) remains disabled. |
| main | `d1cf4472` | Shorts vary channels and topics across batches while retaining the fork's filters and personal ranking (#576). |
| main | `e9667590` | Live playback adjusts the presentation delay and skips the retry pause when new media arrives. |
| main | `8ea9f308` | The server handles live chat emoji, Shorts ages and view counts next to channel names containing digits. |
| android-app | `8005b1ef` | Android applies the same language-preserving audio selection to direct and server playback. |
| android-app | `86193818` | Android separates Shorts ages from views and avoids counting digits in channel names as views. The server handles chat emoji. |
| android-app | `6d272e24` | Android adjusts background autoplay, car repeat handling and Fire TV search visibility. |
| android-app | `963fff89` | Full-screen controls accommodate large text. |

#### Other January 2 decisions

| Branch and revision | Assessment |
|---|---|
| main `57386e5c` | **Medium.** Consider saving finished broadcasts once they become videos if automatic saving is enabled. |
| main `a85a6359`, `cf1a2a73` | **Medium.** Related pagination already exists. Check continuation handling and concurrent viewer counts. Test TV client compatibility before changing the Samsung identifier. |
| main `9cb1a98a`, `a50e905a` | **Low.** Shared playlist notifications and next-video wording. Preserve custom playlist sync. |
| main `0d54ace8`, `a49f2d0c`, `27854183`, `20a5b676`, `5b8dae60`, `b0ae43b5`, `4f71caef` | Existing public worker exclusion applies to the single Pi. No worker deployment or tunnel changes. |
| main `c19d1567`, `c83d78b7`, `4eab7669`, `c198f640` | Skip packaging, release metadata and previously excluded guest-room behavior. |
| main after the stable tag | **Medium, development only.** Check [#787](https://github.com/biolend83/tubehaus/pull/787) (`2f835f43`) for duplicate live CORS headers on the fork. Low priority for TV notification scrolling (`a8fdfc95`). Exclude `2193b79d` under the desktop review-note rule. |
| android-app `00ac9e58` | **Medium.** Check the permission hint for remote control of another device. |
| android-app `5f4c5b66`, `c3c641fe` | Tablet layout already addressed in 1.0.43. Translation depends on #732, which remains pending a physical device test. ADB previously detected no device. |
| android-app `87b7c649`, `5b4c9f25`, `bf298bf0`, `cfbaabab` | Defer Hindi changes and associated tests, F-Droid packaging and release metadata. Keep the fork's updater. |
| android-app `fb0c2ae1`, `ae07f857`, `8a0f1ea3`, `abd7b8a9`, `39445958`, `e29b7b86`, `3a50f51e` | Skip desktop references, desktop UI branding and Music. Do not copy generated bundles. |

**Initial review before 1.0.46.** Twelve focused tests passed on the unchanged fork. Selected upstream room, resume and audio diffs passed whitespace checks. No new code, hardware tests or merge. No new [TubeHaus advisory](https://github.com/biolend83/tubehaus/security/advisories) or direct dependency match in the reviewed GitHub updates since January 1. Dependabot remains disabled, so transitive coverage is incomplete.

Review only commits after [`a8fdfc95`](https://github.com/biolend83/tubehaus/commit/a8fdfc95c9b94554231fe6e00d77843d886b75ea) on `main` and after [`5b4c9f25`](https://github.com/biolend83/tubehaus/commit/5b4c9f2569e3eb55d9248a6890e76c40c03206e1) on `android-app`. Keep only unresolved January 2 proposals and #732 visible until decided. Skip duplicates of closed proposals.

The 1.0.30 review is closed. Keep all 144 remaining TubeHaus commits through `41edb3dc` on main and `ab535258` on android-app off the candidate list, regardless of priority. This decision does not change which features shipped. For future comparisons, skip any commit that mentions "desktop" anywhere in its Git message, title, area or review note, regardless of case, even if it also affects other platforms.

Do not propose the five published 1.0.33 ports again — `836029bb` (#631, #633), `6044c70b` (#626, #629), `086b12d5` (#658), `3e38494b` (#454, #659) and `095af10c` (#642). Revisit only new behavior or a reproduced regression.

Do not propose completed work again. This includes #485, #504, the four fixes in 1.0.24 (#572, #557, #535 and #564), the six changes in 1.0.26, the five in 1.0.27, the six in 1.0.28 (`1283537a`, `68dcbcac`, #583 with #591, #586, #616 and #518), the five in 1.0.29 (#523, #542, #540, #549 and #559) and the five in 1.0.30 (#530, #554, #546, #544 with #592, and #545).

Published entries supersede earlier proposals. Match by behavior across release notes, merges and different commit IDs. Revisit only new behavior or regressions. Keep server read-ahead (#529) disabled and continue to exclude Music. Keep offline search separate.
