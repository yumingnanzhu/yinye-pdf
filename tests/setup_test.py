"""Offline checks of the CLI installer. No packages, accounts or models required."""
import hashlib
import io
from pathlib import Path
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'setup'))
import provision as p
import entry


class Reply(io.BytesIO):
    def __init__(self, data, status=200, span=None):
        super().__init__(data)
        self.status = status
        self.headers = {'Content-Range': span or ''}


class Setup(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.dest = self.root / 'asset'
        self.part = self.root / 'asset.part'
        self.item = dict(url='https://example.org/file', size=6,
                         sha256=hashlib.sha256(b'abcdef').hexdigest())

    def fetch(self, *replies):
        opener = Mock(side_effect=replies)
        p.fetch(self.item, self.dest, lambda n: None, opener, lambda n: None)
        self.assertEqual(self.dest.read_bytes(), b'abcdef')
        self.assertFalse(self.part.exists())
        return [c.args[0].get_header('Range') for c in opener.call_args_list]

    def test_resume(self):
        self.assertEqual(self.fetch(Reply(b'abc'), Reply(b'def', 206, 'bytes 3-5/6')),
                         [None, 'bytes=3-'])
        self.assertEqual(self.fetch(), [])

    def test_ignore_range(self):
        self.part.write_bytes(b'abc')
        self.assertEqual(self.fetch(Reply(b'abcdef')), ['bytes=3-'])

    def test_invalid_range(self):
        for error in (Reply(b'cdef', 206, 'bytes 2-5/6'), HTTPError('x', 416, 'bad', {}, None)):
            self.dest.unlink(missing_ok=True)
            self.part.write_bytes(b'abc')
            self.assertEqual(self.fetch(error, Reply(b'abcdef')), ['bytes=3-', None])

    def test_complete_partial(self):
        self.part.write_bytes(b'abcdef')
        self.assertEqual(self.fetch(), [])

    def test_untrusted_response(self):
        self.dest.write_bytes(b'previous')
        for bad in (b'wrong!', b'abcdefghi'):
            with self.assertRaises(RuntimeError):
                self.fetch(*(Reply(bad) for _ in range(4)))
            self.assertEqual(self.dest.read_bytes(), b'previous')

    def test_manifest(self):
        records = p.assets()
        for backend in ('linux', 'macos', 'vulkan', 'cpu'):
            for mode, flags in entry.MODES.items():
                items = p.provision_assets(records, '--offline' in flags, '--editor' in flags, backend)
                self.assertEqual(sum(a['group'] == 'ocr' for a in items), 15)
                self.assertEqual(sum(a['group'] == backend for a in items), int(mode != 'colab'))
                self.assertEqual(sum(a['path'].endswith('.gguf') for a in items),
                                 {'offline': 1, 'full': 2, 'both': 1, 'colab': 0}[mode])

    def test_windows_archive(self):
        archive = self.root / 'engine.zip'
        with zipfile.ZipFile(archive, 'w') as z:
            for name in ('llama-server.exe', 'llama.dll', 'ggml.dll', 'unrelated.exe'):
                z.writestr('bin/' + name, b'x')
        p.extract_engine(archive, self.root)
        self.assertTrue((self.root / 'llama-server.exe').exists())
        self.assertFalse((self.root / 'unrelated.exe').exists())

    def test_archive_traversal(self):
        for name in ('../bad', 'a/../file', 'C:ads', '/bin/tool', 'a\\..\\x'):
            with self.assertRaises(ValueError):
                p.safe(self.root, name)
        archive = self.root / 'engine.tar.gz'
        with tarfile.open(archive, 'w:gz') as z:
            z.addfile(tarfile.TarInfo('../llama-server'))
        with self.assertRaises(ValueError):
            p.extract_engine(archive, self.root)

    def test_unix_archive(self):
        archive = self.root / 'engine.tar.gz'
        with tarfile.open(archive, 'w:gz') as z:
            for name in ('llama-server', 'libllama.so.1'):
                f = tarfile.TarInfo('./bin/' + name)
                f.size = 1
                z.addfile(f, io.BytesIO(b'x'))
            link = tarfile.TarInfo('./bin/libllama.so')
            link.type, link.linkname = tarfile.SYMTYPE, 'libllama.so.1'
            z.addfile(link)
        p.extract_engine(archive, self.root)
        self.assertEqual((self.root / 'libllama.so').read_bytes(), b'x')

    def test_install_retry_and_integrity(self):
        rev = 'a' * 40
        archive = self.root / 'source.zip'
        files = dict.fromkeys(entry.FILES | {'engine/server.py'}, b'code')
        work = self.root / 'runtime/setup'
        work.mkdir(parents=True)
        (self.root / '.yinye-install').write_bytes(b'yinye-v1')
        with zipfile.ZipFile(archive, 'w') as z:
            for name in [*files, 'data/test', 'engine/../secret', 'models/a', 'web/a.js']:
                z.writestr('yinye-pdf-' + rev + '/' + name, b'code')
        with self.assertRaises(ValueError):
            entry.install(self.root, archive, rev, '0' * 64, 'offline')
        self.assertFalse((self.root / 'engine').exists())
        self.assertTrue((work / 'pending').exists())
        with patch.object(entry.subprocess, 'run') as run:
            entry.install(self.root, archive, rev, entry.digest(files), 'colab')
            args = run.call_args.args[0]
            self.assertIn('--cloud', args)
            self.assertNotIn('--offline', args)
        self.assertFalse((work / 'pending').exists())
        for name in ('data', 'secret', 'models', 'web/a.js'):
            self.assertFalse((self.root / name).exists())
        for windows in (True, False):
            script = entry.launcher(self.root, windows).read_text()
            self.assertIn('server.py', script)
            self.assertNotIn('http', script)


if __name__ == '__main__':
    unittest.main()
