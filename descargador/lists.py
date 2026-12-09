"""Read user lists as data. Never execute expressions, macros or commands."""
import csv
import io
import json
from pathlib import Path
import re
import zipfile
from urllib.parse import urlsplit, parse_qs
from descargador.sources import source_url, identity

MAX_ENTRIES = 1000
MAX_FILE_BYTES = 10 * 1024 * 1024
URL = re.compile(r'https?://[^\s<>"\x00-\x1f]+', re.IGNORECASE)


def search_query(url):
    """Text of a YouTube results link (youtube.com/results?search_query=...), or None."""
    parsed = urlsplit(url)
    if parsed.hostname and parsed.hostname.endswith('youtube.com') and parsed.path.rstrip('/') == '/results':
        query = ' '.join(parse_qs(parsed.query).get('search_query', [''])[0].split())
        return query[:200] or None
    return None


def source_key(url):
    parsed = urlsplit(url)
    query = parse_qs(parsed.query)
    if 'list' in query and 'v' not in query:
        return 'playlist:' + query['list'][0]
    search = search_query(url)
    if search:
        return 'search:' + search.lower()
    return identity(url)


WORD = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
RELATIONSHIP = '{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id'


def docx_entries(path):
    """Songs from a Word document: table rows and paragraphs, with their hyperlinks."""
    from xml.etree import ElementTree
    with zipfile.ZipFile(path) as archive:
        sizes = {item.filename: item.file_size for item in archive.infolist()}
        if sizes.get('word/document.xml', 0) > 20 * 1024 * 1024:
            raise ValueError('El documento de Word es demasiado grande.')
        if 'word/document.xml' not in sizes:
            raise ValueError('El archivo no es un documento de Word válido.')
        document = archive.read('word/document.xml')
        relations = archive.read('word/_rels/document.xml.rels') if 'word/_rels/document.xml.rels' in sizes else b''
    if b'<!DOCTYPE' in document or b'<!ENTITY' in document:
        raise ValueError('El documento de Word no es válido.')
    links = {}
    if relations:
        for item in ElementTree.fromstring(relations):
            if item.get('TargetMode') == 'External' and item.get('Id'):
                links[item.get('Id')] = item.get('Target', '')

    def text(node):
        return ''.join(item.text or '' for item in node.iter(WORD + 't'))

    def line(node):
        # Plain text stays; each hyperlink becomes its address so the URL reader finds it.
        parts, label = [], ''
        linked = {id(item) for link in node.iter(WORD + 'hyperlink') for item in link.iter(WORD + 't')}
        for item in node.iter():
            if item.tag == WORD + 'hyperlink':
                target = links.get(item.get(RELATIONSHIP), '')
                if target:
                    label = label or text(item)
                    parts.append(' ' + target + ' ')
            elif item.tag == WORD + 't' and id(item) not in linked:
                parts.append(item.text or '')
            elif item.tag in {WORD + 'tab', WORD + 'tc'}:
                parts.append(' ')
        found = text_entries(''.join(parts))
        for entry in found:
            if entry['title'] == 'Enlace por revisar' and label.strip():
                entry['title'] = label.strip()[:300]
        return found

    body = ElementTree.fromstring(document).find(WORD + 'body')
    entries = []
    if body is None:
        return entries
    def walk(node):
        for child in node:
            if child.tag == WORD + 'tbl':
                for row in child.iter(WORD + 'tr'):
                    entries.extend(line(row))
            elif child.tag == WORD + 'p':
                entries.extend(line(child))
            elif child.tag == WORD + 'sdt':
                walk(child.find(WORD + 'sdtContent') if child.find(WORD + 'sdtContent') is not None else [])
            if len(entries) >= MAX_ENTRIES:
                return
    walk(body)
    return entries[:MAX_ENTRIES]


