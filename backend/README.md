# re:collect API

FastAPI backend for analyzing Spotify track metadata into mood coordinates.

## Setup

1. Create a Spotify app in the Spotify Developer Dashboard.
2. Use `.env.example` as the template for `.env`.
3. Fill in `SPOTIFY_CLIENT_ID` and `SPOTIFY_CLIENT_SECRET`.
4. Add this redirect URI in your Spotify app settings:

```text
http://127.0.0.1:8000/spotify/callback
```

If you use a different callback URL, update `SPOTIFY_REDIRECT_URI` in `.env` and in the Spotify dashboard.
5. Install dependencies:

```bash
pip install -r requirements.txt
```

6. Start the API:

```bash
python main.py
```

The API runs at `http://localhost:8000`.

## Spotify endpoints

- `GET /spotify/status` checks whether Spotify credentials are configured.
- `GET /spotify/connect` shows a browser page for connecting Spotify.
- `GET /spotify/reconnect` clears the saved user token and starts connection again.
- `GET /spotify/login` opens Spotify authorization for current playback access.
- `GET /spotify/auth-url` returns a Spotify authorization URL for frontend apps.
- `GET /spotify/currently-playing` returns your current Spotify track and playback metadata.
- `GET /spotify/search?q=artist or song&limit=10` searches Spotify tracks and returns metadata for the mood engine.
- `GET /spotify/tracks/{track_id}` returns one Spotify track.
- `POST /process-spotify-track/{track_id}` fetches a Spotify track and runs the existing mood analysis.
- `POST /process-currently-playing` fetches the current Spotify track and runs the existing mood analysis.

The existing `POST /process-echo` endpoint still accepts manually supplied metadata:

```json
{
  "name": "Song title",
  "artist": "Artist name",
  "genres": ["pop"],
  "popularity": 80,
  "durationMs": 210000
}
```

## Login from a frontend

Do not call `/spotify/login` with `fetch` or from Swagger's "Try it out" button. OAuth login must happen as a normal browser navigation.

The easiest option is to open this URL directly in your browser:

```text
http://127.0.0.1:8000/spotify/connect
```

If `/spotify/status` shows `missingScopes`, open this URL and approve Spotify again:

```text
http://127.0.0.1:8000/spotify/reconnect
```

Use one of these patterns:

```js
window.location.href = "http://127.0.0.1:8000/spotify/login";
```

Or fetch the URL first, then navigate:

```js
const response = await fetch("http://127.0.0.1:8000/spotify/auth-url");
const data = await response.json();
window.location.href = data.url;
```
