from pydantic import BaseModel
from pydantic import Field
from typing import List, Optional

class TrackData(BaseModel):
    name: str
    artist: str
    genres: List[str] = Field(default_factory=list)
    popularity: int = 0
    durationMs: int = 0


class SpotifyArtist(BaseModel):
    id: Optional[str] = None
    name: Optional[str] = None
    spotifyUrl: Optional[str] = None


class SpotifyAlbum(BaseModel):
    id: Optional[str] = None
    name: Optional[str] = None
    releaseDate: Optional[str] = None
    imageUrl: Optional[str] = None


class SpotifyTrack(TrackData):
    id: Optional[str] = None
    artists: List[SpotifyArtist] = Field(default_factory=list)
    spotifyUrl: Optional[str] = None
    previewUrl: Optional[str] = None
    uri: Optional[str] = None
    album: SpotifyAlbum = Field(default_factory=SpotifyAlbum)


class SpotifySearchResponse(BaseModel):
    tracks: List[SpotifyTrack]
