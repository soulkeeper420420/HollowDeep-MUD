"""Compile the trusted ABI probe in disposable storage, never user input."""
import json
import subprocess
import tempfile
from pathlib import Path

def probe(source):
    source=Path(source).resolve()
    if not (source/'mstruct.h').is_file():raise ValueError('Native headers unavailable')
    with tempfile.TemporaryDirectory(prefix='hd-native-layout-') as tmp:
        binary=Path(tmp)/'probe'
        subprocess.run(['gcc','-m32','-std=gnu89','-I',str(source),str(Path(__file__).with_name('native_layout.c')),'-o',str(binary)],check=True,timeout=30)
        result=subprocess.check_output([str(binary)],timeout=10)
        return json.loads(result)
