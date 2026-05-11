import os
import tempfile
import zipfile
import pytest
from lrm.profile import promote, remove, list_profile
from lrm.xmlgen import generate_repo_xml


class TestPromote:
    def _make_test_zip(self, path, plugin_id, version):
        zip_path = os.path.join(path, f'{plugin_id}-{version}.zip')
        with zipfile.ZipFile(zip_path, 'w') as zf:
            inner = f'{plugin_id}/'
            zf.writestr(inner + 'install.xml',
                f'<?xml version="1.0"?><extension>'
                f'<id>{plugin_id}</id>'
                f'<version>{version}</version>'
                f'<creator>TestAuthor</creator>'
                f'<name>Test {plugin_id}</name>'
                f'<description>A test plugin</description>'
                f'</extension>')
        return zip_path

    def test_copies_zip_and_generates_xml(self):
        with tempfile.TemporaryDirectory() as pool_dir:
            with tempfile.TemporaryDirectory() as output_dir:
                self._make_test_zip(pool_dir, 'SlimPing', '0.2.0')

                config = {
                    'repo': {'title': 'Test Repo'},
                    'profiles': {
                        'local': {
                            'url': 'http://localhost:7890',
                            'output': output_dir,
                        },
                    },
                    'channels': {
                        'dev': {'file': 'dev.xml', 'title': 'Dev'},
                    },
                }

                promote('SlimPing', '0.2.0', 'local', 'dev', config, pool_dir)

                copied = os.path.join(output_dir, 'SlimPing-0.2.0.zip')
                assert os.path.exists(copied)
                xml_path = os.path.join(output_dir, 'dev.xml')
                assert os.path.exists(xml_path)


class TestRemove:
    def _make_test_zip(self, path, plugin_id, version):
        zip_path = os.path.join(path, f'{plugin_id}-{version}.zip')
        with zipfile.ZipFile(zip_path, 'w') as zf:
            inner = f'{plugin_id}/'
            zf.writestr(inner + 'install.xml',
                f'<?xml version="1.0"?><extension>'
                f'<id>{plugin_id}</id>'
                f'<version>{version}</version>'
                f'<creator>TestAuthor</creator>'
                f'<name>Test {plugin_id}</name>'
                f'<description>A test plugin</description>'
                f'</extension>')
        return zip_path

    def test_removes_zip_and_regenerates(self):
        with tempfile.TemporaryDirectory() as output_dir:
            self._make_test_zip(output_dir, 'SlimPing', '0.2.0')
            self._make_test_zip(output_dir, 'Bookish', '1.0.0')

            config = {
                'repo': {'title': 'Test Repo'},
                'profiles': {
                    'local': {
                        'url': 'http://localhost:7890',
                        'output': output_dir,
                    },
                },
                'channels': {
                    'dev': {'file': 'dev.xml', 'title': 'Dev'},
                },
            }

            generate_repo_xml(
                output_dir, config['channels']['dev'],
                config['profiles']['local'], 'Test Repo',
            )

            remove('SlimPing', 'local', 'dev', config, output_dir)

            assert not os.path.exists(
                os.path.join(output_dir, 'SlimPing-0.2.0.zip'),
            )
            assert os.path.exists(
                os.path.join(output_dir, 'Bookish-1.0.0.zip'),
            )

    def test_keeps_zip_if_other_channel_references(self):
        with tempfile.TemporaryDirectory() as output_dir:
            self._make_test_zip(output_dir, 'SlimPing', '0.2.0')

            config = {
                'repo': {'title': 'Test Repo'},
                'profiles': {
                    'local': {
                        'url': 'http://localhost:7890',
                        'output': output_dir,
                    },
                },
                'channels': {
                    'dev': {'file': 'dev.xml', 'title': 'Dev'},
                    'stable': {'file': 'lms-repo.xml', 'title': 'Stable'},
                },
            }

            generate_repo_xml(
                output_dir, config['channels']['dev'],
                config['profiles']['local'], 'Dev Repo',
            )
            generate_repo_xml(
                output_dir, config['channels']['stable'],
                config['profiles']['local'], 'Stable Repo',
            )

            remove('SlimPing', 'local', 'dev', config, output_dir)

            # Zip should survive because stable still references it
            assert os.path.exists(
                os.path.join(output_dir, 'SlimPing-0.2.0.zip'),
            )


class TestListProfile:
    def _make_test_zip(self, path, plugin_id, version):
        zip_path = os.path.join(path, f'{plugin_id}-{version}.zip')
        with zipfile.ZipFile(zip_path, 'w') as zf:
            inner = f'{plugin_id}/'
            zf.writestr(inner + 'install.xml',
                f'<?xml version="1.0"?><extension>'
                f'<id>{plugin_id}</id>'
                f'<version>{version}</version>'
                f'<creator>TestAuthor</creator>'
                f'<name>Test {plugin_id}</name>'
                f'</extension>')
        return zip_path

    def test_lists_promoted_plugins(self):
        with tempfile.TemporaryDirectory() as output_dir:
            self._make_test_zip(output_dir, 'SlimPing', '0.2.0')
            self._make_test_zip(output_dir, 'Bookish', '1.0.0')

            result = list_profile(output_dir)
            assert result['SlimPing'] == '0.2.0'
            assert result['Bookish'] == '1.0.0'
