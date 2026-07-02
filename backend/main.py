import asyncio
import os
import secrets
import uvicorn
import sqlite3
import time
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, RedirectResponse
from models import SpotifySearchResponse, SpotifyTrack, TrackData
from mood_engine import calculate_coordinates
from settings import load_env_file
from spotify_client import SpotifyAPIError, SpotifyClient, SpotifyConfigError
import requests # Add this to your imports at the top

load_env_file()
app = FastAPI(title="re:collect API")
spotify = SpotifyClient()
DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "recollect.db")

# This completely unlocks CORS so your Live Server frontend can connect without being blocked
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

def init_db():
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute('''CREATE TABLE IF NOT EXISTS echos 
            (id INTEGER PRIMARY KEY AUTOINCREMENT, 
             song_name TEXT, 
             artist_name TEXT, 
             v REAL, 
             e REAL, 
             content TEXT, 
             timestamp DATETIME DEFAULT CURRENT_TIMESTAMP)''')
        conn.execute('''CREATE TABLE IF NOT EXISTS spotify_tokens
            (id INTEGER PRIMARY KEY CHECK (id = 1),
             access_token TEXT NOT NULL,
             refresh_token TEXT NOT NULL,
             expires_at REAL NOT NULL,
             scope TEXT,
             token_type TEXT)''')
        conn.execute('''CREATE TABLE IF NOT EXISTS spotify_auth_states
            (state TEXT PRIMARY KEY,
             expires_at REAL NOT NULL)''')

init_db()

async def analyze_track(track: TrackData):
    # Pass Spotify API metadata to the engine
    result = await calculate_coordinates(
        track.name, 
        track.artist, 
        track.genres,
        track.popularity,
        track.durationMs
    )
    
    if "Local LLM" in result['method']:
        try:
            with sqlite3.connect(DB_PATH) as conn:
                conn.execute(
                    "INSERT INTO echos (song_name, artist_name, v, e, content) VALUES (?, ?, ?, ?, ?)",
                    (track.name, track.artist, result['v'], result['e'], "Auto-generated journal entry placeholder")
                )
        except Exception as e:
            print(f"DB Save Error: {e}")

    return {
        "song": track.name,
        "coordinates": {"v": result['v'], "e": result['e']},
        "debug": {"method": result['method']}
    }

def raise_spotify_error(error: Exception):
    if isinstance(error, SpotifyConfigError):
        raise HTTPException(status_code=500, detail=str(error))
    if isinstance(error, SpotifyAPIError):
        raise HTTPException(status_code=error.status_code, detail=str(error))
    raise HTTPException(status_code=502, detail=f"Spotify request failed: {error}")

def save_auth_state(state: str) -> None:
    expires_at = time.time() + 600
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("DELETE FROM spotify_auth_states WHERE expires_at < ?", (time.time(),))
        conn.execute(
            "INSERT OR REPLACE INTO spotify_auth_states (state, expires_at) VALUES (?, ?)",
            (state, expires_at),
        )

def consume_auth_state(state: str) -> bool:
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute(
            "SELECT state FROM spotify_auth_states WHERE state = ? AND expires_at >= ?",
            (state, time.time()),
        )
        found = cursor.fetchone() is not None
        cursor.execute("DELETE FROM spotify_auth_states WHERE state = ?", (state,))
        return found

def save_user_tokens(
    payload: dict,
    existing_refresh_token: str | None = None,
    existing_scope: str | None = None,
) -> None:
    refresh_token = payload.get("refresh_token") or existing_refresh_token
    if not refresh_token:
        raise HTTPException(status_code=502, detail="Spotify did not return a refresh token.")

    expires_at = time.time() + int(payload.get("expires_in", 3600)) - 60
    scope = payload.get("scope") or existing_scope
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """INSERT OR REPLACE INTO spotify_tokens
               (id, access_token, refresh_token, expires_at, scope, token_type)
               VALUES (1, ?, ?, ?, ?, ?)""",
            (
                payload["access_token"],
                refresh_token,
                expires_at,
                scope,
                payload.get("token_type"),
            ),
        )

def get_user_tokens() -> sqlite3.Row | None:
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM spotify_tokens WHERE id = 1")
        return cursor.fetchone()

def has_user_tokens() -> bool:
    return get_user_tokens() is not None

def required_spotify_scopes() -> set[str]:
    return set(spotify.user_scopes.split())

def saved_spotify_scopes() -> set[str]:
    tokens = get_user_tokens()
    if not tokens or not tokens["scope"]:
        return set()
    return set(tokens["scope"].split())

def missing_spotify_scopes() -> set[str]:
    return required_spotify_scopes() - saved_spotify_scopes()

def clear_user_tokens() -> None:
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("DELETE FROM spotify_tokens")

def get_user_access_token() -> str:
    tokens = get_user_tokens()
    if not tokens:
        raise HTTPException(
            status_code=401,
            detail="Spotify user is not authorized yet. Open /spotify/connect first.",
        )
    missing_scopes = missing_spotify_scopes()
    if missing_scopes:
        raise HTTPException(
            status_code=403,
            detail="Token missing scopes. Open /spotify/reconnect."
        )

    if time.time() < tokens["expires_at"]:
        return tokens["access_token"]

    return refresh_user_access_token()

