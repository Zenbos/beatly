import json
import shutil
from pathlib import Path
import pytest
from descargador.lists import read_list, text_entries, unique_entries
from descargador.core import Library, Downloader, filename


def test_numbered_txt_links_and_duplicate_views(tmp_path):
    text = ('Lista de prueba\n'
            '1. Artista - Canción: https://www.youtube.com/watch?v=example (3.8B)\n'
            '2. Otra: https://youtu.be/other (10M)\n'
            '3. Repetida: https://youtu.be/example\n'
            '4. Ignorada: https://example.com/file\n')
    path = tmp_path / 'lista.txt'
    path.write_text(text, encoding='utf-16')
    entries = read_list(path)
    assert len(entries) == 2
    assert entries[0]['title'] == 'Artista - Canción'
    assert entries[0]['url'] == 'https://www.youtube.com/watch?v=example'
    assert all('3.8B' not in entry['url'] for entry in entries)


def test_json_csv_xlsx_m3u_and_distinct_playlists(tmp_path):
    from openpyxl import Workbook
    url = 'https://www.youtube.com/watch?v=example'
    path = tmp_path / 'lista.json'
    path.write_text(json.dumps({'tracks': [{'title': 'Canción JSON', 'url': url}]}))
    assert read_list(path)[0]['title'] == 'Canción JSON'
    path = tmp_path / 'lista.csv'
    path.write_text('titulo;url\nCanción CSV;' + url, encoding='utf-8-sig')
    assert read_list(path)[0]['title'] == 'Canción CSV'
    path = tmp_path / 'lista.m3u'
    path.write_text('#EXTM3U\n#EXTINF:123,Canción M3U\n' + url)
    assert read_list(path)[0]['title'] == 'Canción M3U'
    book = Workbook()
    book.active.append(['Título', 'URL'])
    book.active.append(['Canción Excel', url])
    path = tmp_path / 'lista.xlsx'
    book.save(path)
    assert read_list(path)[0]['title'] == 'Canción Excel'
    playlists = text_entries('https://www.youtube.com/playlist?list=one\nhttps://www.youtube.com/playlist?list=two')
    assert len(unique_entries(playlists)) == 2


@pytest.mark.parametrize('format', ['MP3', 'WAV', 'FLAC', 'M4A'])
def test_formats_history_and_no_second_download(tmp_path, monkeypatch, hacer_audio, format):
    import yt_dlp
    raw = hacer_audio(tmp_path / 'source.mp3', .35)
    calls = []
    class Source:
        def __init__(self, options):
            self.options = options
        def __enter__(self):
            return self
        def __exit__(self, *args):
            pass
        def extract_info(self, url, download=False):
            calls.append(url)
            self.output = Path(self.options['outtmpl'].replace('%(ext)s', 'mp3'))
            shutil.copyfile(raw, self.output)
            self.options['progress_hooks'][0]({'downloaded_bytes': 100, 'total_bytes': 100})
            return {'title': 'Canción de prueba', 'artist': 'Artista', 'duration': .35}
        def prepare_filename(self, info):
            return str(self.output)
    monkeypatch.setattr(yt_dlp, 'YoutubeDL', Source)
    library = Library(tmp_path / 'app-data')
    library.add([{'url': 'https://youtu.be/example', 'title': 'Prueba'}])
    worker = Downloader(library)
    output = tmp_path / 'music'
    worker.run(output, format, True)
    entry = library.snapshot()[0]
    assert entry['state'] == 'downloaded', entry.get('error')
    assert Path(entry['path']).suffix == '.' + format.lower()
    assert Path(entry['path']).stat().st_size > 0
    library.update(entry['id'], state='pending')
    worker.run(output, format, True)
    assert library.snapshot()[0]['state'] == 'exists'
    assert len(calls) == 1
    reloaded = Library(tmp_path / 'app-data')
    assert reloaded.existing(entry['url'], output, format, True) == Path(entry['path'])
    Path(entry['path']).write_bytes(b'changed by user')
    assert reloaded.existing(entry['url'], output, format, True) is None


def test_windows_names_and_queue_recovery(tmp_path):
    assert filename('CON', 'https://youtu.be/id', '.mp3').startswith('_CON')
    assert ':' not in filename('artista: canción / ? *', 'https://youtu.be/id', '.mp3')
    library = Library(tmp_path / 'data')
    library.add([{'url': 'https://youtu.be/example', 'title': 'Prueba'}])
    entry = library.snapshot()[0]
    library.update(entry['id'], state='downloading')
    assert Library(library.root).snapshot()[0]['state'] == 'pending'
