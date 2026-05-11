"""End-to-end integration test: build -> promote -> list -> remove."""
import os
import subprocess
import sys
import tempfile


def test_build_promote_list_remove_cycle():
    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    with tempfile.TemporaryDirectory() as tmp:
        import shutil
        ws_src = os.path.join(
            repo_root, 'tests', 'fixtures', 'test-workspace.toml',
        )
        ws_dst = os.path.join(tmp, 'workspace.toml')
        shutil.copy2(ws_src, ws_dst)

        # Fix plugin path to be absolute
        with open(ws_dst, 'r') as f:
            content = f.read()
        content = content.replace(
            'tests/fixtures/fake-plugin',
            os.path.join(repo_root, 'tests', 'fixtures', 'fake-plugin'),
        )
        with open(ws_dst, 'w') as f:
            f.write(content)

        cli = os.path.join(repo_root, 'lrm', 'cli.py')

        def run(*args):
            return subprocess.run(
                [sys.executable, cli, '--config', ws_dst] + list(args),
                cwd=tmp, capture_output=True, text=True,
            )

        # Build
        r = run('build', 'TestPlugin', '1.0.0-test')
        assert r.returncode == 0, f'build failed: {r.stderr}\n{r.stdout}'
        assert 'Built:' in r.stdout
        pool_zip = os.path.join(tmp, 'pool', 'TestPlugin-1.0.0-test.zip')
        assert os.path.exists(pool_zip)

        # List pool
        r = run('list', '--pool')
        assert 'TestPlugin-1.0.0-test.zip' in r.stdout

        # Promote to local
        r = run('promote', 'TestPlugin', '1.0.0-test', '--to', 'local')
        assert r.returncode == 0, f'promote failed: {r.stderr}'

        # List profile
        r = run('list', '--profile', 'local')
        assert 'TestPlugin' in r.stdout

        # XML should exist
        dev_xml = os.path.join(tmp, 'output', 'local', 'dev.xml')
        assert os.path.exists(dev_xml)

        # Remove
        r = run('remove', 'TestPlugin', '--from', 'local')
        assert r.returncode == 0, f'remove failed: {r.stderr}'

        # Verify removal from profile but not pool
        assert not os.path.exists(
            os.path.join(tmp, 'output', 'local', 'TestPlugin-1.0.0-test.zip'),
        )
        assert os.path.exists(pool_zip)
