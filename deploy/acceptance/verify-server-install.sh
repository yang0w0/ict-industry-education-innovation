#!/usr/bin/env bash
set -Eeuo pipefail
if [[ ${ROUTECACHE_ISOLATED_BUILD:-} != 1 || $EUID != 0 || $# != 2 || $1 != /* || $2 != /* ]]; then
  echo 'Usage on dedicated CI host: sudo ROUTECACHE_ISOLATED_BUILD=1 verify-server-install.sh ABS_PACKAGE ABS_RECEIPTS' >&2; exit 2
fi
package=$1
receipts=$2
script_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
mkdir -p -- "$receipts"
bash "$package/install.sh" --mode mock 2>&1 | tee "$receipts/install.log"
routecache-ctl health --wait > "$receipts/initial-health.json"
printf 'retained task data\n' > /var/lib/routecache-acceptance/user-sentinel.txt
config_before=$(sha256sum /etc/routecache-acceptance/manager.json | cut -d ' ' -f 1)
token_before=$(sha256sum /etc/routecache-acceptance/secrets/management-token | cut -d ' ' -f 1)
python3 "$script_dir/smoke-server.py" --isolated-build-host --receipt "$receipts/http-workflow.json"
systemctl restart routecache-acceptance-manager.service
routecache-ctl health --wait > "$receipts/restarted-health.json"
# Inspect persisted history after a clean restart, without re-creating a task.
curl_config=$(mktemp)
trap 'rm -f -- "$curl_config"' EXIT
printf 'header = "Authorization: Bearer %s"\n' "$(cat /etc/routecache-acceptance/secrets/management-token)" > "$curl_config"
curl --config "$curl_config" --fail --silent --show-error 'http://127.0.0.1:18781/api/v1/tasks?limit=50' > "$receipts/restarted-history.json"
python3 - "$receipts/restarted-history.json" "$receipts/http-workflow.json" <<'PY'
import json,sys
items=json.load(open(sys.argv[1]))['items']
expected=json.load(open(sys.argv[2]))['task_ids']
by_id={item['id']:item for item in items}
assert all(task_id in by_id and by_id[task_id]['state']=='finalized' and by_id[task_id]['report_available'] for task_id in expected)
PY
routecache-ctl upgrade "$package" 2>&1 | tee "$receipts/upgrade.log"
[[ $(sha256sum /etc/routecache-acceptance/manager.json | cut -d ' ' -f 1) == "$config_before" ]]
[[ $(sha256sum /etc/routecache-acceptance/secrets/management-token | cut -d ' ' -f 1) == "$token_before" ]]
[[ -f /var/lib/routecache-acceptance/user-sentinel.txt ]]
routecache-ctl uninstall 2>&1 | tee "$receipts/uninstall.log"
[[ -f /var/lib/routecache-acceptance/user-sentinel.txt && -f /etc/routecache-acceptance/manager.json ]]
[[ ! -e /etc/systemd/system/routecache-acceptance-manager.service && ! -e /usr/local/bin/routecache-ctl ]]
printf '{"schema":"routecache_server_install_receipt_v1","install":true,"http_mock_workflow":true,"restart_history":true,"same_version_upgrade":true,"configuration_preserved":true,"data_preserved":true,"uninstall_owned_units_removed":true,"formal_acceptance":false}\n' > "$receipts/install-receipt.json"