def refresh_user_access_token() -> str:
    tokens = get_user_tokens()
    if not tokens:
        raise HTTPException(status_code=401, detail="Not authorized.")
    try:
        payload = spotify.refresh_user_token(tokens["refresh_token"])
    except Exception as error:
        raise_spotify_error(error)

    save_user_tokens(
        payload,
        existing_refresh_token=tokens["refresh_token"],
        existing_scope=tokens["scope"],
    )
    refreshed = get_user_tokens()
    return refreshed["access_token"]

@app.get("/")
async def root():
    return {"name": "re:collect API"}

def create_spotify_authorization_url() -> str:
    state = secrets.token_urlsafe(24)
    save_auth_state(state)
    return spotify.get_authorize_url(state)

@app.get("/spotify/status")
async def spotify_status():
    tokens = get_user_tokens()
    has_token = tokens is not None
    missing_scopes = sorted(missing_spotify_scopes()) if has_token else []
    profile = None
    authorized = bool(spotify.is_configured and has_token and not missing_scopes)

    if authorized:
        try:
            access_token = get_user_access_token()
            profile = await asyncio.to_thread(spotify.get_current_user_profile, access_token)
        except SpotifyAPIError as error:
            if error.status_code == 401:
                clear_user_tokens()
                has_token = False
                authorized = False
            else:
                raise_spotify_error(error)
        except HTTPException as error:
            if error.status_code not in (401, 403):
                raise
            authorized = False

    return {
        "configured": spotify.is_configured,
        "hasToken": has_token,
        "authorized": authorized,
        "needsReconnect": bool(has_token and missing_scopes),
        "missingScopes": missing_scopes,
        "loginUrl": "/spotify/reconnect" if has_token and missing_scopes else "/spotify/login",
        "profile": profile,
    }

@app.get("/spotify/auth-url")
async def spotify_auth_url():
    return {"url": create_spotify_authorization_url()}

@app.get("/spotify/connect", response_class=HTMLResponse)
async def spotify_connect_page():
    return HTMLResponse(
        """
        <!doctype html>
        <html>
          <body>
            <main>
              <h1>Connect Spotify</h1>
              <a href="/spotify/login">Connect with Spotify</a>
            </main>
          </body>
        </html>
        """
    )

@app.get("/spotify/reconnect", include_in_schema=False)
async def spotify_reconnect():
    clear_user_tokens()
    return RedirectResponse("/spotify/login", status_code=303)

@app.get("/spotify/login", include_in_schema=False)
async def spotify_login():
    return RedirectResponse(create_spotify_authorization_url(), status_code=303)

@app.get("/spotify/callback")
async def spotify_callback(code: str | None = None, state: str | None = None, error: str | None = None):
    if error or not code or not state or not consume_auth_state(state):
        raise HTTPException(status_code=400, detail="Authorization failed.")
    try:
        payload = await asyncio.to_thread(spotify.exchange_code, code)
        save_user_tokens(payload)
    except Exception as auth_error:
        raise_spotify_error(auth_error)

    return HTMLResponse(
        """
        <!doctype html>
        <html>
          <head>
            <title>Spotify connected</title>
          </head>
          <body>
            <main>
              <h1>Spotify connected</h1>
              <p>You can return to re:collect.</p>
            </main>
            <script>
              if (window.opener) {
                window.opener.postMessage({ type: "recollect.spotify.connected" }, "*");
                window.close();
              }
            </script>
          </body>
        </html>
        """
    )

@app.get("/spotify/currently-playing")
async def get_currently_playing():
    access_token = get_user_access_token()
    try:
        return await asyncio.to_thread(spotify.get_currently_playing, access_token)
    except SpotifyAPIError as error:
        if error.status_code != 401:
            raise_spotify_error(error)
        refreshed_token = refresh_user_access_token()
        return await asyncio.to_thread(spotify.get_currently_playing, refreshed_token)
    
@app.post("/spotify/control/{action}")
async def control_spotify(action: str):
    access_token = get_user_access_token()
    headers = {"Authorization": f"Bearer {access_token}"}
    
    # THIS IS THE LINE I MESSED UP! Update it to this:
    base_url = "https://api.spotify.com/v1/me/player"
    
    try:
        if action == "play":
            requests.put(f"{base_url}/play", headers=headers)
        elif action == "pause":
            requests.put(f"{base_url}/pause", headers=headers)
        elif action == "next":
            requests.post(f"{base_url}/next", headers=headers)
        elif action == "previous":
            requests.post(f"{base_url}/previous", headers=headers)
            
        return {"status": "success", "action": action}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Playback control failed: {str(e)}")

@app.post("/process-currently-playing")
async def process_currently_playing():
    current = await get_currently_playing()
    track = current.get("track")
    if not track:
        raise HTTPException(status_code=404, detail="No currently playing Spotify track found.")

    analysis = await analyze_track(TrackData(**track))
    analysis["spotify"] = {
        "id": track["id"],
        "url": track["spotifyUrl"],
        "album": track["album"],
        "name": track["name"],
        "artist": track["artists"][0]["name"]
    }
    return analysis

if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