def text_entries(text):
    result = []
    pending_title = ''
    for line in text.splitlines():
        if line.startswith('#EXTINF:'):
            pending_title = line.split(',', 1)[-1].strip()
            continue
        if line.lstrip().startswith('#'):
            continue
        for match in URL.finditer(line):
            candidate = match.group().rstrip('.,;)]}')
            try:
                url = source_url(candidate)
            except ValueError:
                continue
            title = pending_title or line[:match.start()].strip()
            title = re.sub(r'^\d+[.)]\s*', '', title).strip(' \t:-,;"')
            result.append({'url': url, 'title': title or 'Enlace por revisar'})
            pending_title = ''
            if len(result) >= MAX_ENTRIES:
                return result
    return result


def unique_entries(entries):
    result, seen = [], set()
    for entry in entries:
        key = source_key(entry['url'])
        if key not in seen:
            result.append(entry)
            seen.add(key)
        if len(result) >= MAX_ENTRIES:
            break
    return result


def decode(raw):
    if raw.startswith((b'\xff\xfe', b'\xfe\xff')):
        return raw.decode('utf-16')
    try:
        return raw.decode('utf-8-sig')
    except UnicodeDecodeError:
        return raw.decode('cp1252')


def json_entries(value, depth=0):
    if depth > 10:
        return []
    if isinstance(value, str):
        return text_entries(value)
    if isinstance(value, dict):
        url = next((value[key] for key in ('url', 'enlace', 'link', 'webpage_url') if isinstance(value.get(key), str)), None)
        if url:
            entries = text_entries(url)
            title = value.get('title') or value.get('titulo') or value.get('nombre')
            if isinstance(title, str):
                for entry in entries:
                    entry['title'] = title[:300]
            return entries
        value = list(value.values())
    result = []
    if isinstance(value, list):
        for item in value:
            result.extend(json_entries(item, depth + 1))
            if len(result) >= MAX_ENTRIES:
                break
    return result[:MAX_ENTRIES]


def read_list(path):
    path = Path(path)
    if path.stat().st_size > MAX_FILE_BYTES:
        raise ValueError('La lista supera los 10 MB.')
    suffix = path.suffix.lower()
    if suffix == '.docx':
        entries = docx_entries(path)
    elif suffix == '.xlsx':
        from openpyxl import load_workbook
        with zipfile.ZipFile(path) as archive:
            if sum(item.file_size for item in archive.infolist()) > 50 * 1024 * 1024:
                raise ValueError('El Excel descomprimido supera los 50 MB.')
        book = load_workbook(path, read_only=True, data_only=True, keep_links=False)
        entries = []
        try:
            for sheet in book:
                for row in sheet.iter_rows(values_only=True):
                    cells = [str(value) for value in row if value is not None]
                    entries.extend(text_entries(' : '.join(cells)))
                    if len(entries) >= MAX_ENTRIES:
                        break
                if len(entries) >= MAX_ENTRIES:
                    break
        finally:
            book.close()
    else:
        text = decode(path.read_bytes())
        if suffix == '.json':
            entries = json_entries(json.loads(text))
        elif suffix in {'.csv', '.tsv'}:
            try:
                dialect = csv.Sniffer().sniff(text[:8192], delimiters=',;\t')
            except csv.Error:
                dialect = csv.excel_tab if suffix == '.tsv' else csv.excel
            entries = []
            for row in csv.reader(io.StringIO(text), dialect):
                entries.extend(text_entries(' : '.join(row)))
                if len(entries) >= MAX_ENTRIES:
                    break
        elif suffix in {'.txt', '.m3u', '.m3u8'}:
            entries = text_entries(text)
        else:
            raise ValueError('Usa TXT, CSV, TSV, JSON, XLSX, DOCX, M3U o M3U8.')
    result = unique_entries(entries)
    if not result:
        raise ValueError('No encontré enlaces HTTPS de YouTube (videos o búsquedas), SoundCloud o Vimeo en esta lista.')
    return result
