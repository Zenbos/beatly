import sys
from pathlib import Path
import subprocess
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
@pytest.fixture
def hacer_audio():
    from descargador.sources import ffmpeg
    def create(path,seconds):
        subprocess.run([ffmpeg(),'-y','-v','error','-f','lavfi','-i',f'sine=frequency=330:duration={seconds}','-c:a','libmp3lame',str(path)],check=True)
        return path
    return create
