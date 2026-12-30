"""CLI setup helper for the private environment created by the bootstrap.

The reader and the PDF worker never import this module. No source PDF, model
inference, Google authorization or Colab allocation is needed for setup.
"""
from __future__ import annotations

import argparse
import hashlib
import http.client
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import ssl
import subprocess
import sys
import tempfile
import tarfile
import time
import urllib.parse
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parents[1]
SETUP = ROOT / 'runtime/setup'
WINDOWS = os.name == 'nt'
UV = SETUP / ('uv.exe' if WINDOWS else 'uv')
PY_REL = 'Scripts/python.exe' if WINDOWS else 'bin/python'
PYTHON = ROOT / '.venv' / PY_REL
CHUNK = 1024 * 1024
ZH = False


def msg(zh, en):
    return zh if ZH else en


def report(percent, text):
    print(f'[{int(percent):3d}%] {text}', flush=True)


def safe(root, rel):
    path = PurePosixPath(rel)
    if (not rel or path.is_absolute() or '..' in path.parts or '\\' in rel
            or ':' in rel or rel != str(path) or not path.parts):
        raise ValueError('Invalid relative path')
    dest = root.joinpath(*path.parts)
    if not dest.resolve().is_relative_to(root.resolve()):
        raise ValueError('Path outside installation')
    return dest


def assets():
    records = json.loads((ROOT / 'setup/assets.json').read_text('utf-8'))
    paths = set()
    for item in records:
        url = urllib.parse.urlsplit(item['url'])
        if url.scheme != 'https' or url.netloc not in (
                'github.com', 'huggingface.co', 'raw.githubusercontent.com'):
            raise ValueError('Unexpected download origin')
        safe(ROOT, item['path'])
        if item['path'].casefold() in paths or item['size'] <= 0:
            raise ValueError('Duplicate or empty asset')
        paths.add(item['path'].casefold())
        field = 'sha256' if 'sha256' in item else 'gitBlob'
        if not re.fullmatch('[a-f0-9]{%d}' % (64 if field == 'sha256' else 40), item[field]):
            raise ValueError('Invalid asset digest')
    return records


def verified(path, item):
    if not path.is_file() or path.stat().st_size != item['size']:
        return False
    if 'sha256' in item:
        h, expected = hashlib.sha256(), item['sha256']
    else:
        # Hugging Face and Google Fonts publish Git object IDs for non-LFS files.
        h = hashlib.sha1(('blob %d\0' % item['size']).encode('ascii'))
        expected = item['gitBlob']
    with path.open('rb') as stream:
        while data := stream.read(CHUNK):
            h.update(data)
    return h.hexdigest() == expected


class HTTPSRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, message, headers, url):
        if urllib.parse.urlsplit(url).scheme != 'https':
            raise ValueError('Refusing insecure redirect')
        return super().redirect_request(request, fp, code, message, headers, url)


def fetch(item, dest, progress, opener=None, backoff=time.sleep):
    """Resume only an exact byte range. Publish only a verified complete file."""
    if verified(dest, item):
        progress(item['size'])
        return
    dest.parent.mkdir(exist_ok=True, parents=True)
    part = dest.with_name(dest.name + '.part')
    if part.is_symlink() or dest.is_symlink():
        raise ValueError('Symlink in managed assets')
    if opener is None:
        import certifi
        context = ssl.create_default_context()
        context.load_verify_locations(certifi.where())
        opener = urllib.request.build_opener(
            HTTPSRedirect(), urllib.request.HTTPSHandler(context=context)).open
    size = item['size']
    for attempt in range(4):
        try:
            start = part.stat().st_size if part.exists() else 0
            if start >= size:
                if verified(part, item):
                    os.replace(part, dest)
                    progress(size)
                    return
                part.unlink()
                start = 0
            headers = {'User-Agent': 'YinYe-Setup/1.1', 'Accept-Encoding': 'identity'}
            if start:
                headers['Range'] = f'bytes={start}-'
            request = urllib.request.Request(item['url'], headers=headers)
            with opener(request, timeout=45) as reply:
                if reply.status == 206:
                    match = re.fullmatch(r'bytes (\d+)-(\d+)/(\d+)',
                                         reply.headers.get('Content-Range', ''))
                    if not match or tuple(map(int, match.groups())) != (start, size - 1, size):
                        part.unlink(missing_ok=True)
                        raise OSError('Invalid Content-Range')
                elif reply.status == 200:
                    start = 0  # Server ignored Range. Never append a fresh copy.
                else:
                    raise OSError(f'Unexpected HTTP status {reply.status}')
                length = reply.headers.get('Content-Length')
                if length and int(length) != size - start:
                    raise OSError('Unexpected response size')
                with part.open('ab' if start else 'wb') as stream:
                    pos = start
                    last = 0
                    while block := reply.read(CHUNK):
                        pos += len(block)
                        if pos > size:
                            raise OSError('Oversized response')
                        stream.write(block)
                        if time.monotonic() - last > 2:
                            last = time.monotonic()
                            progress(pos)
            if part.stat().st_size != size:
                raise OSError('Interrupted download')
            if not verified(part, item):
                part.unlink()
                raise OSError('Checksum mismatch')
            os.replace(part, dest)
            progress(size)
            return
        except InterruptedError:
            raise
        except (OSError, http.client.HTTPException) as exc:
            if getattr(exc, 'code', 0) == 416:
                part.unlink(missing_ok=True)
            if attempt == 3:
                raise RuntimeError(f"{dest.name} · {type(exc).__name__}: {exc}") from None
            backoff(2 ** attempt)


