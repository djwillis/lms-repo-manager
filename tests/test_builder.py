import os
import tempfile
import zipfile
import pytest
from lrm.builder import build_plugin

FIXTURES = os.path.join(os.path.dirname(__file__), 'fixtures')


class TestBuildPlugin:
    def test_creates_zip_in_pool(self):
        plugin_src = os.path.join(FIXTURES, 'fake-plugin')
        with tempfile.TemporaryDirectory() as tmp:
            config = {'plugins': {'TestPlugin': {'path': plugin_src}}}
            zip_path = build_plugin('TestPlugin', '1.2.3', config, tmp)
            assert os.path.exists(zip_path)
            assert zip_path.endswith('TestPlugin-1.2.3.zip')
            assert os.path.dirname(zip_path) == tmp

    def test_zip_has_correct_structure(self):
        plugin_src = os.path.join(FIXTURES, 'fake-plugin')
        with tempfile.TemporaryDirectory() as tmp:
            config = {'plugins': {'TestPlugin': {'path': plugin_src}}}
            zip_path = build_plugin('TestPlugin', '1.2.3', config, tmp)

            with zipfile.ZipFile(zip_path, 'r') as zf:
                names = zf.namelist()
                for name in names:
                    assert name.startswith('fake-plugin/')
                install_found = any(n.endswith('/install.xml') for n in names)
                assert install_found

    def test_injects_version(self):
        plugin_src = os.path.join(FIXTURES, 'fake-plugin')
        with tempfile.TemporaryDirectory() as tmp:
            config = {'plugins': {'TestPlugin': {'path': plugin_src}}}
            zip_path = build_plugin('TestPlugin', '2.0.0-beta', config, tmp)

            with zipfile.ZipFile(zip_path, 'r') as zf:
                for name in zf.namelist():
                    if name.endswith('/install.xml'):
                        content = zf.read(name).decode('utf-8')
                        assert '<version>2.0.0-beta</version>' in content

    def test_unknown_plugin_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            config = {'plugins': {}}
            with pytest.raises(ValueError, match='Unknown plugin'):
                build_plugin('NoSuchPlugin', '1.0', config, tmp)

    def test_missing_source_dir_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            config = {'plugins': {'Missing': {'path': '/no/such/path'}}}
            with pytest.raises(FileNotFoundError):
                build_plugin('Missing', '1.0', config, tmp)
