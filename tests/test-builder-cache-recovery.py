from pathlib import Path
import subprocess
import tempfile

# Exercise ensure_builder_repo() recovery when a cached clone in /var/tmp has
# deleted tracked files or missing/corrupted git objects.
root = Path(__file__).resolve().parents[1]
script = (root / 'client/update-custom-wsl-kernel.sh').read_text()
helper = script[script.index('ensure_builder_repo() {'):script.index('run_builder_update() {')]

with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp)
    (path / 'helper.sh').write_text(helper)
    test = r'''set -euo pipefail
source ./helper.sh
info() { :; }
warn() { :; }

# Create a local "remote" builder repo with a main branch.
git init -q --initial-branch=main remote-repo
git -C remote-repo config user.name test
git -C remote-repo config user.email test@example.invalid
mkdir -p remote-repo/scripts
printf '#!/usr/bin/env bash\necho v1\n' > remote-repo/scripts/port-wsl-kernel.sh
chmod +x remote-repo/scripts/port-wsl-kernel.sh
printf 'readme\n' > remote-repo/README.md
git -C remote-repo add -A
git -C remote-repo commit -qm 'v1'

BUILDER_GIT_URL="file://$PWD/remote-repo"
BUILDER_DIR="$PWD/cache/wsl-linux-port-builder"

# 1. Fresh clone works.
ensure_builder_repo
[[ -x "$BUILDER_DIR/scripts/port-wsl-kernel.sh" ]]
[[ -f "$BUILDER_DIR/README.md" ]]

# 2. Deleted tracked files (e.g. systemd-tmpfiles aging) are restored on update.
printf '#!/usr/bin/env bash\necho v2\n' > remote-repo/scripts/port-wsl-kernel.sh
git -C remote-repo commit -qam 'v2'
rm -f "$BUILDER_DIR/README.md" "$BUILDER_DIR/scripts/port-wsl-kernel.sh"
ensure_builder_repo
[[ -f "$BUILDER_DIR/README.md" ]]
[[ -x "$BUILDER_DIR/scripts/port-wsl-kernel.sh" ]]
grep -q 'echo v2' "$BUILDER_DIR/scripts/port-wsl-kernel.sh"

# 3. Corrupted git objects (causing fetch/checkout to fail) trigger a fresh clone.
printf '#!/usr/bin/env bash\necho v3\n' > remote-repo/scripts/port-wsl-kernel.sh
git -C remote-repo commit -qam 'v3'
head_oid="$(git -C "$BUILDER_DIR" rev-parse HEAD)"
mkdir -p "$BUILDER_DIR/.git/objects/${head_oid:0:2}"
printf 'corrupt' > "$BUILDER_DIR/.git/objects/${head_oid:0:2}/${head_oid:2}"
ensure_builder_repo
[[ -x "$BUILDER_DIR/scripts/port-wsl-kernel.sh" ]]
grep -q 'echo v3' "$BUILDER_DIR/scripts/port-wsl-kernel.sh"
compgen -G "$PWD/cache/wsl-linux-port-builder.corrupt-*" >/dev/null

printf 'PASS: builder cache fresh clone, deleted-file restore, corrupt-object recovery\n'
'''
    subprocess.run(['bash', '-c', test], cwd=path, check=True)
