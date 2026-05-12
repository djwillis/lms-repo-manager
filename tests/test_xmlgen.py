import os
import tempfile
import zipfile
import pytest
from lrm.xmlgen import read_install_xml, inject_version, generate_repo_xml

FIXTURES = os.path.join(os.path.dirname(__file__), 'fixtures')


class TestReadInstallXml:
    def test_returns_metadata(self):
        result = read_install_xml(os.path.join(FIXTURES, 'minimal-install.xml'))
        assert result['id'] == 'SlimPing'
        assert result['version'] == '0.2.0071-dev'
        assert result['creator'] == 'DJWillis'
        assert result['title'] == 'PLUGIN_SLIMPING'
        assert result['desc'] == 'An OpenSubsonic API gateway'

    def test_nonexistent_file(self):
        result = read_install_xml('/nonexistent/install.xml')
        assert result is None


class TestInjectVersion:
    def test_updates_version(self):
        with tempfile.TemporaryDirectory() as tmp:
            import shutil
            src = os.path.join(FIXTURES, 'minimal-install.xml')
            dst = os.path.join(tmp, 'install.xml')
            shutil.copy2(src, dst)

            inject_version(dst, '9.9.9')
            result = read_install_xml(dst)
            assert result['version'] == '9.9.9'


class TestGenerateRepoXml:
    def _make_test_zip(self, zip_dir, plugin_id, version):
        zip_path = os.path.join(zip_dir, f'{plugin_id}-{version}.zip')
        with zipfile.ZipFile(zip_path, 'w') as zf:
            inner_dir = f'{plugin_id}/'
            zf.writestr(inner_dir + 'install.xml',
                f'<?xml version="1.0"?><extension>'
                f'<id>{plugin_id}</id>'
                f'<version>{version}</version>'
                f'<creator>TestAuthor</creator>'
                f'<name>Test {plugin_id}</name>'
                f'<description>A test plugin</description>'
                f'</extension>')
        return zip_path

    def test_creates_valid_xml_with_multiple_plugins(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._make_test_zip(tmp, 'SlimPing', '0.2.0071-dev')
            self._make_test_zip(tmp, 'Bookish', '1.2.3')

            channel = {'file': 'lms-repo.xml', 'title': 'Test Repo'}
            profile = {'url': 'https://example.com', 'output': tmp}

            generate_repo_xml(tmp, channel, profile, 'Test Repo')

            xml_path = os.path.join(tmp, 'lms-repo.xml')
            assert os.path.exists(xml_path)

            import xml.etree.ElementTree as ET
            tree = ET.parse(xml_path)
            root = tree.getroot()
            plugins = root.find('plugins')
            assert len(plugins.findall('plugin')) == 2

            sp = plugins.find("plugin[@name='SlimPing']")
            assert sp is not None
            assert sp.get('version') == '0.2.0071-dev'
            assert sp.find('url').text == 'https://example.com/SlimPing-0.2.0071-dev.zip'
            assert sp.find('sha').text is not None
            assert len(sp.find('sha').text) == 40

    def test_single_plugin(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._make_test_zip(tmp, 'SlimPing', '0.1.0')

            channel = {'file': 'dev.xml', 'title': 'Dev Builds'}
            profile = {'url': 'http://localhost:7890', 'output': tmp}

            generate_repo_xml(tmp, channel, profile, 'Dev Builds')

            import xml.etree.ElementTree as ET
            tree = ET.parse(os.path.join(tmp, 'dev.xml'))
            root = tree.getroot()
            assert root.find('details/title').text == 'Dev Builds'
            plugins = root.find('plugins')
            assert len(plugins.findall('plugin')) == 1

    def test_empty_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            channel = {'file': 'lms-repo.xml', 'title': 'Empty'}
            profile = {'url': 'https://example.com', 'output': tmp}

            generate_repo_xml(tmp, channel, profile, 'Empty')

            import xml.etree.ElementTree as ET
            tree = ET.parse(os.path.join(tmp, 'lms-repo.xml'))
            root = tree.getroot()
            assert root.find('plugins') is not None
            assert len(root.find('plugins').findall('plugin')) == 0

    def test_multiple_versions_same_uuid_keeps_latest_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            import time
            self._make_test_zip(tmp, 'SlimPing', '0.1.0')
            time.sleep(0.01)
            self._make_test_zip(tmp, 'SlimPing', '0.2.0')
            time.sleep(0.01)
            self._make_test_zip(tmp, 'SlimPing', '0.3.0')

            channel = {'file': 'lms-repo.xml', 'title': 'Test'}
            profile = {'url': 'https://example.com', 'output': tmp}

            generate_repo_xml(tmp, channel, profile, 'Test')

            import xml.etree.ElementTree as ET
            tree = ET.parse(os.path.join(tmp, 'lms-repo.xml'))
            root = tree.getroot()
            plugins = root.find('plugins').findall('plugin')
            assert len(plugins) == 1
            assert plugins[0].get('version') == '0.3.0'

    def test_plugin_token_falls_back_to_filename_name(self):
        with tempfile.TemporaryDirectory() as tmp:
            zip_path = os.path.join(tmp, 'SlimPing-0.2.0.zip')
            with zipfile.ZipFile(zip_path, 'w') as zf:
                zf.writestr('SlimPing/install.xml',
                    '<?xml version="1.0"?><extension>'
                    '<id>eb674be0-4f08-44f0-8fbd-89911950145e</id>'
                    '<version>0.2.0</version>'
                    '<creator>DJWillis</creator>'
                    '<name>PLUGIN_SLIMPING</name>'
                    '<description>PLUGIN_SLIMPING_DESC</description>'
                    '</extension>')

            channel = {'file': 'dev.xml', 'title': 'Dev'}
            profile = {'url': 'https://example.com', 'output': tmp}

            generate_repo_xml(tmp, channel, profile, 'Dev')

            import xml.etree.ElementTree as ET
            tree = ET.parse(os.path.join(tmp, 'dev.xml'))
            root = tree.getroot()
            plugin = root.find('plugins/plugin')
            assert plugin.get('name') == 'SlimPing'
            assert plugin.find('title').text == 'SlimPing'
            assert plugin.find('desc').text == 'SlimPing plugin'
