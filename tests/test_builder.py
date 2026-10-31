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


class TestReleaseDocs:
    def _plugin(self, tmp_path, with_license=True):
        root = tmp_path / 'repo'
        plugin = root / 'SlimPing'
        plugin.mkdir(parents=True)
        (plugin / 'install.xml').write_text(
            "<?xml version='1.0' encoding='utf-8'?>\n"
            '<extension><id>TestPlugin</id><version>0.0.0</version></extension>\n',
            encoding='utf-8',
        )
        if with_license:
            (root / 'LICENSE').write_text(
                'GNU GENERAL PUBLIC LICENSE\n', encoding='utf-8'
            )
        return plugin

    def test_ships_licence_and_generated_readme(self, tmp_path):
        plugin = self._plugin(tmp_path)
        config = {
            'plugins': {
                'SlimPing': {
                    'path': str(plugin),
                    'title': 'SlimPing',
                    'desc': 'OpenSubsonic gateway for Lyrion',
                    'homepage': 'https://slimping.example.com/',
                    'repo': 'https://github.com/example/slimping',
                    'license': 'GPL-3.0-or-later',
                }
            }
        }
        zip_path = build_plugin(
            'SlimPing', '1.2.3', config, str(tmp_path / 'pool')
        )

        with zipfile.ZipFile(zip_path, 'r') as zf:
            names = zf.namelist()
            assert 'SlimPing/LICENSE' in names
            assert 'SlimPing/README.md' in names
            assert (
                zf.read('SlimPing/LICENSE').decode('utf-8')
                == 'GNU GENERAL PUBLIC LICENSE\n'
            )
            readme = zf.read('SlimPing/README.md').decode('utf-8')

        for expected in (
            'SlimPing',
            '1.2.3',
            'https://slimping.example.com/',
            'https://github.com/example/slimping',
            'GPL-3.0-or-later',
        ):
            assert expected in readme

    def test_readme_without_a_licence_file(self, tmp_path):
        plugin = self._plugin(tmp_path, with_license=False)
        config = {'plugins': {'SlimPing': {'path': str(plugin)}}}
        zip_path = build_plugin(
            'SlimPing', '0.1', config, str(tmp_path / 'pool')
        )

        with zipfile.ZipFile(zip_path, 'r') as zf:
            names = zf.namelist()
            assert 'SlimPing/README.md' in names
            assert 'SlimPing/LICENSE' not in names
            readme = zf.read('SlimPing/README.md').decode('utf-8')

        assert 'source repository' in readme

    def test_explicit_license_file(self, tmp_path):
        plugin = self._plugin(tmp_path, with_license=False)
        (tmp_path / 'repo' / 'COPYING').write_text(
            'custom licence text\n', encoding='utf-8'
        )
        config = {
            'plugins': {
                'SlimPing': {
                    'path': str(plugin),
                    'license_file': '../COPYING',
                }
            }
        }
        zip_path = build_plugin(
            'SlimPing', '0.1', config, str(tmp_path / 'pool')
        )

        with zipfile.ZipFile(zip_path, 'r') as zf:
            assert (
                zf.read('SlimPing/LICENSE').decode('utf-8')
                == 'custom licence text\n'
            )
