import asyncio
import gzip
import io
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).with_name('io_shim')))
from artifact_gzip_io import make_opener


class ArtifactStorageTest(unittest.TestCase):
    def test_native_binary_shards_and_text_merge_preserve_bytes(self):
        import aiofiles
        import aiofiles.threadpool
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            original = aiofiles.threadpool.sync_open
            payload = '{"正文":"向量与缓存","headers":{"X-Cache-Layer":"L3"}}\n' * 1024
            async def native_round(target):
                target.mkdir()
                (target / 'raw_records').mkdir()
                for index in range(4):
                    async with aiofiles.open(target / 'raw_records' / f'raw_records_{index}.jsonl', 'wb') as stream:
                        await stream.write(payload.encode())
                        await stream.flush()
                async with aiofiles.open(target / 'profile_export_raw.jsonl', 'w', encoding='utf-8') as output:
                    for shard in (target / 'raw_records').glob('raw_records_*.jsonl'):
                        async with aiofiles.open(shard, encoding='utf-8') as source:
                            async for line in source:
                                await output.write(line)
                        shard.unlink()
            asyncio.run(native_round(root / 'plain'))
            try:
                aiofiles.threadpool.sync_open = make_opener(original, root / 'gzip')
                asyncio.run(native_round(root / 'gzip'))
            finally:
                aiofiles.threadpool.sync_open = original
            expected = (root / 'plain/profile_export_raw.jsonl').read_bytes()
            actual = (root / 'gzip/profile_export_raw.jsonl').read_bytes()
            self.assertEqual(gzip.decompress(actual), expected)
            self.assertLess(len(actual), len(expected))

    def test_scope_append_exclusive_and_unsupported_modes(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            opener = make_opener(open, root / 'owned')
            (root / 'owned').mkdir()
            path = root / 'owned/profile_export.jsonl'
            with opener(path, 'xb') as stream:
                stream.write(b'first\n')
            with self.assertRaises(FileExistsError):
                opener(path, 'xb')
            with opener(path, 'ab') as stream:
                stream.write(b'second\n')
            with opener(path, 'rb') as stream:
                self.assertEqual(stream.read(), b'first\nsecond\n')
                with self.assertRaises(io.UnsupportedOperation):
                    stream.fileno()
            with self.assertRaises(ValueError):
                opener(path, 'r+b')
            with self.assertRaises(ValueError):
                opener(path, 'random')
            with self.assertRaises(ValueError):
                make_opener(open, Path('relative-root'))
            outside = root / 'outside.jsonl'
            with opener(outside, 'wb') as stream:
                stream.write(b'unchanged native bytes')
            self.assertEqual(outside.read_bytes(), b'unchanged native bytes')


if __name__ == '__main__':
    unittest.main()