def provision_assets(records, offline, editor, backend):
    groups = {'ocr', 'font'}
    if offline:
        groups.update(('offline', backend))
    if editor:
        groups.add('editor')
    return [item for item in records if item['group'] in groups]


def extract_engine(archive, dest):
    """The upstream Windows zip may contain an enclosing directory."""
    if archive.name.endswith('.tar.gz'):
        return extract_unix(archive, dest)
    with zipfile.ZipFile(archive) as package:
        files = [z for z in package.infolist() if not z.is_dir()]
        matches = [z for z in files if PurePosixPath(z.filename).name == 'llama-server.exe']
        if len(matches) != 1:
            raise ValueError('Missing or ambiguous llama-server.exe')
        prefix = PurePosixPath(matches[0].filename).parent
        seen = set()
        for z in files:
            safe(dest, z.filename)
            rel = PurePosixPath(z.filename)
            if rel.parent != prefix:
                continue
            if not (rel.suffix.lower() == '.dll' or rel.name == 'llama-server.exe'
                    or rel.name.upper().startswith(('LICENSE', 'COPYING', 'NOTICE'))):
                continue
            if rel.name.casefold() in seen:
                raise ValueError('Duplicate file in runtime archive')
            seen.add(rel.name.casefold())
            with package.open(z) as source, safe(dest, rel.name).open('xb') as target:
                shutil.copyfileobj(source, target, CHUNK)
        if 'llama.dll' not in seen or 'ggml.dll' not in seen:
            raise ValueError('Incomplete llama.cpp runtime')


def extract_unix(archive, dest):
    # Resolve shared-library aliases inside the archive, never on the filesystem.
    with tarfile.open(archive, 'r:gz') as package:
        files = [m for m in package if m.isfile() or m.issym() or m.islnk()]
        seen = set()
        for member in files:
            path = PurePosixPath(member.name)
            if path.is_absolute() or '..' in path.parts:
                raise ValueError('Invalid archive path')
            name = path.name
            if not (name == 'llama-server' or re.search(r'\.so(?:\.\d+)*$', name)
                    or name.endswith(('.dylib', '.metallib', '.metal', '.h'))
                    or name.upper().startswith(('LICENSE', 'NOTICE', 'COPYING'))):
                continue
            if name in seen:
                raise ValueError('Duplicate runtime file')
            seen.add(name)
            target = safe(dest, name)
            with package.extractfile(member) as source, target.open('xb') as output:
                shutil.copyfileobj(source, output, CHUNK)
            if name == 'llama-server':
                target.chmod(0o755)
        if 'llama-server' not in seen:
            raise ValueError('Missing llama-server')


def run(args, timeout=1800, env=None):
    subprocess.run([str(x) for x in args], cwd=ROOT, check=True, timeout=timeout, env=env,
                   stdin=subprocess.DEVNULL, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))


def engine(archive):
    dest = ROOT / 'runtime/llama'
    with tempfile.TemporaryDirectory(dir=SETUP) as tmp:
        stage = Path(tmp) / 'llama'
        stage.mkdir()
        extract_engine(archive, stage)
        # This command reports the engine version without loading a model.
        env = os.environ.copy()
        if sys.platform.startswith('linux'):
            env['LD_LIBRARY_PATH'] = str(stage)
        run([stage / ('llama-server.exe' if WINDOWS else 'llama-server'), '--version'],
            timeout=30, env=env)
        old = Path(tmp) / 'old'
        if dest.exists():
            dest.rename(old)
        try:
            stage.rename(dest)
        except OSError:
            if old.exists():
                old.rename(dest)
            raise


def packages(python, lockfile):
    run([UV, 'pip', 'install', '--no-config', '--no-progress', '--only-binary', ':all:',
         '--require-hashes', '--default-index', 'https://pypi.org/simple',
         '--python', python, '-r', ROOT / 'setup' / lockfile])
    run([UV, 'pip', 'check', '--no-config', '--python', python])


