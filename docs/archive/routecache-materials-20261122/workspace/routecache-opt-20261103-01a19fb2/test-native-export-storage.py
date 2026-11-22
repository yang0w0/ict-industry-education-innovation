"""Tiny native RawRecordAggregator fixture: no services, HTTP or large inputs."""
import argparse
import asyncio
import gzip
import hashlib
import inspect
import json
import locale
from pathlib import Path
import re
import sys
import tempfile
import time
import traceback
from types import SimpleNamespace

sys.dont_write_bytecode = True


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


async def exercise(report):
    import aiofiles
    import aiofiles.threadpool
    from aiperf.common.enums import ExportLevel
    from aiperf.post_processors.raw_record_writer_processor import RawRecordAggregator

    sys.path.insert(0, str(Path(__file__).with_name('io_shim')))
    from artifact_gzip_io import make_opener
    import artifact_gzip_io

    sources = [Path(inspect.getfile(RawRecordAggregator)), Path(inspect.getfile(aiofiles.threadpool)), Path(artifact_gzip_io.__file__)]
    report['source_bindings'] = [{'path': str(path), 'sha256': digest(path)} for path in sources]
    report['native_method'] = {'qualified_name': 'RawRecordAggregator.export',
                               'first_line': RawRecordAggregator.export.__code__.co_firstlineno}
    report['text_encoding'] = {'utf8_mode': sys.flags.utf8_mode, 'locale_encoding': locale.getencoding()}
    if not sys.flags.utf8_mode:
        raise RuntimeError('Run with PYTHONUTF8=1, matching the frozen native client environment')
    original = aiofiles.threadpool.sync_open

    async def native_merge(root, adapted):
        root.mkdir()
        shards = root / 'raw_records'
        shards.mkdir()
        messages = []
        record_count = 0
        for shard_index in range(4):
            lines = []
            for record_index in range(3):
                item = {'metadata': {'request_id': f'fixture-{shard_index}-{record_index}'},
                        'start_perf_ns': 1000000+record_index, 'payload': {'model': 'fixture', 'stream': True},
                        'request_headers': {'x-request-id': f'client-{shard_index}-{record_index}'},
                        'status': 200, 'responses': [{'data': 'data: {"正文":"向量与缓存"}\n\ndata: [DONE]\n\n'}]}
                lines.append(json.dumps(item, ensure_ascii=False, separators=(',', ':')).encode('utf-8')+b'\n')
                record_count += 1
            # Native aggregation skips empty/whitespace lines; retain its behavior.
            async with aiofiles.open(shards/f'raw_records_{shard_index}.jsonl', 'wb') as target:
                await target.write(b'\n'+b''.join(lines)+b'   \n')
                await target.flush()
        aggregator = object.__new__(RawRecordAggregator)
        aggregator.exporter_config = SimpleNamespace(cfg=SimpleNamespace(artifacts=SimpleNamespace(export_level=ExportLevel.RAW)))
        aggregator.output_dir = shards
        aggregator.output_file = root/'profile_export_raw.jsonl'
        aggregator.info = messages.append
        await aggregator.export()
        match = re.search(r'Aggregated (\d+) raw records', messages[-1])
        if match is None or int(match[1]) != record_count:
            raise AssertionError('Native exported line counter differs from fixture count')
        if shards.exists() or list(root.glob('raw_records/raw_records_*.jsonl')):
            raise AssertionError('Native successful merge did not perform its original shard cleanup')
        stored = aggregator.output_file.read_bytes()
        decoded = gzip.decompress(stored) if adapted else stored
        if len(decoded.splitlines()) != record_count:
            raise AssertionError('Decoded final native export line count differs')
        return {'native_record_count': int(match[1]), 'decoded_line_count': len(decoded.splitlines()),
                'decoded_sha256': hashlib.sha256(decoded).hexdigest(), 'decoded_bytes': len(decoded),
                'stored_bytes': len(stored), 'native_shards_cleaned': True, 'native_info': messages}, decoded

    try:
        with tempfile.TemporaryDirectory(prefix='native-export-storage-') as temporary:
            base = Path(temporary)
            plain, expected = await native_merge(base/'plain', False)
            aiofiles.threadpool.sync_open = make_opener(original, base/'gzip')
            adapted, actual = await native_merge(base/'gzip', True)
            if actual != expected:
                raise AssertionError('Adapted native final export differs from original native bytes')
            report.update(plain=plain, adapted=adapted, decoded_bytes_identical=True,
                          native_counts_identical=plain['native_record_count']==adapted['native_record_count'],
                          source_unchanged_during_check=all(digest(row['path'])==row['sha256'] for row in report['source_bindings']))
            if not report['source_unchanged_during_check']:
                raise AssertionError('Native or adapter source changed during fixture')
    finally:
        aiofiles.threadpool.sync_open = original


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, default=Path(__file__).with_name('native-export-storage-validation.json'))
    args = parser.parse_args()
    started = time.monotonic()
    report = {'schema': 'real_native_raw_export_storage_validation_v1', 'passed': False,
              'services_started': False, 'http_requests': 0, 'large_historical_files_read': 0,
              'fixture': '12 small RAW-shaped valid JSONL records in four shards plus blank lines; native aggregation mechanics, not RAW schema validation',
              'buffered_writer_fixture': 'Not added: this check executes the real native raw aggregator; existing separate aiofiles writer fixture is not presented as a native BufferedJSONLWriterMixin test.',
              'script_sha256': digest(__file__)}
    try:
        asyncio.run(exercise(report))
        report['passed'] = True
    except BaseException:
        report['failure'] = traceback.format_exc()
    report['elapsed_seconds'] = time.monotonic()-started
    report['active_tasks_after_completion'] = 'asyncio.run closed its loop/default executor; no services or load were created'
    args.output.write_text(json.dumps(report, ensure_ascii=True, indent=2)+'\n', encoding='utf-8')
    print(json.dumps({'passed': report['passed'], 'elapsed_seconds': report['elapsed_seconds'],
                      'output': str(args.output)}))
    raise SystemExit(0 if report['passed'] else 1)


if __name__ == '__main__':
    main()
