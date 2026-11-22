"""Read-only historical collector forecast; never starts services or load."""
import argparse
from collections import Counter
import gzip
import hashlib
import io
import json
from pathlib import Path
import re
import time

MIB = 1024**2
EARLY = 768 * MIB
AUDIT = 112 * MIB
FINISH = 64 * MIB


class Sink(io.RawIOBase):
    def __init__(self):
        self.count = 0

    def write(self, value):
        self.count += len(value)
        return len(value)


def gzip_projection(path):
    sink, digest, total = Sink(), hashlib.sha256(), 0
    before = path.stat()
    started = time.monotonic()
    with path.open('rb') as source, gzip.GzipFile(filename='', fileobj=sink, mode='wb', compresslevel=6, mtime=0) as target:
        while chunk := source.read(65536):
            digest.update(chunk)
            total += len(chunk)
            target.write(chunk)
    after = path.stat()
    return dict(path=str(path.resolve()), decoded_bytes=total, decoded_sha256=digest.hexdigest(),
                gzip6_bytes=sink.count, saving_bytes=total-sink.count,
                elapsed_seconds=time.monotonic()-started,
                source_stat_stable=(before.st_size, before.st_mtime_ns)==(after.st_size, after.st_mtime_ns))


def warning_projection(path):
    severity = re.compile(rb'^\d{4}-\d\d-\d\d .*? - (TRACE|DEBUG|INFO|NOTICE|SUCCESS|WARNING|ERROR|CRITICAL) - ')
    by_level = Counter()
    records = Counter()
    previous = 'UNKNOWN'
    with path.open('rb') as source:
        for line in source:
            if match := severity.search(line):
                previous = match[1].decode('ascii')
                records[previous] += 1
            by_level[previous] += len(line)
    retained = sum(value for key, value in by_level.items() if key in ('UNKNOWN', 'WARNING', 'ERROR', 'CRITICAL'))
    return dict(path=str(path.resolve()), bytes_by_severity=dict(by_level), records_by_severity=dict(records),
                warning_and_error_plus_unknown_bytes=retained,
                suppressible_nonmetric_log_bytes=sum(by_level.values())-retained,
                method='Streaming severity records; multiline continuations retain their owning severity; unclassified bytes retained.')


