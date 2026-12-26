#!/usr/bin/env bash
# HyperDrain's lightweight setup bootstrap. No manual AppImage handling is required.
set -euo pipefail
if ! command -v python3 >/dev/null 2>&1; then
  echo 'HyperDrain setup requires Python 3. Install it from your Linux software manager, then run setup again.' >&2
  exit 1
fi
exec python3 - "$@" <<'PY'
import sys, time, urllib.request, urllib.parse
url = 'https://darkangle4022211-cpu.github.io/install.py?setup=' + str(time.time_ns())
try:
    request = urllib.request.Request(url, headers={'User-Agent': 'HyperDrain-Setup/1.0', 'Cache-Control': 'no-cache'})
    with urllib.request.urlopen(request, timeout=30) as response:
        final = urllib.parse.urlsplit(response.geturl())
        if final.scheme != 'https' or final.hostname != 'darkangle4022211-cpu.github.io':
            raise RuntimeError('Unexpected setup redirect.')
        code = response.read(256 * 1024 + 1)
    if len(code) > 256 * 1024:
        raise RuntimeError('Setup file exceeds its expected size.')
    exec(compile(code, url, 'exec'), {'__name__': '__main__', '__file__': url})
except SystemExit:
    raise
except Exception as error:
    print('HyperDrain setup could not start: ' + str(error), file=sys.stderr)
    sys.exit(1)
PY
