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

## 2026-12-15 — Profile isolation and subscription dates

The latest stable TubeHaus releases remain [server 2.10.0](https://github.com/biolend83/tubehaus/releases/tag/v2.10.0) and [app 2.9.0](https://github.com/biolend83/tubehaus/releases/tag/app-v2.9.0). The three commits below are development changes. Neither range changes the web client or dependency versions. No new [project advisory](https://github.com/biolend83/tubehaus/security/advisories) or new GitHub advisory for the checked OkHttp, Okio, Media3 ExoPlayer, yt-dlp, bgutil and Caddy packages surfaced since the previous check. Fork Dependabot alerts remain disabled.

### Profile switching — fixes pending approval

Both reports concern local app state. The relevant Store, AppState and OfflineJvm sources match across fork `main` at `0b984909`, tag `app-v1.0.22` at `fb7aabfd` and the desktop test build. An isolated JVM probe used two synthetic profiles and a dummy file.

1. [#525](https://github.com/biolend83/tubehaus/issues/525) — Profile B saw A's download entry. With separate folders, running `prune()` under B removed the entry from A's list. The file stayed on disk. With a shared folder the entry survived but remained visible to both. Scope the index, queue and cleanup to the owner. Preserve legacy files and entries until ownership is clear.
2. [#524](https://github.com/biolend83/tubehaus/issues/524) — B inherited A's incognito state and history recording stayed paused. Keep the session flag per profile in memory and restore A's choice on return.

Before release, test migration, both folder configurations, queued downloads, PIN-protected profiles, switching back and restarting on Android. The probe did not establish access to protected files or disclosure of browsing history.

### Reviewed commits

| Branch | Commit | Decision and evidence |
| --- | --- | --- |
| main | [20553439](https://github.com/biolend83/tubehaus/pull/511) | Skip the Apple sideloading guide. Documentation only, outside the fork's distribution targets. |
| main | [e0bdedaf](https://github.com/biolend83/tubehaus/pull/519) | Exclude under the Music policy. The server adds song metadata to video responses. No independent video or audio track fix. |
| android-app | [d9918897](https://github.com/biolend83/tubehaus/pull/517) | Pending approval. Extend relative date parsing and initialize language and region for background requests. Keep Italian, localized titles, exact timestamps and per-channel RSS handling. Skip the global one-hour RSS pause. This supersedes the English-only proposal at `d6604d5e`. |

All six desktop `SubscriptionFeedTest` cases passed. In the fork, `YouTube.ago` recognized “3 ore fa” and “3 days ago” but returned null for “vor 3 Tagen” and “hace 3 horas”. Verify ordering, live tabs, background alerts and Android Auto before adopting the change. Desktop 720p at `a549b087` remains deferred.

### Open proposals to monitor

- Server `main` — [#530](https://github.com/biolend83/tubehaus/pull/530) at `2758342e` targets slow SABR audio seeks on long videos. The fork also requests audio alone. Reproduce the reported 502 and measure latency and bandwidth with the extra video track before considering a port. Check audio selection and Shorts. [#529](https://github.com/biolend83/tubehaus/pull/529) at `cd55fb4b` needs Raspberry Pi memory and network measurements. [#518](https://github.com/biolend83/tubehaus/pull/518) at `0df37ef8` concerns POSIX-only invite permission assertions in Windows tests.
- Apps `android-app` — Review [feed durations](https://github.com/biolend83/tubehaus/pull/521) at `af0a83f7`, [desktop previews](https://github.com/biolend83/tubehaus/pull/522) at `85f1320b` and [background errors](https://github.com/biolend83/tubehaus/pull/523) at `5e357715` after upstream review. [TV remote focus](https://github.com/biolend83/tubehaus/issues/531) and [desktop autoplay](https://github.com/biolend83/tubehaus/issues/526) remain unverified. No device or live playback tests ran.

## 2026-12-16 — Home isolation and interrupted playback

Reviewed TubeHaus `main` after `e0bdedaf` and `android-app` after `d9918897` against fork `main` at `0b984909`. Also checked the affected paths in [Baldeddu TV 1.0.23](https://github.com/GoryNickel9/baldeddu-tv/releases/tag/app-v1.0.23) at `31f531eb`. The [stable releases](https://github.com/biolend83/tubehaus/releases) remain server 2.10.0 and app 2.9.0. The changes below are on development branches. No port or merge approved.

### Confirmed in the fork — pending approval

1. **Privacy, common app code** — [#532](https://github.com/biolend83/tubehaus/issues/532) remains open on the app side at `fab618a3`. In an isolated desktop JVM test, `AppState.switchPerson` selected B but left A's synthetic video in `HomeCache`. B could also read A's `home.json` when their recommendation profile names matched. A different name returned an empty snapshot. The tested HomeScreen, Store and AppState sources match both fork revisions. Key memory and disk caches by person and recommendation profile, invalidate outstanding loads on switch and test delayed responses, restarts and Shorts. Keep per-person preferences and Takeout filters intact. This adds to [#524](https://github.com/biolend83/tubehaus/issues/524) and [#525](https://github.com/biolend83/tubehaus/issues/525), which remain pending.
2. **Stream integrity, main** — [#535](https://github.com/biolend83/tubehaus/pull/535) at `e1c69831`. In an isolated test of each revision's `_pipe_resume`, a cut after `ab` followed by a correct 206 produced `abcd`. Both fork revisions forwarded `ababcd` after a full 200 and `abbcd` after a 206 starting one byte early. Upstream stopped at `ab` and closed the connection in both invalid cases. Prioritize checking status and Content-Range and closing incomplete responses. Evaluate the separate three-times-bitrate reconnect threshold only after measuring stalls, retries and traffic on slow links.

### Other reviewed commits

| Branch | Commit | Decision and evidence |
| --- | --- | --- |
| main | [b89463bd](https://github.com/biolend83/tubehaus/pull/530) | Pending playback tests. SABR requests the smallest video alongside audio when available, even for ordinary audio requests. The fork requests audio alone. Measure extra traffic, seek latency and timeouts on long videos, alternate audio and Shorts before adoption. |
| main | [920ec17f](https://github.com/biolend83/tubehaus/pull/520) | Exclude Music. The web player, media keys, autoplay and Shorts changes coordinate with the song player. No standalone video fix identified. |
| main | [845ae9f4](https://github.com/biolend83/tubehaus/pull/518) | Pending approval. On Windows the isolated fork invite test failed in password and SSO modes at the unguarded permission assertion (0666 vs 0600). Apply the existing POSIX guard to that assertion only. Keep the reservation checks everywhere. |
| main | [ae3e219f](https://github.com/biolend83/tubehaus/pull/529) | Defer optional read-ahead. Upstream defaults to off and reports about 100 MB per 1080p60 viewer at 180 seconds. Measure Raspberry Pi RAM, network use and startup before considering it. |
| main | [4fae80fc, 3e5f3e4a and merge e7d5f5bd](https://github.com/biolend83/tubehaus/pull/534) | Skip upstream download links and account wording. Only the English and Vietnamese READMEs changed. The fork distributes its own builds. |
| android-app | [6c97032f](https://github.com/biolend83/tubehaus/pull/523) | Pending review. Isolate failed UI tasks and handle file and profile switch errors. The fork already supervises the app scope, but screen scopes still use Quiet alone. Test cancellation, write failures and unreadable files before adapting video screens. This change does not isolate profiles. |
| android-app | [9e165ea4](https://github.com/biolend83/tubehaus/pull/522) | Pending approval. Desktop hover previews still start shared stream lookups in the card scope. Test failed lookups, leaving the card and joining a pending request before moving lookups to the supervised app scope. |
| android-app | [fab618a3](https://github.com/biolend83/tubehaus/pull/521) | Optional. The fork checks the Videos tab once per channel. Upstream adds retries and Live tab lookups for ended streams. Measure requests and verify duration badges without altering recommendation order or Shorts filtering. |

### Security and verification limits

No new [TubeHaus advisory](https://github.com/biolend83/tubehaus/security/advisories) or dependency manifest change surfaced. No matching new GitHub advisory was identified for the checked direct dependencies. The [semver advisory](https://github.com/advisories/GHSA-rfgr-cjwv-66j6) warrants checking build tooling separately. The SABR bundles reference semver in a comment and package metadata only. Fork Dependabot alerts remain disabled. Upstream [closed the engine check](https://github.com/biolend83/tubehaus/issues/533#issuecomment-7766071664) after a successful rerun. No live playback, physical Android, Raspberry Pi or full regression tests ran.

## 2026-12-17 — Public server access, profile changes and playback

Reviewed 8 commits on TubeHaus `main` after `e7d5f5bd` and 18 on `android-app` after `fab618a3`. Fork baseline `76bb356b`. The [published Android build](https://github.com/GoryNickel9/baldeddu-tv/releases/tag/app-v1.0.23) comes from `31f531eb`. The [stable TubeHaus releases](https://github.com/biolend83/tubehaus/releases) remain server 2.10.0 and app 2.9.0. The user approved #572 and #557, then #535 and #564 together for deployment. No upstream merge was requested.

### Baldeddu TV 1.0.24 — server and web

1. **Access control**, main [cba4b294, #572](https://github.com/biolend83/tubehaus/pull/572). Applied locally. Public and guest requests now require an exact method and path for stateless video operations. Keep the fork's DeArrow metadata endpoint and the direct audio redirect without a download title. The original filter blocked 0 of 15 reported video cases. The new filter blocks all 15 plus four additional cases in both modes. Keep Music excluded.
2. **Admin lockout**, main [b54e00f1, #557](https://github.com/biolend83/tubehaus/pull/557). Applied locally. Before saving, resolve the environment and proposed settings together. Reject public mode without accounts unless a settings password or usable admin token remains. Preserve the previous configuration on rejection. The page explains the requirement and receives only a flag for token availability. Existing locked deployments still need administrator recovery.
3. **Playback integrity**, main [e1c69831, #535](https://github.com/biolend83/tubehaus/pull/535) and [fabf09fc, #564](https://github.com/biolend83/tubehaus/pull/564). Integrated together. Resume from the original response's byte range, verify the replacement starts at the next byte and bound output by the promised length. Close incomplete responses when the offset is ambiguous. Slow connections use three times the average stream bitrate, with a 256,000 B/s floor and 3,000,000 B/s ceiling. This threshold only determines when to reconnect. The user explicitly excluded [ae3e219f, #529](https://github.com/biolend83/tubehaus/pull/529). No read-ahead worker or buffer was added.

### Apps — privacy and data integrity

| Branch | Commit | Decision and evidence |
| --- | --- | --- |
| android-app | [8d53d2b5, #548](https://github.com/biolend83/tubehaus/pull/548) | Prioritize a selective port for #532. The fork lacks the person check on Home snapshots and still switches files without recovery. Upstream resets Home and TV state, isolates pending sync work and recovers interrupted switches. Test two users, late responses, write failures, multiple windows, recommendations and Shorts. Keep #524 open. Incognito still uses a shared session flag. |
| android-app | [152fc690, #547](https://github.com/biolend83/tubehaus/pull/547) | Pending adaptation for #525. Upstream preserves downloads across folder changes but explicitly keeps a device-wide list. Separate ownership and queues before adopting migration logic. Test missing storage, same and different folders, PINs and existing entries without deleting or silently reassigning files. |

### Other reviewed changes

| Branch | Commit | Decision and evidence |
| --- | --- | --- |
| main | [dc533ced, #553](https://github.com/biolend83/tubehaus/pull/553), [c3f63e0c, #554](https://github.com/biolend83/tubehaus/pull/554) | Keep the fork's on-demand live chat and replay, hidden comments and late chat token handling. Three chat tests passed. Check returning from the mini player separately. The fork still discards a late response after leaving the page. |
| main | `3f2fca58`, [976f1ca0, #556](https://github.com/biolend83/tubehaus/pull/556), [a10e67bc, #571](https://github.com/biolend83/tubehaus/pull/571) | Exclude Music retries, public lookup permissions and the mobile player control. Keep the public filter independent of #556. |
| android-app | [48d4e993, 90e00015, d3f588f7, #537](https://github.com/biolend83/tubehaus/pull/537), [84dffe2a, 0354e556, 54dbf532, #538](https://github.com/biolend83/tubehaus/pull/538) | Pending desktop tests. The fork's proxy stops on a 403. Evaluate stall recovery and refreshing expired addresses for the same file. Check range boundaries, pause, network changes, audio selection and offline playback. |
| android-app | [2ecd2259, #541](https://github.com/biolend83/tubehaus/pull/541), [2b8b6303, #540](https://github.com/biolend83/tubehaus/pull/540) | Measure before adopting. Desktop still skips rendering held frames. The reported 0.6 s startup gain is upstream's measurement. JVM mirror retries may help on network or CDN failures. Check duplicate traffic, cancellation and proxy settings. |
| android-app | [f8ce0e88, 3487b56d, #542](https://github.com/biolend83/tubehaus/pull/542), [75cda7aa, #549](https://github.com/biolend83/tubehaus/pull/549), [6de24aaa, #559](https://github.com/biolend83/tubehaus/pull/559) | Pending approval. The fork silently ignores failed watch details and unavailable folder pickers. Offer a retry and explain missing folder support. Test TV remote navigation out of text fields with the keyboard open and closed (#531). |
| android-app | [15d1e119, #539](https://github.com/biolend83/tubehaus/pull/539), [060ea0b7, #552](https://github.com/biolend83/tubehaus/pull/552), [a5b64821, #558](https://github.com/biolend83/tubehaus/pull/558) | No direct port. Upload-hour ties, unique imported IDs and bounded top-bar height are already handled. The fork groups desktop sound and quality under the player. #552 only addresses navigation to Autoplay. Keep the separate new-window behavior in #526 open. |
| android-app | [41355ad3, #573](https://github.com/biolend83/tubehaus/pull/573) | [Media3 1.11.1](https://developer.android.com/jetpack/androidx/releases/media3#1.11.1) already ships in 1.0.23. Fork main still declares 1.7.1. Preserve the release fix in the next build. Defer server-based links for Shorts, channels and playlists to avoid sharing a private server address by default. Check stacked switches against the fork's own theme. Exclude Music changes. |

### Checks and remaining work

No new [TubeHaus advisory](https://github.com/biolend83/tubehaus/security/advisories) or matching new GitHub advisory surfaced for the checked direct dependencies. Fork Dependabot alerts remain disabled. The maintainer's #572 fix takes priority even without a new advisory.

The initial comparison used synthetic inputs. The fork passed one baseline public-mode test, three web chat tests and 17 JVM tests for upload times and link lists. Upstream main passed 17 selected tests for public mode, settings, resume and slow connections.

After applying #572 and #557, all 52 targeted Python tests passed. An offline Edge test in Italian covered missing credentials, account changes, a valid submission, password removal and token availability. Strict localization checks passed for 807 keys.

On isolated fork `76bb356b` with just these fixes, 55 web tests passed. Of 612 Python tests, 608 passed, three needed Caddy and one failed at `test_taxonomy.py:85`. The same history-cache failure reproduced on unmodified `76bb356b`. With the existing tracked local edits, including a separate taxonomy cache change, 57 web tests and 625 Python tests passed. The three skipped proxy tests passed separately with Caddy 2.11.9. No Raspberry Pi, physical device or live playback checks ran.

The 1.0.24 candidate passed all 65 targeted server tests, including 13 for slow connections and interrupted streams. The simulated eight-byte file now returns exactly the final four requested bytes. The isolated suite passed 621 of 625 Python tests. Three Caddy checks passed separately with 2.11.9. The baseline history-cache failure at `test_taxonomy.py:85` remains. All 55 web tests and the 807-key translation check passed. The server API stays at 2.9.0. No Android changes.

For the next comparison, review commits **after** `cba4b294` on TubeHaus `main` and **after** `41355ad3` on `android-app`. Treat #572, #557, #535 and #564 as integrated in 1.0.24. Keep #529 disabled. Preserve the earlier pending decisions, including #517, #518, #522, #523, #524, #525, #526, #530 and desktop 720p. The last history-only merge remains `c7777d78`.
