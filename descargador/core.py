"""Local queue, recoverable history and file publication for the desktop app."""
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from urllib.parse import urlsplit, parse_qs
from descargador.sources import source_url, entry_url, download_options, ffmpeg, safe_error
from descargador.network import import_proxy
from .lists import source_key, search_query, unique_entries, MAX_ENTRIES

VERSION = '0.2.3'
FORMATS = {'MP3': '.mp3', 'WAV': '.wav', 'FLAC': '.flac', 'M4A': '.m4a'}
MAX_DURATION = 1800
# Songs of 4:00 or longer are discarded: most listeners find them too long.
MAX_SONG = 240
MAX_BYTES = 100 * 1024 * 1024


def data_directory():
    return Path(os.environ.get('BEAT_DOWNLOADER_DATA', Path(os.environ.get('LOCALAPPDATA', Path.home())) / 'Beatly'))


def node_executable():
    if getattr(sys, 'frozen', False):
        candidate = Path(sys._MEIPASS) / 'runtime' / 'node.exe'
        if candidate.is_file():
            return str(candidate)
    return shutil.which('node')


def atomic_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent, delete=False) as out:
            temporary = Path(out.name)
            json.dump(data, out, ensure_ascii=False, indent=2)
        temporary.replace(path)
    finally:
        if temporary:
            temporary.unlink(missing_ok=True)


