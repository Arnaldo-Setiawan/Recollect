import os
import time
from typing import Any
from urllib.parse import urlencode

import requests

from settings import load_env_file


load_env_file()

ACCOUNTS_URL = "https://accounts.spotify.com/api/token"
AUTHORIZE_URL = "https://accounts.spotify.com/authorize"
API_BASE_URL = "https://api.spotify.com/v1"
DEFAULT_REDIRECT_URI = "http://127.0.0.1:8000/spotify/callback"
DEFAULT_USER_SCOPES = (
    "user-read-currently-playing "
    "user-read-playback-state "
    "user-modify-playback-state "
    "user-read-private"
)


class SpotifyConfigError(Exception):
    pass


class SpotifyAPIError(Exception):
    def __init__(self, message: str, status_code: int = 502):
        super().__init__(message)
        self.status_code = status_code


class SpotifyClient:
    def __init__(
        self,
        client_id: str | None = None,
        client_secret: str | None = None,
        market: str | None = None,
    ):
        self.client_id = client_id or os.getenv("SPOTIFY_CLIENT_ID")
        self.client_secret = client_secret or os.getenv("SPOTIFY_CLIENT_SECRET")
        self.market = market if market is not None else os.getenv("SPOTIFY_MARKET")
        self.redirect_uri = os.getenv("SPOTIFY_REDIRECT_URI", DEFAULT_REDIRECT_URI)
        self.user_scopes = os.getenv("SPOTIFY_USER_SCOPES", DEFAULT_USER_SCOPES)
        self._access_token: str | None = None
        self._expires_at = 0.0

    @property
    def is_configured(self) -> bool:
        return bool(self.client_id and self.client_secret)

    def get_authorize_url(self, state: str) -> str:
        self._ensure_configured()
        params = {
            "response_type": "code",
            "client_id": self.client_id,
            "scope": self.user_scopes,
            "redirect_uri": self.redirect_uri,
            "state": state,
        }
        return f"{AUTHORIZE_URL}?{urlencode(params)}"

    def exchange_code(self, code: str) -> dict[str, Any]:
        return self._token_request(
            {
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": self.redirect_uri,
            }
        )

    def refresh_user_token(self, refresh_token: str) -> dict[str, Any]:
        return self._token_request(
            {
                "grant_type": "refresh_token",
                "refresh_token": refresh_token,
            }
        )

    def get_currently_playing(self, access_token: str) -> dict[str, Any]:
        params: dict[str, Any] = {"additional_types": "track"}
        if self.market:
            params["market"] = self.market

        response = self._user_request(
            "GET",
            "/me/player/currently-playing",
            access_token,
            params=params,
            allow_empty=True,
        )
        if response is None:
            return {
                "isPlaying": False,
                "currentlyPlayingType": None,
                "track": None,
                "message": "No active Spotify playback found.",
            }

        item = response.get("item")
        track = None
        if item and response.get("currently_playing_type") == "track":
            tracks = self._tracks_with_genres([item], access_token)
            track = tracks[0] if tracks else None

        context = response.get("context") or {}
        return {
            "isPlaying": response.get("is_playing", False),
            "currentlyPlayingType": response.get("currently_playing_type"),
            "progressMs": response.get("progress_ms"),
            "timestamp": response.get("timestamp"),
            "track": track,
            "context": {
                "type": context.get("type"),
                "uri": context.get("uri"),
                "spotifyUrl": context.get("external_urls", {}).get("spotify"),
            }
            if context
            else None,
        }

    def get_current_user_profile(self, access_token: str) -> dict[str, Any]:
        data = self._user_request("GET", "/me", access_token) or {}
        images = data.get("images") or []
        image = images[0]["url"] if images else None

        return {
            "id": data.get("id"),
            "displayName": data.get("display_name") or data.get("id") or "Spotify user",
            "product": data.get("product"),
            "imageUrl": image,
            "spotifyUrl": data.get("external_urls", {}).get("spotify"),
        }

    def search_tracks(self, query: str, limit: int = 10) -> list[dict[str, Any]]:
        params: dict[str, Any] = {
            "q": query,
            "type": "track",
            "limit": max(1, min(limit, 20)),
        }
        if self.market:
            params["market"] = self.market

        data = self._request("GET", "/search", params=params)
        tracks = data.get("tracks", {}).get("items", [])
        return self._tracks_with_genres(tracks)

    def get_track(self, track_id: str) -> dict[str, Any]:
        params = {"market": self.market} if self.market else None
        track = self._request("GET", f"/tracks/{track_id}", params=params)
        tracks = self._tracks_with_genres([track])
        if not tracks:
            raise SpotifyAPIError("Spotify track was not found.", status_code=404)
        return tracks[0]

    def _tracks_with_genres(self, tracks: list[dict[str, Any]], access_token: str | None = None) -> list[dict[str, Any]]:
        artist_ids = sorted(
            {
                artist["id"]
                for track in tracks
                for artist in track.get("artists", [])
                if artist.get("id")
            }
        )
        genres_by_artist = self._get_artist_genres(artist_ids, access_token)
        return [self._format_track(track, genres_by_artist) for track in tracks]

    def _get_artist_genres(self, artist_ids: list[str], access_token: str | None = None) -> dict[str, list[str]]:
        """
        genres_by_artist: dict[str, list[str]] = {}
        for start in range(0, len(artist_ids), 50):
            chunk = artist_ids[start : start + 50]
            params = {"ids": ",".join(chunk)}
            if access_token:
                data = self._user_request("GET", "/artists", access_token, params=params)
            else:
                data = self._request("GET", "/artists", params=params)
            for artist in (data or {}).get("artists", []):
                if artist and artist.get("id"):
                    genres_by_artist[artist["id"]] = artist.get("genres", [])
        return genres_by_artist
        """
        return {}

    def _format_track(
        self,
        track: dict[str, Any],
        genres_by_artist: dict[str, list[str]],
    ) -> dict[str, Any]:
        artists = [
            {
                "id": artist.get("id"),
                "name": artist.get("name"),
                "spotifyUrl": artist.get("external_urls", {}).get("spotify"),
            }
            for artist in track.get("artists", [])
        ]
        genres = sorted(
            {
                genre
                for artist in track.get("artists", [])
                for genre in genres_by_artist.get(artist.get("id"), [])
            }
        )
        album = track.get("album") or {}
        images = album.get("images") or []

        return {
            "id": track.get("id"),
            "name": track.get("name"),
            "artist": ", ".join(artist["name"] for artist in artists if artist.get("name")),
            "artists": artists,
            "genres": genres,
            "popularity": track.get("popularity", 0),
            "durationMs": track.get("duration_ms", 0),
            "spotifyUrl": track.get("external_urls", {}).get("spotify"),
            "previewUrl": track.get("preview_url"),
            "uri": track.get("uri"),
            "album": {
                "id": album.get("id"),
                "name": album.get("name"),
                "releaseDate": album.get("release_date"),
                "imageUrl": images[0]["url"] if images else None,
            },
        }

    def _ensure_configured(self) -> None:
        if not self.is_configured:
            raise SpotifyConfigError(
                "Missing SPOTIFY_CLIENT_ID or SPOTIFY_CLIENT_SECRET in environment."
            )

    def _token_request(self, data: dict[str, str]) -> dict[str, Any]:
        self._ensure_configured()

        try:
            response = requests.post(
                ACCOUNTS_URL,
                data=data,
                auth=(self.client_id, self.client_secret),
                timeout=15,
            )
        except requests.Timeout as err:
            raise SpotifyAPIError("Spotify token request timed out.", status_code=504) from err
        except requests.RequestException as err:
            raise SpotifyAPIError(f"Spotify token request failed: {err}") from err

        if response.status_code >= 400:
            raise SpotifyAPIError(
                f"Spotify credentials or authorization were rejected: {self._response_error(response)}",
                status_code=502,
            )

        return response.json()

    def _get_access_token(self) -> str:
        if self._access_token and time.time() < self._expires_at:
            return self._access_token

        payload = self._token_request({"grant_type": "client_credentials"})
        self._access_token = payload["access_token"]
        self._expires_at = time.time() + int(payload.get("expires_in", 3600)) - 60
        return self._access_token

    def _request(
        self,
        method: str,
        path: str,
        # access_token: str | None = None,
        params: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        print(f"DEBUG _request: {method} {path}")
        
        token = self._get_access_token()
        headers = {"Authorization": f"Bearer {token}"}

        try:
            response = requests.request(
                method,
                f"{API_BASE_URL}{path}",
                headers=headers,
                params=params,
                timeout=15,
            )
        except requests.Timeout as err:
            raise SpotifyAPIError("Spotify API request timed out.", status_code=504) from err
        except requests.RequestException as err:
            raise SpotifyAPIError(f"Spotify API request failed: {err}") from err

        if response.status_code == 401:
            self._access_token = None

        if response.status_code >= 400:
            raise SpotifyAPIError(
                f"Spotify API error: {self._response_error(response)}",
                status_code=response.status_code,
            )

        return response.json()

    def _user_request(
        self,
        method: str,
        path: str,
        access_token: str,
        params: dict[str, Any] | None = None,
        allow_empty: bool = False,
    ) -> dict[str, Any] | None:
        headers = {"Authorization": f"Bearer {access_token}"}

        try:
            print(f"DEBUG: calling Spotify {method} {path} with token {access_token[:20]}...")
            response = requests.request(
                method,
                f"{API_BASE_URL}{path}",
                headers=headers,
                params=params,
                timeout=15,
            )
        except requests.Timeout as err:
            raise SpotifyAPIError("Spotify API request timed out.", status_code=504) from err
        except requests.RequestException as err:
            raise SpotifyAPIError(f"Spotify API request failed: {err}") from err

        if allow_empty and response.status_code == 204:
            return None

        if response.status_code >= 400:
            print(f"DEBUG Spotify raw: {response.status_code} {response.text}")
            raise SpotifyAPIError(
                f"Spotify API error: {self._response_error(response)}",
                status_code=response.status_code,
            )

        if not response.content:
            return None

        return response.json()

    @staticmethod
    def _response_error(response: requests.Response) -> str:
        try:
            payload = response.json()
        except ValueError:
            auth_header = response.headers.get("WWW-Authenticate")
            if auth_header:
                return auth_header
            return response.text or response.reason

        error = payload.get("error")
        if isinstance(error, dict):
            return error.get("message") or str(error)
        return payload.get("error_description") or str(error or payload)