def directory_files(root):
    return [(path, path.stat().st_size) for path in root.rglob('*') if path.is_file()]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--historical-root', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if not args.historical_root.is_absolute() or not args.output.is_absolute():
        raise ValueError('absolute explicit paths required')
    hist = args.historical_root
    dependency_root = hist / 'native-stack/dependencies'
    dependency_files = directory_files(dependency_root)
    # Database WAL files can also end in .log. They are database storage,
    # never native-process stdout/stderr streams and must not be captured gzip.
    process_logs = {path for path, _ in dependency_files if path.parent == dependency_root and path.suffix == '.log'}
    dependency_logs = [gzip_projection(path) for path in sorted(process_logs)]
    dependency_data = sum(size for path, size in dependency_files if path not in process_logs)
    arms = []
    for arm in ('baseline', 'l3'):
        root = hist / 'batches' / ('c1024-' + arm)
        files = directory_files(root)
        sizes = {str(path.relative_to(root)).replace('\\', '/'): size for path, size in files}
        native = [gzip_projection(path) for path, _ in files if 'native' in path.relative_to(root).parts and path.suffix == '.log']
        client_logs = [warning_projection(path) for path, _ in files if path.name == 'aiperf.log']
        audit_files = {name: size for name, size in sizes.items() if name in ('classified-requests.csv', 'output-samples.json')}
        observer_file = sizes.get('resources.jsonl', 0)
        samples = [json.loads(line) for line in (root / 'resources.jsonl').read_text(encoding='utf-8').splitlines()]
        high = max(samples, key=lambda value: value.get('evidence_bytes', 0))
        total = sum(sizes.values())
        post_audit = sum(audit_files.values())
        native_saving = sum(row['saving_bytes'] for row in native)
        warning_saving = sum(row['suppressible_nonmetric_log_bytes'] for row in client_logs)
        retained = total-post_audit-observer_file-native_saving-warning_saving
        pre_audit_final = total-post_audit
        transient_observed = max(0, high['evidence_bytes']-pre_audit_final)
        # The old scan is sampled, not a continuous allocation trace. Report a
        # separate whole-raw-file merge overlap scenario rather than hide it.
        raw_bytes = sizes.get('artifacts/profile_export_raw.jsonl', 0)
        components = dict(retained_native_and_client_artifacts=retained,
                          runtime_observer=16*MIB,
                          qdrant_and_dependency_storage=dependency_data,
                          dependency_log_capture=sum(row['gzip6_bytes'] for row in dependency_logs),
                          raw_merge_largest_shard_envelope=raw_bytes,
                          decoded_audit=AUDIT, finish_reserve=FINISH)
        full = sum(components.values())
        arms.append(dict(arm=arm, historical_window_bytes=total, historical_file_sizes=sizes,
                         native_log_gzip6=native, native_log_saving_bytes=native_saving,
                         native_aiperf_warning_projection=client_logs, aiperf_log_saving_bytes=warning_saving,
                         audit_files_covered_by_112MiB=audit_files,
                         observer_file_replaced_by_reserve_bytes=observer_file,
                         historical_running_high_water=high,
                         historical_pre_audit_final_bytes=pre_audit_final,
                         observed_extra_transient_bytes=transient_observed,
                         raw_merge_extra_full_copy_scenario_bytes=raw_bytes,
                         historical_replay_with_observed_peak_prediction_bytes=full-raw_bytes+transient_observed,
                         window_model_components=components, full_screen_prediction_bytes=full,
                         early_threshold_margin_bytes=EARLY-full,
                         admitted_model=full<EARLY))
    worst = max(arms, key=lambda value: value['full_screen_prediction_bytes'])
    result = dict(schema='read_only_collector_resource_forecast_v1', historical_root=str(hist.resolve()),
                  no_services_or_pressure_started=True, historical_files_modified=False,
                  assumptions=dict(native_process_log_encoding='gzip6, identical per arm; exact historical streams replayed into count sink',
                                   aiperf_log_level='WARNING; preserve every warning/error/critical and unclassified log record',
                                   immutable_raw_sse_http_trace_metrics='All retained byte-for-byte; no raw compression assumed here',
                                   runtime_observer='16MiB short-window minimum from inherited entrypoint; formal cap must be separately frozen and can be larger',
                                   qdrant='Entire historical shared dependency data charged conservatively to every arm; database .log WAL files are data, not compressible process capture; no GGUF asset copies charged',
                                   audit='112MiB includes classified CSV and output samples, rather than adding them twice',
                                   finish='64MiB required additional post-close reserve; never traded away'),
                  dependency_data_bytes=dependency_data, dependency_log_gzip6=dependency_logs, arms=arms,
                  admitted_model=all(arm['admitted_model'] for arm in arms),
                  full_screen_prediction_bytes=worst['full_screen_prediction_bytes'],
                  window_model_components=worst['window_model_components'],
                  peak_margin_bytes=EARLY-worst['full_screen_prediction_bytes'],
                  threshold_bytes=EARLY,
                  native_merge_source_evidence=dict(module='aiperf/post_processors/raw_record_writer_processor.py',
                      lines=[232,239], behavior='Writes one shard to final raw export, then unlinks that shard; overlap can reach the largest shard, not necessarily all shards at once.',
                      absent_evidence='Historical shards were deleted, so largest shard size is not independently recoverable. Full raw size is a conservative largest-shard envelope; sampled high water is not an upper bound.'),
                  uncertainty=[
                      'Forecast, not a strict upper bound or permission to execute.',
                      'Historical evidence_bytes scans occurred roughly every10s and may miss raw merge/cleanup peaks.',
                      'Model charges full raw size as the largest-shard envelope; actual roughly balanced four-shard overlap is likely smaller but not proven by surviving files.',
                      'New candidate timing/response sizes/warning volume/Qdrant growth can differ from the historical stream.',
                      'WARNING changes logging overhead and must be frozen identically in both arms; development logging overrides must be absent.',
                      'gzip6 CPU overhead is not measured by an offline compressor; collection throughput and time budget remain unqualified.',
                      'The16MiB observer value is not a waiver of a larger still-applicable formal cap; use the frozen relevant window policy.',
                      'Existing files include logical lengths. Admission must additionally use allocated disk plus aggregate and memory gates.'
                  ])
    args.output.write_text(json.dumps(result, ensure_ascii=True, indent=2)+'\n', encoding='utf-8')
    print(json.dumps(dict(admitted_model=result['admitted_model'], full_screen_prediction_bytes=result['full_screen_prediction_bytes'],
                          peak_margin_bytes=result['peak_margin_bytes'], arms=[dict(arm=x['arm'], old=x['historical_window_bytes'],
                          gzip_saving=x['native_log_saving_bytes'], warning_saving=x['aiperf_log_saving_bytes'],
                          running_peak=x['historical_running_high_water']['evidence_bytes'], prediction=x['full_screen_prediction_bytes']) for x in arms])))


if __name__ == '__main__':
    main()
