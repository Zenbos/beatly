"""Owner-managed YouTube session. Cookie values never leave the source vault."""
import http.cookiejar
import os
from pathlib import Path
import tempfile

MAX_COOKIE_BYTES = 128 * 1024


def cookie_path(root):
    return Path(root) / "source-sessions" / "youtube.txt"


def save_cookies(root, content):
    if not content or len(content) > MAX_COOKIE_BYTES:
        raise ValueError("El archivo de sesión está vacío o supera los 128 KB.")
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ValueError("Exporta las cookies como archivo de texto Netscape.")
    if not text.startswith(("# Netscape HTTP Cookie File", "# HTTP Cookie File")):
        raise ValueError("Se necesita un archivo de cookies en formato Netscape.")
    destination = cookie_path(root)
    destination.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=destination.parent, delete=False) as out:
            temporary = Path(out.name)
            out.write(text)
        jar = http.cookiejar.MozillaCookieJar(str(temporary))
        try:
            jar.load(ignore_discard=True, ignore_expires=False)
        except (http.cookiejar.LoadError, ValueError, OSError):
            raise ValueError("No se pudo leer la sesión. Reexporta el archivo de cookies.")
        accepted = []
        for cookie in jar:
            domain = cookie.domain.lstrip(".").lower()
            if domain == "youtube.com" or domain.endswith(".youtube.com"):
                accepted.append(cookie)
        if not any(cookie.name in {"SAPISID", "__Secure-1PAPISID", "__Secure-3PAPISID"} for cookie in accepted):
            raise ValueError("No se encontró una sesión de YouTube válida. Exporta solo las cookies de youtube.com después de iniciar sesión.")
        jar.clear()
        for cookie in accepted:
            jar.set_cookie(cookie)
        jar.save(ignore_discard=True, ignore_expires=False)
        os.chmod(temporary, 0o600)
        temporary.replace(destination)
    finally:
        if temporary:
            temporary.unlink(missing_ok=True)


def session_status(root):
    path = cookie_path(root)
    try:
        return {"configured": True, "updated": path.stat().st_mtime}
    except FileNotFoundError:
        return {"configured": False, "updated": None}


def copy_session(root, folder):
    source = cookie_path(root)
    try:
        content = source.read_bytes()
    except FileNotFoundError:
        return None
    destination = Path(folder) / "youtube.txt"
    # Each extraction can update its cookie jar, without changing the saved session.
    with destination.open("xb") as output:
        os.chmod(destination, 0o600)
        output.write(content)
    return str(destination)
