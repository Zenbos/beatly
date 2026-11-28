"""Source validation and downloader settings shared by server and desktop."""
from pathlib import Path
import shutil
from urllib.parse import urlsplit, parse_qs

HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com",
         "youtu.be", "www.soundcloud.com", "soundcloud.com", "vimeo.com", "www.vimeo.com"}

def source_url(value):
    if not isinstance(value, str) or len(value) > 2048:
        raise ValueError("Indica una URL válida.")
    value = value.strip()
    parsed = urlsplit(value)
    if (parsed.scheme != "https" or parsed.hostname not in HOSTS or parsed.username
            or parsed.password or parsed.port not in {None, 443} or parsed.fragment):
        raise ValueError("Usa una URL HTTPS de YouTube, SoundCloud o Vimeo.")
    return value

def entry_url(info):
    extractor = str(info.get("ie_key") or info.get("extractor_key") or "").lower()
    if extractor == "youtube" and info.get("id"):
        return source_url("https://www.youtube.com/watch?v=" + str(info["id"]))
    return source_url(info.get("webpage_url") or info.get("url") or "")

def identity(url):
    parsed = urlsplit(url)
    if parsed.hostname == "youtu.be":
        return "youtube:" + parsed.path.strip("/")
    if parsed.hostname and parsed.hostname.endswith("youtube.com"):
        video = parse_qs(parsed.query).get("v", [])
        if video:
            return "youtube:" + video[0]
        if parsed.path.startswith(("/shorts/", "/live/")):
            return "youtube:" + parsed.path.split("/")[2]
    return parsed.hostname + parsed.path.rstrip("/")

def safe_error(exc):
    text = str(exc).replace("\n", " ")
    # Avoid signed CDN URLs or filesystem paths in user-facing diagnostics.
    if "Sign in" in text or "bot" in text.lower():
        return "La fuente exige iniciar sesión o bloquea descargas desde esta conexión."
    if "yt_dlp" in text and isinstance(exc, ImportError):
        return "Falta instalar yt-dlp en la app."
    import re
    text = re.sub(r"https?://\S+", "[fuente]", text)
    return text[:350] or "No se pudo completar la importación."

def ffmpeg():
    executable = shutil.which("ffmpeg")
    if executable:
        return executable
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()

def download_options(proxy, cookiefile=None, node_path=None):
    return {"quiet": True, "no_warnings": True, "proxy": proxy,
                "cookiefile": cookiefile,
                "js_runtimes": {"node": {"path": node_path} if node_path else {}},
                "socket_timeout": 15, "retries": 2, "fragment_retries": 2,
                "cachedir": False, "usenetrc": False, "noplaylist": True,
                "enable_file_urls": False, "skip_unavailable_fragments": False,
                "allowed_extractors": ["youtube", "youtube:tab", "youtube:search", "soundcloud", "soundcloud:set", "vimeo"],
                "playlistend": 50, "ignoreerrors": False}
