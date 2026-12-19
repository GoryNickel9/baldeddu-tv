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
| [Android networking](https://github.com/biolend83/tubehaus/commit/d5415288) `d5415288`, `e07946f6`, `40af8a59`, [pagination](https://github.com/biolend83/tubehaus/commit/bab0e06f) `bab0e06f` | **Performance.** Measure startup, wasted traffic, battery and peak heap before enabling Cronet, extra Shorts downloads or a larger heap. The fork already prepares adjacent streams and adapts memory use. Benchmark the four-row pagination trigger separately. Server read-ahead stays disabled. |
| [TV sign-in](https://github.com/biolend83/tubehaus/commit/6504248e) `6504248e`, `dd79ef03`, `78cecf37`, `67c27f82`, `3a689958`, `d7f7a602` | **Features.** Keep TV sign-in separate until token storage is isolated per profile. Evaluate automatic downloads, live chat, simple mode, TV screens and seek controls individually against the existing library, account and playback controls. |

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
| android-app · [#592](https://github.com/biolend83/tubehaus/pull/592) `7178fb11` | **Optional navigation.** This depends on the earlier Previous-video feature. The fork currently seeks by chapter or returns to the start. Only consider restoring the previous video's queue and restarting finished videos together with that feature. |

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

## Next comparison

Review commits **after** [`d7545696`](https://github.com/biolend83/tubehaus/commit/d754569621f2603f6f01ab04b8464c948d7a87e2) on TubeHaus `main` and **after** [`d9018525`](https://github.com/biolend83/tubehaus/commit/d90185259fde17d24e7906cc20608fff540b7670) on `android-app`. The last history-only merge remains `c7777d78`.

Do not propose completed ports again, including #485, #504, the four fixes shipped in 1.0.24 (#572, #557, #535 and #564) and the six changes shipped in 1.0.26 above. If a later upstream release repeats a fix, review only new behavior or regressions.
