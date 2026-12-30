"""Verify a newly provisioned installation without starting models or a server."""
from pathlib import Path
import sys
import os

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / 'engine'))
from project import isolate
isolate()
import server
from colab_link import spec

def require(ok, name):
    if not ok:
        raise RuntimeError('Component check failed: ' + name)

def main():
    url = f'http://127.0.0.1:{server.port}'
    with server.app.test_client() as client:
        for path in ('/', '/app.js', '/style.css', '/mark.svg'):
            r = client.get(path, base_url=url)
            require(r.status_code == 200 and len(r.data) > 0, path)
            r.close()
        env = client.get('/api/environment', base_url=url).get_json()
        for field in ('fonts', 'ocr', 'tiny'):
            require(env[field], field)
        if '--offline' in sys.argv:
            require(env['engine'] and env['modelSize'], 'HY-MT')
        if '--editor' in sys.argv:
            require(env['editorSize'], 'Qwen')
        if '--cloud' in sys.argv:
            expected = root/'runtime/colab'/('Scripts/python.exe' if os.name=='nt' else 'bin/python')
            require(env['colab'] and spec.install() == expected, 'Colab CLI')
    for face in server.FACES:
        f = server.fitz.Font(fontfile=str(server.DEST / (face + '.ttf')))
        require(all(f.has_glyph(ord(c)) for c in '印页中文翻译'), face)
    print('Application and selected components verified.')

if __name__ == '__main__':
    main()
