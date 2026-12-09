"""Build and check the portable Windows downloader, including Node and FFmpeg."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from descargador.core import VERSION


def main():
    if sys.platform != 'win32':
        raise RuntimeError('Esta app se compila en Windows.')
    node = shutil.which('node')
    if not node:
        raise RuntimeError('Falta Node para empaquetar el motor JavaScript.')
    destination = ROOT / 'work' / 'releases' / VERSION
    payload = destination / 'payload'
    command = [sys.executable, '-m', 'PyInstaller', '--noconfirm', '--clean', '--onedir', '--windowed',
               '--name', 'Beatly', '--distpath', str(payload),
               '--workpath', str(destination / 'build'), '--specpath', str(destination / 'spec'),
               '--collect-all', 'yt_dlp', '--collect-all', 'yt_dlp_ejs',
               '--collect-all', 'imageio_ffmpeg',
               '--add-binary', node + ';runtime',
               '--add-data', str(ROOT / 'assets' / 'beatly') + ';assets/beatly',
               '--add-data', str(ROOT / 'assets' / 'fonts') + ';assets/fonts',
               '--icon', str(ROOT / 'assets' / 'beatly' / 'Beatly.ico'),
               str(ROOT / 'beatly.py')]
    subprocess.run(command, cwd=ROOT, check=True)
    executable = payload / 'Beatly' / 'Beatly.exe'
    report = destination / 'check-error.txt'
    env = {**os.environ, 'BEAT_DOWNLOADER_CHECK_REPORT': str(report)}
    result = subprocess.run([str(executable), '--check'], env=env, timeout=60)
    if result.returncode:
        if report.is_file():
            print(report.read_text(encoding='utf-8'))
        raise RuntimeError('La comprobación de la aplicación empaquetada no pasó.')
    shutil.copy2(ROOT / 'README.md', payload / 'LEEME.md')
    archive = destination / f'Beatly-{VERSION}-Windows.zip'
    with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as out:
        for path in payload.rglob('*'):
            if path.is_file():
                out.write(path, path.relative_to(payload))
    metadata = {'version': VERSION, 'file': archive.name, 'sha256': hashlib.sha256(archive.read_bytes()).hexdigest(),
                'size': archive.stat().st_size, 'signed': False, 'portable': True}
    (destination / 'package.json').write_text(json.dumps(metadata, indent=2), encoding='utf-8')
    install_local(payload / 'Beatly')
    print(json.dumps(metadata, indent=2))


def install_local(build):
    """Replace dist/Beatly (the copy that 'Abrir Beatly.bat' opens) with this build."""
    target = ROOT / 'dist' / 'Beatly'
    if target.exists():
        try:
            shutil.rmtree(target)
        except PermissionError:
            raise RuntimeError('Cierra Beatly (dist/Beatly) para poder reemplazarlo por la versión nueva.')
    shutil.copytree(build, target)
    print('dist/Beatly actualizado a la versión', VERSION)


if __name__ == '__main__':
    main()

