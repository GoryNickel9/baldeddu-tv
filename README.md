<p align="center"><img src="brand/baldeddu-tv.svg" alt="" width="84"></p>

# Baldeddu TV

Baldeddu TV is a self-hosted YouTube client for web browsers, Android phones, tablets and Android TV. You can group subscriptions, manage playlists while watching a video and share a library across devices through your own server.

This project is an independent fork of TubeHaus. The first release was based on TubeHaus 2.9.0. Some configuration variables and service names still use the original project name for compatibility.

## Choose a setup

| Goal | Start here |
| --- | --- |
| Run a server and web player on an ARM64 host | [Deploy the prebuilt containers](#deploy-the-prebuilt-containers) |
| Use a phone, tablet or TV | [Install the Android app](#install-the-android-app) |
| Work on the web app or server | [Run from source](#run-from-source) |
| Build the Android app or run the tests | [Development and testing](#development-and-testing) |

## Deploy the prebuilt containers

You need a 64-bit ARM Linux host, Docker and Docker Compose. From the repository root, run the following commands.

```sh
cd deploy/homelab
docker compose pull
docker compose up -d --wait
docker compose ps
```

Open [the web player](http://localhost:8080) on the host. On first launch, follow the setup screen. If it asks for a setup code, read it from `docker compose logs server`. Keep that code private.

By default, the web service listens on the host's loopback interface. To use a different address, create a `.env` file next to [compose.yaml](deploy/homelab/compose.yaml). Set `TUBEHAUS_PORT` to the host address and port, and `TUBEHAUS_URL` to the URL users will open. For example, a reverse proxy on the same host can forward requests to the following local endpoint.

```dotenv
TUBEHAUS_PORT=127.0.0.1:8080
TUBEHAUS_URL=https://video.example.org
```

Replace the example URL with your own and run `docker compose up -d --wait` again. The proxy must already be configured to serve that URL.

### Which container images do I need?

The [ARM64 deployment](deploy/homelab/compose.yaml) uses two images. Compose pulls both from the registry.

| Image | Service | Purpose |
| --- | --- | --- |
| `baldeddu-tv` | `server` | Handles video requests, accounts, libraries and playback history |
| `baldeddu-tv-web` | `web` | Serves the browser interface and forwards API requests to the server |

To update, run `docker compose pull` followed by `docker compose up -d --wait` in the same directory. To reproduce a particular build, pin both images to the same full Git commit tag. The [build workflow](.github/workflows/homelab.yml) tests the two images together before publishing them.

Back up the `data` and `warp` volumes before migrating. Stop the old services before copying the volumes and preserve file ownership and permissions. Avoid `docker compose down -v` if you want to keep those volumes.

## Install the Android app

1. Open **Releases** in this repository and select the latest stable release tagged `app-v*`.
2. Download `BaldedduTV.apk`. You can verify it against the accompanying `SHA256SUMS.txt`.
3. Install the APK on the device. For an update, install the new signed APK over the previous release.
4. To share your library, connect to the same server and sign in with the same account you use on the web.

Baldeddu TV and TubeHaus can be installed side by side. They keep separate local data. Debug builds use a different signing key.

## Watching videos

- **Subscriptions** lists regular uploads in chronological order. Shorts have their own feed. Use channel groups to narrow the Home feed.
- **Playlists** can be edited while a video plays. Click the trash icon on the web or tap **×** on Android to remove a video from Watch Later, Liked videos or a playlist you own. The current video keeps playing. Removing a video from Liked videos also removes the like.
- **Related videos** lists up to 50 distinct videos per watch page on the web, including results loaded as you scroll.
- **SponsorBlock** opens from the shield marked **i** immediately before Autoplay in the web player. Review existing segments, choose automatic skipping, a manual button or no action for each category or mark a new segment. On Android, use the SponsorBlock action below the video. Preview your selection before confirming a submission.
- **DeArrow** lets you compare community titles and thumbnails with the originals. You can enable titles and thumbnails separately or set exceptions for individual channels.

In the web profile menu, middle-click **History**, **Manage subscriptions** or **Settings** to open the destination in a new tab without interrupting playback.

## Data and privacy

Library sync and settings sync are separate. You can turn off settings sync on one device and keep your library connected. The [settings guide](docs/IMPOSTAZIONI.md) describes the shared preferences and device-specific controls in Italian.

SponsorBlock segment lookups send the first four characters of a hash of the video ID. Confirming a public segment submission sends the full video ID, duration, time range, category, client version and a random contributor ID stored on the device. A confirmed vote sends the segment ID, vote and contributor ID. See the [SponsorBlock guidelines](https://wiki.sponsor.ajay.app/w/Guidelines) before contributing.

DeArrow looks up suggestions by hash prefix. A remote thumbnail request shares the video ID and selected timestamp with the thumbnail service. Choose **Local only** to avoid external frame requests. If local extraction fails, the original thumbnail stays visible.

Machine translation sends subtitle text or video titles and language codes to Google Translate. If Google cannot translate subtitles, the server can send them to a configured LibreTranslate instance.

## Reverse proxies

Leave `TUBEHAUS_TRUSTED_PROXIES` empty unless another proxy connects to Caddy. In that case, specify only the verified addresses or CIDR ranges of that proxy, separated by spaces. Set `TUBEHAUS_PUBLIC_PROXIES` to the number of additional public proxy hops verified in your deployment. Check that two independent clients have distinct addresses in the server logs before relying on per-client limits.

## Import video links

Save one YouTube video link per line in a `.txt` file and select it in the library importer. The filename becomes the playlist name. Use `Video piaciuti.txt` for liked videos or `Guarda più tardi.txt` for Watch Later. Importing a playlist does not mark its videos as watched.

See the [upstream review log](docs/UPSTREAM.md) for changes adopted from TubeHaus.

## Run from source

The [root Compose file](docker-compose.yml) mounts the local web files and builds the server from the checkout. It uses different service names from the prebuilt ARM64 deployment.

1. Copy [`.env.example`](.env.example) to `.env` if you do not already have one.
2. Set `TUBEHAUS_SITE` and the public URL and port bindings for your environment. The example file covers local HTTP and reverse proxy setups.
3. From the repository root, run `docker compose up -d --build`.
4. Open your configured URL. If prompted for a setup code, run `docker compose logs tubehaus`.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| The web player cannot reach the server | Run `docker compose ps` in the deployment directory. For the ARM64 setup, inspect `docker compose logs web server` and check `/api/p/health` on your instance. |
| Subtitles use the wrong source language | Select the intended caption track before translating. The server uses the track language when available and falls back to automatic detection. |
| An Android update will not install | Check that the installed app and the downloaded APK are both stable builds signed with the same key. |
| The Android app closes unexpectedly | Reopen the app and copy the error log from **Settings → About**. Review the log for private information before sharing it. |

## Development and testing

The [web client](web), [Python server](server) and [tests](tests) live alongside the [Android](android), [desktop](desktop) and [shared Kotlin](common) sources.

### Web and server

Use Node.js 22 and Python 3. Run these checks from the repository root.

```sh
node --test tests/*.mjs
node scripts/i18n-check.mjs --strict
python3 -m unittest discover -s tests
```

### Android and Android TV

Use JDK 21 and Android SDK Platform 37.0. OkHttp 5.5.1 requires this compile SDK.
The app still targets API 36 and supports devices from API 25. On Windows, replace `./gradlew` with `.\gradlew.bat`.

```sh
./gradlew :android:testDebugUnitTest :android:assembleDebug
```

With a phone emulator or test device connected, run `./gradlew :android:connectedDebugAndroidTest` to exercise the interface.

## License and credits

Baldeddu TV builds on TubeHaus and the work of its contributors. The server and web client use [AGPL-3.0](LICENSE). The native apps and shared code use [GPL-3.0](LICENSE.android). The [SponsorBlock assets](web/y/lib/sponsorblock/README.md) include their own attribution and license.

Baldeddu TV is independent of YouTube and Google. It does not host a video catalog. Respect content rights and the terms of the services you use.
