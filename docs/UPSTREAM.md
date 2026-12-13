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

Eight later commits through `81357719` remain pending. Run `git log --reverse --oneline HEAD..upstream/main` after fetching upstream to see outstanding changes. This review covers only main. The separate android-app baseline remains `8c37d270`.

Validation before merging passed on Linux with 534 Python tests. All 36 Node tests and the strict localization check passed. Regression cases cover repeat imports, Italian filenames and preservation of the Takeout watch index.
