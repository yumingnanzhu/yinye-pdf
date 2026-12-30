#!/bin/sh
# YinYe PDF | Linux x86_64 (glibc) and macOS arm64
yinye_install() (
    set -eu
    umask 077
    revision='fe66ffd044dff8ff27320100a9c02a944d5bf565'
    entry_hash='cef8387b1612972b4ee70dc06d0b5919a6d66e5e69ffe4606501f9401aee3922'
    source_hash='2fe202f56768127b864ac21301eefea7ffb7ae3e1f7ca511bc5e79897cb4f6fa'
    mode=${YINYE_MODE:-offline}
    root=${YINYE_HOME:-"$HOME/.yinye"}
    case "$mode" in
        offline|full|colab|both) ;;
        *) echo 'Use offline, full, colab or both.' >&2; exit 1 ;;
    esac
    case "$root" in /*) ;; *) echo 'YINYE_HOME must be an absolute path.' >&2; exit 1 ;; esac
    case "$(uname -s)-$(uname -m)" in
        Linux-x86_64)
            platform=x86_64-unknown-linux-gnu
            uv_hash=5ef099434875a9c9178db4c6d058b829f9b0619aaf9258ee38dec848acc216b9 ;;
        Darwin-arm64)
            platform=aarch64-apple-darwin
            uv_hash=9f29a3f22aff771cb5695eb5e3f77e359177e6d09ea0278b0aa3928ec6b63fb1 ;;
        *) echo 'Use Linux x86_64 (glibc), macOS arm64 or install.ps1 on Windows x64.' >&2; exit 1 ;;
    esac
    checksum() {
        if command -v sha256sum >/dev/null; then
            sha256sum < "$1" | cut -d ' ' -f 1
        else
            shasum -a 256 < "$1" | cut -d ' ' -f 1
        fi
    }
    receive() {
        curl --proto '=https' --proto-redir '=https' -fsSL --retry 3 --connect-timeout 30 -o "$2" "$1"
    }
    mkdir -p "$root"
    if [ -f "$root/.yinye-install" ]; then
        [ "$(cat "$root/.yinye-install")" = yinye-v1 ] || { echo 'Invalid install marker.' >&2; exit 1; }
    else
        [ -z "$(ls -A "$root")" ] || { echo 'Use an empty YINYE_HOME directory.' >&2; exit 1; }
        printf '%s\n' yinye-v1 > "$root/.yinye-install"
    fi
    echo "[  1%] YinYe PDF | $mode | $root"
    if [ "$mode" != colab ]; then echo 'HY-MT1.5 7B: 4.62 GB. See README for model terms.'; fi
    work="$root/runtime/setup"
    mkdir -p "$work"
    (
        tmp=$(mktemp -d "$work/install.XXXXXXXX")
        trap 'rm -f "$tmp/uv.tar.gz" "$tmp/entry.py" "$tmp/source.zip" "$tmp/uv"; rmdir "$tmp"' EXIT
        archive="$work/uv-0.14.0-$platform.tar.gz"
        if [ ! -f "$archive" ] || [ "$(checksum "$archive")" != "$uv_hash" ]; then
            receive "https://github.com/astral-sh/uv/releases/download/0.14.0/uv-$platform.tar.gz" "$tmp/uv.tar.gz"
            [ "$(checksum "$tmp/uv.tar.gz")" = "$uv_hash" ] || { echo 'uv checksum failed.' >&2; exit 1; }
            mv "$tmp/uv.tar.gz" "$archive"
        fi
        tar -xOzf "$archive" "uv-$platform/uv" > "$tmp/uv"
        chmod 700 "$tmp/uv"
        mv "$tmp/uv" "$work/uv"

        echo '[  4%] Downloading and verifying the application'
        receive "https://raw.githubusercontent.com/yumingnanzhu/yinye-pdf/$revision/setup/entry.py" "$tmp/entry.py"
        [ "$(checksum "$tmp/entry.py")" = "$entry_hash" ] || { echo 'Entry checksum failed.' >&2; exit 1; }
        receive "https://codeload.github.com/yumingnanzhu/yinye-pdf/zip/$revision" "$tmp/source.zip"
        echo '[  8%] Preparing private Python 3.13'
        for key in $(env | sed -n 's/^\(UV_[a-zA-Z0-9_]*\)=.*/\1/p'); do unset "$key"; done
        export UV_PYTHON_INSTALL_DIR="$root/runtime/python" UV_CACHE_DIR="$root/runtime/uv-cache" UV_HTTP_TIMEOUT=180
        "$work/uv" python install --no-bin --no-config --no-progress 3.13.18
        "$work/uv" venv --no-config --no-project --no-python-downloads --managed-python --allow-existing --python 3.13.18 "$root/.venv"
        "$root/.venv/bin/python" -I -B -X utf8 "$tmp/entry.py" "$root" "$tmp/source.zip" "$revision" "$source_hash" "$mode"
    )
    exec "$root/start"
)
yinye_install
