"""Windows entry point for Beatly."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--list', action='append', default=[])
    parser.add_argument('--data-dir')
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    from descargador.core import Library, data_directory, node_executable, ffmpeg, VERSION
    if args.check:
        import yt_dlp
        import openpyxl
        from yt_dlp.version import __version__
        from descargador.sources import download_options
        node = node_executable()
        if not node:
            raise RuntimeError('Falta el motor JavaScript de YouTube.')
        assert download_options('http://127.0.0.1:1', node_path=node)['playlistend'] == 50
        flags = 0x08000000 if os.name == 'nt' else 0
        subprocess.run([node, '--version'], check=True, stdout=subprocess.DEVNULL, creationflags=flags)
        subprocess.run([ffmpeg(), '-version'], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags)
        print(json.dumps({'ok': True, 'version': VERSION, 'yt_dlp': __version__}))
        return
    import tkinter as tk
    from descargador.gui import Application
    root = tk.Tk()
    icon = Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parent)) / 'assets' / 'beatly' / 'Beatly.ico'
    if icon.exists():
        root.iconbitmap(str(icon))
    Application(root, Library(args.data_dir or data_directory()), args.list)
    root.mainloop()


if __name__ == '__main__':
    if getattr(sys, 'frozen', False) and sys.stdout is None:
        sys.stdout = open(os.devnull, 'w')
        sys.stderr = open(os.devnull, 'w')
    try:
        main()
    except Exception:
        if '--check' in sys.argv:
            import traceback
            report = Path(os.environ.get('BEAT_DOWNLOADER_CHECK_REPORT', Path(sys.executable).resolve().parent / 'check-error.txt'))
            report.write_text(traceback.format_exc(), encoding='utf-8')
            raise SystemExit(1)
        raise
