"""Install only the reviewed application files from a pinned GitHub source zip."""
import hashlib
import locale
import os
from pathlib import Path
import re
import subprocess
import sys
import zipfile

FILES = {
    'LICENSE', 'web/app.js', 'web/index.html', 'web/style.css', 'web/mark.svg',
    'setup/app.lock', 'setup/cloud.lock', 'setup/assets.json',
    'setup/provision.py', 'setup/verify.py',
}
MODES = {'offline': ['--offline'], 'full': ['--offline', '--editor'],
         'colab': ['--cloud'], 'both': ['--offline', '--cloud']}


def included(path):
    return path in FILES or bool(re.fullmatch(r'engine/(?:colab_link/)?[a-z0-9_]+\.py', path))


def digest(files):
    return hashlib.sha256(''.join(
        f'{hashlib.sha256(files[name]).hexdigest()}  {name}\n'
        for name in sorted(files)).encode()).hexdigest()


def unpack(archive, revision, expected, root):
    if not re.fullmatch('[0-9a-f]{40}', revision):
        raise ValueError('Invalid commit')
    prefix = 'yinye-pdf-' + revision + '/'
    files = {}
    with zipfile.ZipFile(archive) as z:
        for info in z.infolist():
            if not info.filename.startswith(prefix):
                raise ValueError('Incorrect source revision')
            name = info.filename[len(prefix):]
            if not included(name):
                continue
            if name in files or info.file_size > 2_000_000 or len(files) >= 200:
                raise ValueError('Unexpected source archive')
            files[name] = z.read(info)
    if not FILES.issubset(files) or 'engine/server.py' not in files or digest(files) != expected:
        raise ValueError('Source verification failed. Retry with the current install command.')
    for name, data in files.items():
        path = root / name
        if not path.resolve().is_relative_to(root.resolve()):
            raise ValueError('Destination outside YinYe')
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(path.suffix + '.installing')
        if temporary.is_symlink():
            raise ValueError('Unexpected link')
        temporary.write_bytes(data)
        temporary.replace(path)


def launcher(root, windows):
    if windows:
        path = root / 'start.cmd'
        path.write_bytes((
            '@echo off\nsetlocal\ncd /d "%~dp0" || exit /b 1\n'
            'if exist runtime\\setup\\pending (echo Run the install command again. & exit /b 1)\n'
            'set "flags="\nif "%YINYE_NO_BROWSER%"=="1" set "flags=--headless"\n'
            '".venv\\Scripts\\python.exe" -E -s -B -X utf8 engine\\server.py %flags%\n'
        ).replace('\n', '\r\n').encode('ascii'))
    else:
        path = root / 'start'
        path.write_bytes(b'''#!/bin/sh
cd "$(dirname "$0")" || exit 1
if [ -f runtime/setup/pending ]; then echo "Run the install command again."; exit 1; fi
set --
if [ "$YINYE_NO_BROWSER" = 1 ]; then set -- --headless; fi
exec ./.venv/bin/python -E -s -B -X utf8 engine/server.py "$@"
''')
        path.chmod(0o755)
    return path


def install(root, archive, revision, expected, mode):
    if (root / '.yinye-install').read_bytes().strip() != b'yinye-v1' or mode not in MODES:
        raise ValueError('Use the YinYe install command with offline, full, colab or both')
    work = root / 'runtime/setup'
    with (work / 'lock').open('a+b') as lock:
        if os.name == 'nt':
            import msvcrt
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        pending = work / 'pending'
        pending.touch()
        unpack(archive, revision, expected, root)
        flags = list(MODES[mode])
        if (locale.getlocale()[0] or '').lower().startswith(('zh', 'chinese')):
            flags.append('--zh')
        subprocess.run([sys.executable, '-I', '-B', '-X', 'utf8',
                        root / 'setup/provision.py', *flags], check=True, cwd=root)
        start = launcher(root, os.name == 'nt')
        (work / 'revision').write_text(revision + '\n', encoding='ascii')
        pending.unlink()
    print(f'[100%] YinYe PDF · {start}', flush=True)


if __name__ == '__main__':
    try:
        install(Path(sys.argv[1]).resolve(), Path(sys.argv[2]), *sys.argv[3:])
    except KeyboardInterrupt:
        sys.exit('Interrupted. Run the same command to resume.')
