#!/usr/bin/env bash
# Run as the guest's desktop user after installing OS packages.
set -euo pipefail
cache=${XDG_CACHE_HOME:-$HOME/.cache}/record-narrated-demo
mkdir -p "$cache"
cd "$cache"
python3 -m venv venv
venv/bin/python -m pip install kokoro-onnx==0.6.1 soundfile==0.13.1
base=https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0
fetch() {
    local file=$1 digest=$2
    if [[ -f $file ]] && echo "$digest  $file" | sha256sum --check --status; then return; fi
    curl -fLsS --retry 3 "$base/$file" -o "$file.part"
    echo "$digest  $file.part" | sha256sum --check
    mv "$file.part" "$file"
}
fetch kokoro-v1.0.onnx 7d5df8ecf7d4b1878015a32686053fd0eebe2bc377234608764cc0ef3636a6c5
fetch voices-v1.0.bin bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d
venv/bin/python - <<'PY'
from kokoro_onnx import Kokoro
k = Kokoro("kokoro-v1.0.onnx", "voices-v1.0.bin")
print("English voices:", " ".join(v for v in k.get_voices() if v.startswith(("af_", "am_", "bf_", "bm_"))))
PY
