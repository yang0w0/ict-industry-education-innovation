"""Read-only gzip1 native-JSONL forecast; preserve the rejected v1 model."""
import argparse
import gzip
import hashlib
import io
import json
import math
from pathlib import Path

MIB = 1024**2


class Sink(io.RawIOBase):
    def __init__(self):
        self.bytes = 0

    def write(self, value):
        self.bytes += len(value)
        return len(value)


def project(path, archives):
    archived = None
    if not path.is_file():
        archived = archives.get(str(path.resolve()).casefold())
        if archived is None:
            raise FileNotFoundError(path)
    actual = Path(archived['archive']) if archived else path
    before, digest, sink = actual.stat(), hashlib.sha256(), Sink()
    count = 0
    with (gzip.open(actual, 'rb') if archived else actual.open('rb')) as source, gzip.GzipFile(filename='', fileobj=sink, mode='wb', compresslevel=1, mtime=0) as target:
        while chunk := source.read(65536):
            digest.update(chunk)
            count += len(chunk)
            target.write(chunk)
    after = actual.stat()
    if archived and (count != archived['source_bytes'] or digest.hexdigest() != archived['source_sha256']):
        raise RuntimeError('archive does not reproduce frozen original: '+str(path))
    return dict(path=str(path), physical_source=str(actual), archived_original_verified=bool(archived),
                decoded_bytes=count, decoded_sha256=digest.hexdigest(), gzip1_bytes=sink.bytes,
                source_stat_stable=(before.st_size,before.st_mtime_ns)==(after.st_size,after.st_mtime_ns))


