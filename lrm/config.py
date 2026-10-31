"""Workspace configuration loading from TOML."""
import os
import tomllib


def load_config(path):
    """Load and validate a workspace.toml file.

    Returns a dict with keys: repo, plugins, channels, profiles, pool, defaults.
    Plugin paths are resolved to absolute paths relative to the config file.
    """
    with open(path, 'rb') as f:
        raw = tomllib.load(f)

    config_dir = os.path.dirname(os.path.abspath(path))

    plugins = raw.get('plugins', {})
    resolved_plugins = {}
    for name, value in plugins.items():
        if isinstance(value, str):
            resolved_plugins[name] = {
                'path': os.path.normpath(os.path.join(config_dir, value)),
            }
        elif isinstance(value, dict):
            resolved_plugins[name] = {
                'path': os.path.normpath(
                    os.path.join(config_dir, value['path'])
                ),
                'title': value.get('title'),
                'desc': value.get('desc'),
                'homepage': value.get('homepage'),
                'repo': value.get('repo'),
                'license': value.get('license'),
                'license_file': value.get('license_file'),
            }
        else:
            raise ValueError(
                f'Plugin {name}: expected a string path or a table with path/title/desc'
            )

    channels = raw.get('channels', {})
    for ch_name, ch in channels.items():
        if not isinstance(ch, dict) or 'file' not in ch:
            raise ValueError(
                f"Channel '{ch_name}' is missing required key 'file' "
                "(the manifest filename, e.g. 'lms-repo.xml')."
            )

    profiles = raw.get('profiles', {})
    for pname, pdata in profiles.items():
        if not isinstance(pdata, dict):
            raise ValueError(f"Profile '{pname}' must be a table.")
        for key in ('url', 'output'):
            if key not in pdata:
                raise ValueError(
                    f"Profile '{pname}' is missing required key '{key}'."
                )
        if not os.path.isabs(pdata['output']):
            pdata['output'] = os.path.normpath(
                os.path.join(config_dir, pdata['output'])
            )

    pool = raw.get('pool', {})

    defaults = raw.get('defaults', {})
    defaults.setdefault('profile', 'local')
    defaults.setdefault('channel', 'stable')
    defaults.setdefault('keep', 3)

    return {
        'repo': raw.get('repo', {}),
        'plugins': resolved_plugins,
        'channels': channels,
        'profiles': profiles,
        'pool': pool,
        'defaults': defaults,
        '_workspace_dir': config_dir,
    }
