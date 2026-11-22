set -euo pipefail
base=$1
dest=$2
case "$dest" in "$base"/attempt-0[2-9]) ;; *) exit 2;; esac
mkdir "$dest"
for name in plan.json requests.jsonl labels.jsonl warmup.jsonl server-stage runtime embedding-venv; do
  test -e "$base/$name"
  ln -s "$base/$name" "$dest/$name"
done
printf '%s\n' "$dest"