def ceil_mib(value):
    return math.ceil(value/MIB)*MIB


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--v1-model', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--archive-map', type=Path)
    args = parser.parse_args()
    old = json.loads(args.v1_model.read_text(encoding='utf-8'))
    archives = {}
    if args.archive_map:
        archives = {str(Path(row['source']).resolve()).casefold(): row for row in json.loads(args.archive_map.read_text(encoding='utf-8'))['entries']}
    historical = Path(old['historical_root'])
    arms = []
    for previous in old['arms']:
        arm = previous['arm']
        root = historical/'batches'/('c1024-'+arm)
        projections = [project(root/name, archives) for name in previous['historical_file_sizes']
                       if name.startswith('artifacts/') and name.endswith('.jsonl')]
        raw_size = sum(row['gzip1_bytes'] for row in projections if row['path'].endswith('profile_export_raw.jsonl'))
        jsonl_old = sum(row['decoded_bytes'] for row in projections)
        gzip_total = sum(row['gzip1_bytes'] for row in projections)
        native_gzip = sum(row['gzip6_bytes'] for row in previous['native_log_gzip6'])
        warnings = sum(row['warning_and_error_plus_unknown_bytes'] for row in previous['native_aiperf_warning_projection'])
        fixed = previous['window_model_components']['retained_native_and_client_artifacts']-jsonl_old-native_gzip-warnings
        components = dict(
            fixed_native_other_and_mmap=ceil_mib(fixed+4*MIB),
            artifact_jsonl_gzip1=ceil_mib(2*gzip_total+8*MIB),
            gateway_and_mock_capture_gzip6=ceil_mib(1.5*native_gzip+MIB),
            native_aiperf_warnings_errors=ceil_mib(2*warnings+MIB),
            raw_merge_largest_shard_gzip_envelope=ceil_mib(2*raw_size+8*MIB),
            qdrant_storage=ceil_mib(max(160*MIB,1.5*old['dependency_data_bytes'])),
            dependency_native_log_capture=ceil_mib(2*sum(row['gzip6_bytes'] for row in old['dependency_log_gzip6'])+MIB),
            runtime_observer=16*MIB,
            shim_metadata_and_allocation_rounding=4*MIB,
            decoded_audit=112*MIB,
            finish_reserve=64*MIB)
        total = sum(components.values())
        arms.append(dict(arm=arm, exact_historical_artifact_gzip1=projections,
                         exact_historical_artifact_gzip1_total=gzip_total,
                         exact_historical_raw_gzip1=raw_size,
                         exact_fixed_native_other_and_mmap=fixed,
                         window_model_components=components, full_screen_prediction_bytes=total,
                         early_margin_bytes=768*MIB-total,
                         admitted_model=total<768*MIB))
    worst = max(arms,key=lambda row: row['full_screen_prediction_bytes'])
    report = dict(schema='collector_gzip1_jsonl_forecast_v2', admitted_model=all(row['admitted_model'] for row in arms),
                  full_screen_prediction_bytes=worst['full_screen_prediction_bytes'],
                  window_model_components=worst['window_model_components'],
                  peak_margin_bytes=768*MIB-worst['full_screen_prediction_bytes'], threshold_bytes=768*MIB,
                  scope='Offline resource forecast only, not execution admission, official acceptance, runtime qualification or a strict upper bound.',
                  no_services_or_pressure_started=True, historical_files_modified=False,
                  v1_rejection_retained=str(args.v1_model), arms=arms,
                  policy=dict(artifact_jsonl='gzip1 at original native aiofiles filesystem sink; native serializers, records, SSE and trace fields unchanged',
                              native_process_logs='gzip6 in both arms; database WAL .log files remain database data',
                              aiperf='Native --log-level WARNING; all warnings/errors/unclassified bytes retained',
                              native_filenames='Logical .jsonl paths preserved for native glob/merge/unlink. Storage manifest states gzip encoding; post-run readers must decode magic/manifest.',
                              audit='Post-close classified CSV/output samples are covered once by112MiB; not counted as pre-audit artifacts too.',
                              finish='Additional64MiB after all other components; never reduced.',
                              reserves='2x measured compressed JSONL +8MiB; 2x measured full-raw compressed size +8MiB as one-shard merge envelope; 1.5x native logs; 2x warning logs; >=160MiB Qdrant;16MiB screen observer.'),
                  compatibility_review=dict(
                      native_writer='BufferedJSONLWriterMixin._open_file117, _flush_buffer247-248 uses await aiofiles.open/write/flush; close barrier retained.',
                      native_merge='RawRecordAggregator232-239 streams decoded text line-by-line to native final sink and unlinks each consumed shard; no current fast-copy or mmap in this path.',
                      aiofiles='threadpool.sync_open returns GzipFile/ TextIOWrapper; wrap registers BufferedIOBase/TextIOBase.',
                      expected_modes=['wb','w','r'],
                      limits='Local profile only. Distributed pod upload may use stat size for decoded streams; analysis viewers using builtins.open need gzip-aware readers.'),
                  remaining_uncertainty=[
                      'Data/log amplification factors are conservative scenarios, not mathematical bounds on a changed candidate.',
                      'Four deleted historical raw shards cannot be independently sized; doubled full compressed raw is a deliberately broad largest-shard scenario.',
                      'Native per-batch flush may add gzip sync-flush overhead;8MiB reservations cover modeled fragmentation but must be verified in no-load fixtures.',
                      'Runtime capture CPU/time/latency impact remains unmeasured; apply the identical storage adapter to both arms and keep resource/timeout stops.',
                      '16MiB is the short screen observer floor. A formal600s observer cap105MiB adds89MiB to this model; formal workload sizes require a separate forecast.',
                      'All JSONL readers including independent reports must decode and verify full CRC, count, decoded SHA, final lines and HTTP trace identity joins.',
                      'Storage install scope and exact mode allowlist must be validated; no shared venv mutation is authorized.',
                      'Native process source receipts and partial gzip evidence must survive any failure; missing trailer cannot be reported as complete.'
                  ])
    args.output.write_text(json.dumps(report,ensure_ascii=True,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(admitted_model=report['admitted_model'],full_screen_prediction_bytes=report['full_screen_prediction_bytes'],
                          peak_margin_bytes=report['peak_margin_bytes'],arms=[dict(arm=row['arm'],exact_gzip1=row['exact_historical_artifact_gzip1_total'],
                          prediction=row['full_screen_prediction_bytes']) for row in arms])))


if __name__ == '__main__':
    main()
