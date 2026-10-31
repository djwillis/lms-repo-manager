import os
import pytest
from lrm.config import load_config

FIXTURES = os.path.join(os.path.dirname(__file__), 'fixtures')


class TestLoadConfig:
    def test_reads_all_sections(self):
        config = load_config(os.path.join(FIXTURES, 'valid-workspace.toml'))

        assert config['repo']['title'] == 'Test Plugins'

        # Plugin paths are resolved to absolute
        assert 'SlimPing' in config['plugins']
        assert 'Bookish' in config['plugins']
        assert os.path.isabs(config['plugins']['SlimPing']['path'])

        assert config['channels']['stable']['file'] == 'lms-repo.xml'
        assert config['channels']['dev']['title'] == 'Development'

        assert config['profiles']['local']['url'] == 'http://localhost:7890'
        assert os.path.isabs(config['profiles']['prod']['output'])

        assert config['pool']['keep'] == 5

        assert config['defaults']['profile'] == 'local'
        assert config['defaults']['channel'] == 'dev'
        assert config['defaults']['keep'] == 3

    def test_missing_file(self):
        with pytest.raises(FileNotFoundError):
            load_config('/nonexistent/workspace.toml')

    def test_minimal_config_gets_defaults(self):
        import tempfile
        tmp = tempfile.NamedTemporaryFile(mode='w', suffix='.toml', delete=False)
        tmp.write('[repo]\ntitle = "Minimal"\n')
        tmp.flush()
        tmp.close()

        config = load_config(tmp.name)
        os.unlink(tmp.name)

        assert config['plugins'] == {}
        assert config['channels'] == {}
        assert config['profiles'] == {}
        assert config['pool'] == {}
        assert config['defaults']['profile'] == 'local'
        assert config['defaults']['channel'] == 'stable'
        assert config['defaults']['keep'] == 3

    def test_optional_release_metadata_is_preserved(self):
        import tempfile

        tmp = tempfile.NamedTemporaryFile(
            mode='w', suffix='.toml', delete=False
        )
        tmp.write(
            '[plugins.SlimPing]\n'
            'path = "../SlimPing"\n'
            'homepage = "https://slimping.example.com/"\n'
            'repo = "https://github.com/example/slimping"\n'
            'license = "GPL-3.0-or-later"\n'
        )
        tmp.flush()
        tmp.close()

        config = load_config(tmp.name)
        os.unlink(tmp.name)

        plugin = config['plugins']['SlimPing']
        assert plugin['homepage'] == 'https://slimping.example.com/'
        assert plugin['repo'] == 'https://github.com/example/slimping'
        assert plugin['license'] == 'GPL-3.0-or-later'
        assert plugin['license_file'] is None