class Library:
    def __init__(self, root):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.path = self.root / 'queue.json'
        self.lock = threading.RLock()
        self.data = {'entries': [], 'history': {}, 'preferences': {}}
        if self.path.is_file():
            try:
                self.data.update(json.loads(self.path.read_text(encoding='utf-8')))
            except (ValueError, OSError):
                backup = self.root / f'queue-unreadable-{int(time.time())}.json'
                shutil.copy2(self.path, backup)
        for entry in self.entries:
            if entry['state'] in {'downloading', 'converting', 'reviewing'}:
                entry.update(state='pending', error='Se interrumpió la tarea anterior. Puedes continuar.')

    @property
    def entries(self):
        return self.data['entries']

    def snapshot(self):
        with self.lock:
            return [dict(entry) for entry in self.entries]

    def save(self):
        with self.lock:
            atomic_json(self.path, self.data)

    def add(self, candidates):
        with self.lock:
            known = {source_key(entry['url']) for entry in self.entries}
            added = 0
            for candidate in unique_entries(candidates):
                if len(self.entries) >= MAX_ENTRIES:
                    break
                if source_key(candidate['url']) in known:
                    continue
                self.entries.append({**candidate, 'id': secrets.token_hex(8), 'selected': True,
                                     'state': 'pending', 'error': '', 'path': ''})
                known.add(source_key(candidate['url']))
                added += 1
            self.save()
            return added

    def update(self, id, **changes):
        with self.lock:
            for entry in self.entries:
                if entry['id'] == id:
                    entry.update(changes)
                    break
            self.save()

    def key(self, url, folder, format, normalize):
        target = str(Path(folder).resolve())
        if os.name == 'nt':
            target = target.casefold()
        return json.dumps([source_key(url), target, format, bool(normalize)], ensure_ascii=False)

    def existing(self, url, folder, format, normalize):
        with self.lock:
            record = self.data['history'].get(self.key(url, folder, format, normalize))
            if not record:
                return None
            path = Path(record['path'])
            if (path.is_file() and path.stat().st_size == record['size']
                    and hashlib.sha256(path.read_bytes()).hexdigest() == record['sha256']):
                return path
        return None

    def remember(self, url, folder, format, normalize, path):
        with self.lock:
            self.data['history'][self.key(url, folder, format, normalize)] = {
                'path': str(path), 'size': path.stat().st_size,
                'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}
            self.save()


class TooLong(Exception):
    """A song of MAX_SONG seconds or more; it is discarded, not downloaded."""
    def __init__(self, duration):
        self.duration = duration
        super().__init__(f'Dura {clock(duration)}; se descartó (límite: menos de {clock(MAX_SONG)}).')


def clock(seconds):
    seconds = int(seconds or 0)
    return f'{seconds // 60}:{seconds % 60:02}'


class Stopped(Exception):
    pass


class SilentLogger:
    def debug(self, *args): pass
    def warning(self, *args): pass
    def error(self, *args): pass


def filename(title, url, extension):
    title = re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_', title).strip(' .')[:120] or 'Audio'
    if title.split('.')[0].upper() in {'CON', 'PRN', 'AUX', 'NUL', *[f'COM{i}' for i in range(1, 10)], *[f'LPT{i}' for i in range(1, 10)]}:
        title = '_' + title
    key = hashlib.sha256(source_key(url).encode()).hexdigest()[:10]
    return f'{title} [{key}]{extension}'


def folder_name(name):
    """A single safe folder name (no separators, reserved names or trailing dots); '' if nothing is left."""
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_', str(name or '')).strip(' .')[:80].strip(' .')
    if name.split('.')[0].upper() in {'CON', 'PRN', 'AUX', 'NUL', *[f'COM{i}' for i in range(1, 10)], *[f'LPT{i}' for i in range(1, 10)]}:
        name = '_' + name
    return '' if set(name) <= {'_'} else name


def destination(base, name):
    """Base folder plus the optional sub-folder chosen by the user."""
    base = Path(base).expanduser()
    name = folder_name(name)
    return base / name if name else base


class Downloader:
    def __init__(self, library, notify=lambda *args: None):
        self.library = library
        self.notify = notify
        self.stop = threading.Event()
        self.total = 0
        self.done = 0
        self.discarded = []

    def overall(self, fraction=0.0):
        """Report progress of the whole task (all selected tracks), 0-100."""
        if self.total:
            share = min(1.0, max(0.0, fraction))
            self.notify('progress', min(100.0, (self.done + share) * 100 / self.total), self.done, self.total)

    def checkpoint(self):
        if self.stop.is_set():
            raise Stopped()

    def options(self, proxy, folder=None):
        from descargador.source_auth import copy_session
        cookiefile = copy_session(self.library.root, folder) if folder else None
        return {**download_options(proxy, cookiefile, node_executable()), 'logger': SilentLogger(),
                'socket_timeout': 10, 'retries': 1, 'fragment_retries': 1,
                'playlistend': min(MAX_ENTRIES, 500)}

    def discover(self, source):
        from yt_dlp import YoutubeDL
        self.checkpoint()
        with tempfile.TemporaryDirectory(dir=self.library.root) as auth, import_proxy() as proxy:
            options = {**self.options(proxy, auth), 'extract_flat': 'in_playlist', 'noplaylist': False}
            with YoutubeDL(options) as downloader:
                info = downloader.extract_info(source, download=False)
        self.checkpoint()
        if not info:
            raise ValueError('La fuente no devolvió resultados.')
        entries = info.get('entries') if info.get('_type') in {'playlist', 'multi_video'} else [info]
        candidates = []
        for item in entries:
            if not item:
                continue
            try:
                url = entry_url(item)
            except ValueError:
                continue
            candidates.append({'url': url, 'title': str(item.get('title') or 'Enlace por revisar')[:300],
                               'duration': item.get('duration'), 'artist': str(item.get('artist') or item.get('uploader') or '')[:200]})
            if len(candidates) >= 500:
                break
        if not candidates:
            raise ValueError('No se encontraron pistas compatibles.')
        return candidates

    def run(self, folder, format, normalize):
        if format not in FORMATS:
            raise ValueError('Selecciona un formato válido.')
        folder = Path(folder).expanduser().resolve()
        folder.mkdir(parents=True, exist_ok=True)
        waiting = {'pending', 'failed', 'stopped'}
        self.total = sum(entry['selected'] and entry['state'] in waiting for entry in self.library.snapshot())
        self.done = 0
        self.discarded = []
        self.overall()
        with import_proxy() as proxy:
            while not self.stop.is_set():
                pending = next((entry for entry in self.library.snapshot()
                                if entry['selected'] and entry['state'] in waiting), None)
                if pending is None:
                    break
                self.notify('track', pending['id'], self.done + 1, self.total)
                try:
                    if is_playlist(pending['url']):
                        self.library.update(pending['id'], state='reviewing')
                        candidates = self.discover(pending['url'])
                        with self.library.lock:
                            self.library.data['entries'] = [entry for entry in self.library.entries if entry['id'] != pending['id']]
                            added = self.library.add(candidates)
                        # The playlist itself is replaced by its tracks in the overall count.
                        self.total = max(self.done + 1, self.total - 1 + added)
                        self.overall()
                        self.notify('changed')
                        continue
                    self.download(pending, folder, format, normalize, proxy)
                except Stopped:
                    self.library.update(pending['id'], state='stopped', error='Detenido por el usuario.')
                    break
                except TooLong as exc:
                    self.library.update(pending['id'], state='discarded', selected=False,
                                        duration=exc.duration, error=str(exc))
                    self.discarded.append({**pending, 'duration': exc.duration})
                except Exception as exc:
                    # Failed tracks stay selectable for a later explicit retry.
                    self.library.update(pending['id'], state='failed', selected=False, error=safe_error(exc))
                self.done += 1
                self.overall()
                self.notify('changed')

    def download(self, entry, folder, format, normalize, proxy):
        from yt_dlp import YoutubeDL
        from mutagen import File as AudioFile
        from mutagen.wave import WAVE
        self.checkpoint()
        existing = self.library.existing(entry['url'], folder, format, normalize)
        if existing:
            self.library.update(entry['id'], state='exists', path=str(existing), error='')
            return
        if shutil.disk_usage(folder).free < 512 * 1024 * 1024:
            raise ValueError('Quedan menos de 512 MB libres en la carpeta de destino.')
        self.library.update(entry['id'], state='downloading', error='')
        self.notify('changed')
        with tempfile.TemporaryDirectory(prefix='.beatstudio-', dir=folder) as temporary:
            temporary = Path(temporary)
            last_progress = 0

            def progress(status):
                nonlocal last_progress
                self.checkpoint()
                received = status.get('downloaded_bytes', 0)
                if received > MAX_BYTES:
                    raise ValueError('La pista supera los 100 MB.')
                now = time.monotonic()
                if now - last_progress > .2:
                    total = status.get('total_bytes') or status.get('total_bytes_estimate')
                    # Downloading is ~85% of a track's work; conversion is the rest.
                    self.overall(.85 * received / total if total else 0)
                    last_progress = now

            too_long = None

            def match(info, *, incomplete=False):
                nonlocal too_long
                if info.get('is_live') or info.get('live_status') == 'is_upcoming':
                    return 'No se descargan emisiones en vivo.'
                if (info.get('duration') or 0) >= MAX_SONG:
                    too_long = info['duration']
                    return 'Dura 4 minutos o más.'
                return None

            url = source_url(entry['url'])
            search = search_query(url)
            if search:
                # A YouTube search link downloads its first result.
                found = self.discover('ytsearch1:' + search)[0]
                if (found.get('duration') or 0) >= MAX_SONG:
                    raise TooLong(found['duration'])
                url = found['url']
                self.library.update(entry['id'], source=url)
            options = {**self.options(proxy, temporary), 'outtmpl': str(temporary / 'source.%(ext)s'),
                       'format': 'bestaudio/best', 'max_filesize': MAX_BYTES,
                       'progress_hooks': [progress], 'match_filter': match}
            with YoutubeDL(options) as downloader:
                info = downloader.extract_info(url, download=True)
                if too_long:
                    raise TooLong(too_long)
                if not info:
                    raise ValueError('La fuente no permitió descargar esta pista.')
                source = Path(downloader.prepare_filename(info))
            self.checkpoint()
            if not source.is_file() or source.stat().st_size > MAX_BYTES:
                raise ValueError('La descarga está incompleta o supera el límite.')
            title = str(info.get('track') or info.get('title') or entry['title'])[:300]
            artist = str(info.get('artist') or info.get('uploader') or '')[:200]
            self.library.update(entry['id'], state='converting', title=title, artist=artist)
            self.overall(.9)
            self.notify('changed')
            extension = FORMATS[format]
            output = temporary / ('audio' + extension)
            command = [ffmpeg(), '-nostdin', '-hide_banner', '-loglevel', 'error',
                       '-protocol_whitelist', 'file,pipe', '-i', str(source), '-t', str(MAX_DURATION + 1),
                       '-vn', '-threads', '1']
            if normalize:
                # loudnorm works at 192 kHz internally; bring it back to 48 kHz (FLAC rejects the default).
                command += ['-af', 'loudnorm=I=-16:TP=-1.5:LRA=11,aresample=48000']
            command += ['-metadata', 'title=' + title, '-metadata', 'artist=' + artist]
            codecs = {'MP3': ['-c:a', 'libmp3lame', '-b:a', '192k'],
                      'WAV': ['-c:a', 'pcm_s16le', '-ar', '44100', '-ac', '2'],
                      'FLAC': ['-c:a', 'flac'], 'M4A': ['-c:a', 'aac', '-b:a', '192k']}
            command += codecs[format] + [str(output)]
            with (temporary / 'conversion.log').open('wb') as log:
                process = subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=log,
                                           creationflags=0x08000000 if os.name == 'nt' else 0)
                try:
                    while process.poll() is None:
                        self.checkpoint()
                        time.sleep(.15)
                    if process.returncode:
                        raise ValueError('No se pudo convertir el audio al formato elegido.')
                finally:
                    if process.poll() is None:
                        process.kill()
                    process.wait()
            audio = WAVE(output) if format == 'WAV' else AudioFile(output)
            duration = audio.info.length
            if not 0 < duration <= MAX_DURATION:
                raise ValueError('La duración del audio procesado no es válida.')
            if duration >= MAX_SONG:
                # The source gave no duration up front; the audio itself decides.
                raise TooLong(duration)
            self.checkpoint()
            target = folder / filename(title, entry['url'], extension)
            # A different volume profile or a user-created file must not be overwritten.
            if target.exists():
                target = folder / (target.stem + '-' + secrets.token_hex(3) + extension)
            if os.name == 'nt':
                os.rename(output, target)
            else:
                os.link(output, target)
            self.library.remember(entry['url'], folder, format, normalize, target)
            self.library.update(entry['id'], state='downloaded', path=str(target), duration=duration, error='')


def is_playlist(url):
    parsed = urlsplit(url)
    query = parse_qs(parsed.query)
    return ('list' in query and 'v' not in query) or (parsed.hostname and 'soundcloud.com' in parsed.hostname and '/sets/' in parsed.path)