def download_set(selection):
    total = sum(item['size'] for item in selection)
    done = 0
    for item in selection:
        dest = safe(ROOT, item['path'])
        def progress(n):
            report(36 + 49 * (done+n) / total,
                   f"{dest.name}    {n/1e6:.1f} / {item['size']/1e6:.1f} MB")
        progress(0)
        if item['group'] == 'ocr' and not dest.exists():
            # Reuse only matching files, never modify an existing model directory.
            for base in [Path.home() / 'AppData/Local/PDFTR/models/official_models',
                         Path.home() / '.paddlex/official_models']:
                local = base / dest.parent.name / dest.name
                if verified(local, item):
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    part = dest.with_name(dest.name + '.part')
                    if not part.exists() and not part.is_symlink():
                        shutil.copyfile(local, part)
                    break
        fetch(item, dest, progress)
        done += item['size']


def provision(args):
    if not (args.offline or args.cloud) or (args.editor and not args.offline):
        raise ValueError('Invalid component selection')
    if not (SETUP / 'pending').is_file() or not (ROOT / '.yinye-install').is_file():
        raise RuntimeError('Use install.ps1 or install.sh')
    os.environ.update(PYTHONUTF8='1', PYTHONNOUSERSITE='1',
                      PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK='True',
                      PADDLE_PDX_CACHE_HOME=str(ROOT / 'data/pdx'))
    report(14, msg('安装 PDF、OCR 和排版依赖', 'Installing PDF, OCR and typesetting packages'))
    packages(PYTHON, 'app.lock')
    run([PYTHON, '-I', '-B', '-X', 'utf8', '-c',
         "import flask,cv2,pymupdf,pypdfium2,fontTools,paddle; from paddleocr import LayoutDetection,PaddleOCR"])
    if args.cloud:
        report(25, msg('安装独立的 Colab 客户端', 'Installing the isolated Colab client'))
        env = ROOT / 'runtime/colab'
        cli = env / PY_REL
        run([UV, 'venv', '--no-config', '--no-project', '--no-python-downloads', '--managed-python',
             '--allow-existing', '--python', '3.13.18', env])
        packages(cli, 'cloud.lock')
        run([cli, '-I', '-B', '-c', 'from colab_cli.runtime import ColabRuntime; '
             'from colab_cli.client import Accelerator,Variant,Shape,Assignment; '
             'from colab_cli.state import SessionState; from colab_cli.contents import ContentsClient'])
        if not (env / ('Scripts/colab.exe' if WINDOWS else 'bin/colab')).is_file():
            raise RuntimeError('Colab CLI is missing')
        if WINDOWS:
            (ROOT/'Colab-Login.cmd').write_bytes(
                b'@echo off\r\ncd /d "%~dp0"\r\n"runtime\\colab\\Scripts\\colab.exe" sessions\r\npause\r\n')
        else:
            login = ROOT / 'colab-login'
            login.write_text('#!/bin/sh\ncd "$(dirname "$0")" || exit 1\nexec ./runtime/colab/bin/colab sessions\n')
            login.chmod(0o755)
    records = assets()
    if WINDOWS:
        backend = 'vulkan' if (Path(os.environ.get('SystemRoot', 'C:/Windows')) /
                               'System32/vulkan-1.dll').is_file() else 'cpu'
    else:
        backend = 'macos' if sys.platform == 'darwin' else 'linux'
    download_set(provision_assets(records, args.offline, args.editor, backend))
    if args.offline:
        report(85, msg('检查本地推理程序', 'Checking the local translation runtime'))
        by_group = {a['group']: a for a in records if a['group'] in (backend, 'cpu')}
        try:
            engine(safe(ROOT, by_group[backend]['path']))
        except (subprocess.SubprocessError, FileNotFoundError):
            if backend != 'vulkan':
                raise
            item = by_group['cpu']
            path = safe(ROOT, item['path'])
            fetch(item, path, lambda n: report(86, 'CPU runtime · %d%%' % (100*n/item['size'])))
            engine(path)
    report(88, msg('生成中文字体，首次准备可能需要几分钟', 'Building Chinese fonts. This can take several minutes.'))
    run([PYTHON, '-I', '-B', '-X', 'utf8', ROOT / 'engine/typefaces.py'])
    report(96, msg('验证工作台组件', 'Checking the application components'))
    run([PYTHON, '-I', '-B', '-X', 'utf8', ROOT / 'setup/verify.py',
         *(['--offline'] if args.offline else []), *(['--cloud'] if args.cloud else []),
         *(['--editor'] if args.editor else [])])
    report(98, msg('组件就绪', 'Components ready'))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    for flag in ('offline', 'cloud', 'editor', 'zh'):
        parser.add_argument('--'+flag, action='store_true')
    args = parser.parse_args()
    ZH = args.zh
    try:
        provision(args)
    except InterruptedError:
        sys.exit(2)
