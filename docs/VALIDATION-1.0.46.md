# 1.0.46 candidate verification

Local changes only. The Pi continued to serve 1.0.45. No release tag, version bump or signed release APK. Server read-ahead (#529) stays off. The range regression in `tests/test_stream_pieces.py` checks the client write position before each fetch.

## Scope

| TubeHaus commits | Behavior in Baldeddu TV |
| --- | --- |
| 7119d14a | Video rooms report who initiated playback and reactions with a viewer-specific flag. Other members' credentials stay on the server. |
| bdff4b93, 8005b1ef | Prefer plain audio and keep languages available only through voice boost or DRC on server, web and Android. |
| 8e1ad20f | Resume interrupted SABR segments and fall back when offsets do not match. |
| d1cf4472 | Vary Shorts across batches, retain blocking and personal ranking, limit metadata waits to 250 ms per batch. |
| e9667590 | Adjust live presentation delay and remove the retry pause when new media arrives. |
| 8ea9f308, 86193818 | Parse numeric channel names, views and ages. The server handles chat emoji. The fork lacks a separate native live chat parser. |
| 6d272e24, 963fff89 | Adjust background autoplay, car repeat handling, Fire TV search visibility and large-text player controls. |

## Raspberry Pi 5

The benchmark ran offline in disposable containers with one CPU and 768 MiB. Both trees loaded the original BotGuard bundle. The candidate also loaded the split SABR bundle. To repeat with a clean export of e47fddef as the first directory, run `python3 -B scripts/benchmark_146.py /path/to/base . --js deno` from the candidate root.

| Metric | Baseline | Candidate |
| --- | ---: | ---: |
| Interrupted stream, UMP bytes | 182,301 | 150,305 |
| Elapsed time, ms | 565.45 | 555.36 |
| Process CPU, ms | 69.15 | 59.79 |
| Three ready live segments, scheduling wait, ms | 2,002.76 | 0.03 |
| Poll without progress, ms | 1,001.25 | 1,001.40 |
| Rank 100 Shorts and choose 10, ms | 0.530 | 0.987 |
| Distinct topics per 10 | 7.15 | 7.90 |
| Items matching channels in the preceding five | 5.76 | 1.68 |

The SABR fixture cuts the second of three 50,000-byte segments at 32,000 bytes. It verifies reconstructed content and counts response bytes across retries. Five measured trials followed one warmup. The 17.6% saving applies to this cut. CPU and elapsed times can vary across runs.

The live check runs the scheduler in isolation with three ready pieces over three trials and one empty poll. It excludes network latency, player startup and rebuffering. Shorts uses seed 146 and 21 runs of 20 synthetic batches. Times are medians of batch averages. Counts are means. Metadata requests and real account histories are outside the measurement.

## Local checks

| Command | Passed | Skipped | Failed |
| --- | ---: | ---: | ---: |
| `python -B -m unittest discover -s tests` | 734 | 5 | 0 |
| Node test runner over `tests/*.mjs` | 149 | 1 | 0 |
| `gradlew :android:testDebugUnitTest` | 362 | 1 | 0 |

The Android build used an isolated copy with the same changed Kotlin files. `:android:assembleDebug` and `node scripts/i18n-check.mjs --strict` both succeeded. Python and Node ran in the main working tree at 072fe238 with the candidate changes.

## Remaining checks

ADB listed no device. Test background playback, car controls, TV search and large text on hardware. Check startup and buffering on a real live stream before release. Keep #732 pending.
