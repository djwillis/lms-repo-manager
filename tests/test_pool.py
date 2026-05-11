import os
import tempfile
from lrm.pool import list_pool, clean_pool, get_pool_path, auto_clean_pool


class TestGetPoolPath:
    def test_default(self):
        config = {}
        path = get_pool_path(config)
        assert path.endswith('pool')


class TestListPool:
    def test_returns_zips_newest_first(self):
        with tempfile.TemporaryDirectory() as tmp:
            open(os.path.join(tmp, 'SlimPing-0.1.0.zip'), 'w').close()
            open(os.path.join(tmp, 'SlimPing-0.2.0.zip'), 'w').close()
            open(os.path.join(tmp, 'Bookish-1.0.0.zip'), 'w').close()
            open(os.path.join(tmp, 'not-a-zip.txt'), 'w').close()

            zips = list_pool(tmp)
            assert len(zips) == 3
            assert all(z.endswith('.zip') for z in zips)

    def test_empty_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            assert list_pool(tmp) == []

    def test_nonexistent_dir(self):
        assert list_pool('/nonexistent/pool') == []


class TestCleanPool:
    def test_keeps_last_n_per_plugin(self):
        with tempfile.TemporaryDirectory() as tmp:
            for v in ['0.0.1', '0.0.2', '0.0.3', '0.0.4', '0.0.5']:
                open(os.path.join(tmp, f'SlimPing-{v}.zip'), 'w').close()
            for v in ['1.0.0', '1.0.1', '1.0.2']:
                open(os.path.join(tmp, f'Bookish-{v}.zip'), 'w').close()

            import time
            base = time.time()
            for i, f in enumerate(sorted(os.listdir(tmp))):
                os.utime(os.path.join(tmp, f), (base + i, base + i))

            removed = clean_pool(tmp, keep=2)
            assert len(removed) == 4

            remaining = os.listdir(tmp)
            slim = [f for f in remaining if f.startswith('SlimPing')]
            book = [f for f in remaining if f.startswith('Bookish')]
            assert len(slim) == 2
            assert len(book) == 2
            assert 'SlimPing-0.0.5.zip' in remaining
            assert 'Bookish-1.0.2.zip' in remaining

    def test_keep_zero_removes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            open(os.path.join(tmp, 'SlimPing-0.1.0.zip'), 'w').close()
            removed = clean_pool(tmp, keep=0)
            assert len(removed) == 0


class TestAutoCleanPool:
    def test_respects_config(self):
        with tempfile.TemporaryDirectory() as tmp:
            open(os.path.join(tmp, 'SlimPing-0.1.0.zip'), 'w').close()
            open(os.path.join(tmp, 'SlimPing-0.2.0.zip'), 'w').close()
            open(os.path.join(tmp, 'SlimPing-0.3.0.zip'), 'w').close()

            import time
            base = time.time()
            for i, f in enumerate(sorted(os.listdir(tmp))):
                os.utime(os.path.join(tmp, f), (base + i, base + i))

            config = {'pool': {'keep': 2}}
            removed = auto_clean_pool(config, tmp)
            assert len(removed) == 1

    def test_no_keep_setting_does_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            config = {'pool': {}}
            removed = auto_clean_pool(config, tmp)
            assert removed == []
