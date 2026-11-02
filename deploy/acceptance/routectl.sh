#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
prefix=/opt/routecache-acceptance
config=/etc/routecache-acceptance
data=/var/lib/routecache-acceptance
owner=routecache-acceptance-installer-v1
[[ $EUID == 0 ]] || { echo 'Run with sudo.' >&2; exit 2; }
[[ -f $prefix/.installation-owner && $(cat "$prefix/.installation-owner") == "$owner" ]] || { echo 'No installer-owned installation.' >&2; exit 2; }
for path in "$prefix" "$config" "$data"; do [[ ! -L $path ]] || { echo 'Installation root symlink refused.' >&2; exit 2; }; done
command=${1:-help}; shift || true
curl_config=
cleanup() { if [[ -n $curl_config && -f $curl_config ]]; then rm -- "$curl_config"; fi; }
trap cleanup EXIT
api() {
  if [[ -z $curl_config ]]; then
    curl_config=$(mktemp)
    chmod 0600 "$curl_config"
    printf 'header = "Authorization: Bearer %s"\n' "$(cat "$config/secrets/management-token")" > "$curl_config"
  fi
  curl --config "$curl_config" --fail --silent --show-error --connect-timeout 2 --max-time 5 "$@"
}
assert_idle() {
  if [[ -f $data/resource.lock.json ]]; then
    echo 'Resource lease exists: stop/drain or reconcile interrupted ownership first.' >&2; exit 1
  fi
  if systemctl is-active --quiet routecache-acceptance-manager.service; then
    tasks=$(api 'http://127.0.0.1:18781/api/v1/tasks?limit=50') || { echo 'Cannot establish idle state; refused.' >&2; exit 1; }
    if printf '%s' "$tasks" | grep -Eq '"state"[[:space:]]*:[[:space:]]*"(queued|running|stop_requested|draining|interrupted)"'; then
      echo 'Active or interrupted task: stop/drain and reconcile before changing installed binaries.' >&2; exit 1
    fi
  else
    # Manager startup conservatively preserves interrupted ownership markers.
    if [[ -f $data/lease.json || -f $data/resource.lock.json ]]; then
      echo 'Offline task ownership is unresolved; refused.' >&2; exit 1
    fi
    if pgrep -u routecache-acceptance -f '[/](loadgen|mock-backend)( |$)' >/dev/null; then
      echo 'Owned execution child remains; refused.' >&2; exit 1
    fi
  fi
}
case "$command" in
  token) cat "$config/secrets/management-token";;
  config) printf '%s\n' "$config/manager.json" "$config/gateway.yaml" "$config/resource-manifest.json";;
  status) systemctl --no-pager --full status routecache-acceptance-manager.service; if [[ $(cat "$config/install-mode") != offline ]]; then systemctl --no-pager --full status routecache-acceptance-gateway.service; fi;;
  health)
    attempts=1; if [[ ${1:-} == --wait ]]; then attempts=30; fi
    for ((n=1;n<=attempts;n++)); do
      if response=$(api 'http://127.0.0.1:18781/api/v1/health' 2>/dev/null); then printf '%s\n' "$response"; exit 0; fi
      if ((n<attempts)); then sleep 1; fi
    done
    echo 'Manager authentication/health check failed.' >&2; exit 1;;
  start)
    if [[ $(cat "$config/install-mode") != offline ]]; then systemctl start routecache-acceptance-gateway.service; fi
    systemctl start routecache-acceptance-manager.service
    "$prefix/current/routecache-ctl" health --wait;;
  stop)
    assert_idle
    systemctl stop routecache-acceptance-manager.service routecache-acceptance-gateway.service;;
  assert-idle) assert_idle;;
  upgrade)
    [[ $# == 1 && $1 == /* && -f $1/install.sh && ! -L $1/install.sh ]] || { echo 'Usage: routecache-ctl upgrade <absolute-extracted-package-directory>' >&2; exit 2; }
    assert_idle
    exec bash "$1/install.sh" --upgrade;;
  uninstall)
    assert_idle
    [[ -f $prefix/installer-owned.txt && -f $prefix/release-inventories.txt ]] || { echo 'Ownership inventory missing; refused.' >&2; exit 1; }
    unit_count=0
    while IFS= read -r line; do
      if [[ $line == /opt/routecache-acceptance/releases/* ]]; then continue; fi
      expected=${line%% *}; path=${line#* }; path=${path# }
      case "$path" in /etc/systemd/system/routecache-acceptance-manager.service|/etc/systemd/system/routecache-acceptance-gateway.service) ;; *) echo 'Invalid ownership inventory.' >&2; exit 1;; esac
      [[ ! -L $path && -f $path && $(sha256sum -- "$path" | cut -d ' ' -f 1) == "$expected" ]] || { echo "Modified/unowned service file; preserve and reconcile: $path" >&2; exit 1; }
      unit_count=$((unit_count+1))
    done < "$prefix/installer-owned.txt"
    [[ $unit_count == 2 ]] || { echo 'Incomplete ownership inventory; refused.' >&2; exit 1; }
    systemctl disable --now routecache-acceptance-manager.service routecache-acceptance-gateway.service
    while IFS= read -r line; do
      if [[ $line == /opt/routecache-acceptance/releases/* ]]; then continue; fi
      path=${line#* }; path=${path# }; rm -- "$path"
    done < "$prefix/installer-owned.txt"
    if [[ -L /usr/local/bin/routecache-ctl && $(readlink -- /usr/local/bin/routecache-ctl) == "$prefix/current/routecache-ctl" ]]; then rm -- /usr/local/bin/routecache-ctl; fi
    if [[ -L $prefix/current && $(readlink -f -- "$prefix/current") == "$prefix/releases/"* ]]; then rm -- "$prefix/current"; fi
    systemctl daemon-reload
    # Only recorded release files with their original hashes are removed.
    for release in "$prefix"/releases/*; do
      [[ -d $release && ! -L $release && -f $release/SHA256SUMS ]] || continue
      expected_inventory=$(grep -F "  $release/SHA256SUMS" "$prefix/release-inventories.txt" 2>/dev/null | head -n 1 || true)
      if [[ -z $expected_inventory || $(sha256sum "$release/SHA256SUMS") != "$expected_inventory" ]]; then
        printf 'Preserved release with modified/missing ownership inventory: %s\n' "$release"; continue
      fi
      while IFS= read -r line; do
        expected=${line%% *}; relative=${line#* }; relative=${relative# }
        [[ $relative == ./* && $relative != *'/../'* && $relative != *'/..' ]] || continue
        path=$(realpath -m -- "$release/$relative")
        [[ $path == "$release/"* && -f $path && ! -L $path ]] || continue
        if [[ $(sha256sum -- "$path" | cut -d ' ' -f 1) == "$expected" ]]; then rm -- "$path"; else printf 'Preserved modified file: %s\n' "$path"; fi
      done < "$release/SHA256SUMS"
      rm -- "$release/SHA256SUMS"
      find "$release" -depth -type d -empty -delete
    done
    rm -- "$prefix/installer-owned.txt" "$prefix/release-inventories.txt" "$prefix/.installation-owner"
    rmdir -- "$prefix/releases" "$prefix" 2>/dev/null || true
    printf '%s\n' "Uninstalled owned programs. Configuration, task data and service account preserved: $config ; $data";;
  *) printf '%s\n' 'routecache-ctl {token|config|status|health [--wait]|start|stop|upgrade DIR|uninstall}'
     printf '%s\n' 'Stop active tests through the client/API first; stop/upgrade/uninstall refuse active or unresolved tasks.';;
esac
