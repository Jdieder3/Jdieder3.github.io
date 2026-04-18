from .reddit import fetch as fetch_reddit
from .bandcamp import fetch as fetch_bandcamp
from .hypemachine import fetch as fetch_hypemachine
from .soundcloud import fetch as fetch_soundcloud

__all__ = ["fetch_reddit", "fetch_bandcamp", "fetch_hypemachine", "fetch_soundcloud"]
