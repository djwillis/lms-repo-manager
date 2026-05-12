"""CLI entry point -- subcommand dispatch for lrm."""
import argparse
import os
import sys
from urllib.parse import urlparse

from lrm.config import load_config
from lrm.pool import get_pool_path, auto_clean_pool
from lrm.builder import build_plugin
from lrm.profile import promote as do_promote, remove as do_remove, list_profile
from lrm.server import serve
from lrm.deploy import deploy


def cmd_build(args, config):
    pool_dir = get_pool_path(config)
    profile = args.profile or config['defaults']['profile']
    channel = args.channel or config['defaults']['channel']

    if profile and profile not in config['profiles']:
        print(f"Error: Unknown profile '{profile}'", file=sys.stderr)
        sys.exit(1)
    if channel not in config['channels']:
        print(f"Error: Unknown channel '{channel}'", file=sys.stderr)
        sys.exit(1)

    if args.all:
        plugins = config.get('plugins', {})
        if not plugins:
            print('No plugins configured in workspace.toml', file=sys.stderr)
            sys.exit(1)
        for plugin_id, plugin_info in plugins.items():
            _build_one(plugin_id, plugin_info['path'], profile, channel, config, pool_dir,
                       version=args.version)
    elif args.plugin:
        plugin_info = config['plugins'].get(args.plugin)
        if not plugin_info:
            print(f"Error: Unknown plugin '{args.plugin}'", file=sys.stderr)
            sys.exit(1)
        _build_one(args.plugin, plugin_info['path'], profile, channel, config, pool_dir,
                   version=args.version)
    else:
        print('Specify a plugin or use --all.', file=sys.stderr)
        sys.exit(1)

    if args.serve:
        if not profile:
            print('Error: --serve requires --profile', file=sys.stderr)
            sys.exit(1)
        profile_url = config['profiles'][profile].get('url')
        port = _resolve_port(args.serve_port, profile_url)
        profile_dir = config['profiles'][profile]['output']
        if not os.path.isdir(profile_dir):
            os.makedirs(profile_dir, exist_ok=True)
        serve(profile_dir, port=port, url=profile_url)


def _build_one(plugin_id, plugin_path, profile, channel, config, pool_dir,
               version=None):
    # Version semantics:
    #   - explicit `version` argument  -> use that exact value, and after a
    #     successful build (+ promote, if requested) write it back to the
    #     source install.xml so subsequent builds start from this value.
    #   - no version argument          -> auto-bump the version already in
    #     install.xml; on success the bumped value is written back.
    if version:
        pass
    else:
        current = _read_plugin_version(plugin_path)
        if not current:
            print(f"Skipping {plugin_id}: could not read version from install.xml")
            return
        version = _bump_version(current)

    zip_path = build_plugin(plugin_id, version, config, pool_dir)
    print(f'Built: {zip_path}')

    removed = auto_clean_pool(config, pool_dir)
    if removed:
        print(f'Cleaned {len(removed)} old pool entries')

    if profile:
        do_promote(plugin_id, version, profile, channel, config, pool_dir)
        print(f'Promoted {plugin_id} {version} to {profile}/{channel}')
        # Auto-clean profile output, keeping last N per plugin
        profile_keep = config.get('defaults', {}).get('keep', 3)
        from lrm.pool import clean_pool
        removed_prof = clean_pool(config['profiles'][profile]['output'], profile_keep)
        if removed_prof:
            print(f'Cleaned {len(removed_prof)} old entries from {profile}')

    # Persist the version to the source install.xml only after the full
    # pipeline has succeeded, so a failure mid-promote does not leave the
    # source tree advanced past what is actually published.
    from lrm.xmlgen import inject_version
    inject_version(os.path.join(plugin_path, 'install.xml'), version)


def _read_plugin_version(plugin_path):
    """Read the current version from a plugin's install.xml."""
    from lrm.xmlgen import read_install_xml
    install_xml = os.path.join(plugin_path, 'install.xml')
    if os.path.isfile(install_xml):
        meta = read_install_xml(install_xml)
        if meta:
            return meta.get('version')
    return None


def _resolve_port(explicit_port, profile_url):
    """Resolve the serve port: explicit arg > URL port > default 7890."""
    if explicit_port is not None:
        return explicit_port
    if profile_url:
        parsed = urlparse(profile_url)
        if parsed.port is not None:
            return parsed.port
    return 7890


def _bump_version(version):
    """Increment the last numeric segment of a version string.

    Preserves zero-padding and any trailing suffix.
    Examples: 0.2.0070-dev -> 0.2.0071-dev, 0.2.70 -> 0.2.71.
    """
    import re
    m = re.match(r'^(.+\.)(\d+)(.*)$', version)
    if not m:
        return version
    prefix, num, suffix = m.groups()
    width = len(num)
    bumped = str(int(num) + 1).zfill(width)
    return f'{prefix}{bumped}{suffix}'


def cmd_promote(args, config):
    pool_dir = get_pool_path(config)
    channels = args.channel or [config['defaults']['channel']]

    if args.to not in config['profiles']:
        print(f"Error: Unknown profile '{args.to}'", file=sys.stderr)
        sys.exit(1)
    for ch in channels:
        if ch not in config['channels']:
            print(f"Error: Unknown channel '{ch}'", file=sys.stderr)
            sys.exit(1)

    if args.all:
        for plugin_id in config.get('plugins', {}):
            latest_ver = _latest_pool_version(pool_dir, plugin_id)
            if not latest_ver:
                print(f'Skipping {plugin_id}: no builds in pool', file=sys.stderr)
                continue
            _promote_to_channels(plugin_id, latest_ver, args.to, channels, config, pool_dir)
    elif args.plugin and args.version:
        _promote_to_channels(args.plugin, args.version, args.to, channels, config, pool_dir)
    else:
        print('Specify a plugin and version, or use --all.', file=sys.stderr)
        sys.exit(1)


def _promote_to_channels(plugin_id, version, profile, channels, config, pool_dir):
    for ch in channels:
        do_promote(plugin_id, version, profile, ch, config, pool_dir)
    ch_list = ','.join(channels)
    print(f'Promoted {plugin_id} {version} to {profile}/{ch_list}')


def _latest_pool_version(pool_dir, plugin_id):
    """Find the latest version of a plugin in the pool (by mtime)."""
    try:
        entries = os.listdir(pool_dir)
    except OSError:
        return None
    matching = [e for e in entries
                if e.startswith(f'{plugin_id}-') and e.endswith('.zip')]
    if not matching:
        return None
    matching.sort(key=lambda x: os.path.getmtime(os.path.join(pool_dir, x)),
                  reverse=True)
    # Extract version from filename: PluginId-VERSION.zip
    latest = matching[0]
    prefix = f'{plugin_id}-'
    suffix = '.zip'
    return latest[len(prefix):-len(suffix)]


def cmd_remove(args, config):
    channel = args.channel
    if args.from_profile not in config['profiles']:
        print(f"Error: Unknown profile '{args.from_profile}'", file=sys.stderr)
        sys.exit(1)
    if channel and channel not in config['channels']:
        print(f"Error: Unknown channel '{channel}'", file=sys.stderr)
        sys.exit(1)

    do_remove(args.plugin, args.from_profile, channel, config)
    scope = (
        f'{args.from_profile}/{channel}'
        if channel
        else f'{args.from_profile} (all channels)'
    )
    print(f'Removed {args.plugin} from {scope}')


def cmd_list(args, config):
    if args.pool:
        from lrm.pool import list_pool
        pool_dir = get_pool_path(config)
        zips = list_pool(pool_dir)
        if not zips:
            print('Pool is empty.')
        else:
            print('Pool:')
            for z in zips:
                full = os.path.join(pool_dir, z)
                size = os.path.getsize(full)
                print(f'  {z}  ({size:,} bytes)')
        return

    profile = args.profile or config['defaults']['profile']
    channel = args.channel or config['defaults']['channel']

    if profile not in config['profiles']:
        print(f"Error: Unknown profile '{profile}'", file=sys.stderr)
        sys.exit(1)

    profile_dir = config['profiles'][profile]['output']
    plugins = list_profile(profile_dir)
    if not plugins:
        print(f'No plugins promoted to {profile}/{channel}.')
    else:
        print(f'{profile}/{channel}:')
        for pid, version in sorted(plugins.items()):
            print(f'  {pid} {version}')


def main():
    parser = argparse.ArgumentParser(
        prog='lrm',
        description='LMS Repo Manager -- build, manage, and deploy LMS plugin repositories',
    )
    parser.add_argument(
        '--config', default='workspace.toml',
        help='Path to workspace.toml (default: ./workspace.toml)',
    )

    sub = parser.add_subparsers(dest='command')
    sub.required = True

    # build
    p = sub.add_parser('build', help='Build a plugin zip in the pool')
    p.add_argument(
        'plugin', nargs='?',
        help='Plugin ID from workspace.toml (optional with --all)',
    )
    p.add_argument(
        'version', nargs='?',
        help='Version to inject (reads from install.xml if omitted)',
    )
    p.add_argument('--all', action='store_true', help='Build all configured plugins')
    p.add_argument('--profile', help='Also promote to this profile')
    p.add_argument('--channel', help='Channel for promotion (default from config)')
    p.add_argument('--serve', action='store_true', help='Start HTTP server after build')
    p.add_argument(
        '--serve-port', type=int, default=None,
        help='Port for --serve (default: from profile URL, or 7890)',
    )

    # promote
    p = sub.add_parser('promote', help='Promote a pool zip to a profile')
    p.add_argument(
        'plugin', nargs='?',
        help='Plugin ID (optional with --all)',
    )
    p.add_argument(
        'version', nargs='?',
        help='Exact version to promote (optional with --all)',
    )
    p.add_argument('--all', action='store_true', help='Promote latest of all plugins')
    p.add_argument('--to', required=True, help='Target profile')
    p.add_argument(
        '--channel', nargs='*', default=None,
        help='Target channel(s) (default from config)',
    )

    # remove
    p = sub.add_parser('remove', help='Remove a plugin from a profile')
    p.add_argument('plugin', help='Plugin ID')
    p.add_argument(
        '--from', dest='from_profile', required=True,
        help='Profile to remove from',
    )
    p.add_argument(
        '--channel',
        help='Channel to remove from (omit for all channels)',
    )

    # list
    p = sub.add_parser('list', help='List promoted plugins or pool contents')
    p.add_argument('--profile', help='Profile to list')
    p.add_argument('--channel', help='Channel to list')
    p.add_argument('--pool', action='store_true', help='List pool contents instead')

    # serve
    p = sub.add_parser('serve', help='Start a local HTTP server for testing')
    p.add_argument('--profile', help='Profile to serve (default from config)')
    p.add_argument('--channel', help='Channel whose XML to serve (default from config)')
    p.add_argument('--port', type=int, default=None, help='Port (default: from profile URL, or 7890)')

    # clean
    p = sub.add_parser('clean', help='Remove old builds')
    p.add_argument('--pool', action='store_true', help='Clean the pool')
    p.add_argument('--profile', help='Clean a specific profile')
    p.add_argument(
        '--keep', type=int,
        help='Number of versions to keep per plugin',
    )

    # deploy
    p = sub.add_parser('deploy', help='Deploy a profile')
    p.add_argument('--profile', required=True, help='Profile to deploy')
    p.add_argument('--netlify', action='store_true', help='Push to Netlify')

    # init
    p = sub.add_parser('init', help='Create a starter workspace.toml')
    p.add_argument('path', nargs='?', default='.', help='Directory (default: .)')

    args = parser.parse_args()

    if args.command != 'init':
        config_path = args.config
        if not os.path.isfile(config_path):
            print(
                f"Error: Config file not found: {config_path}", file=sys.stderr,
            )
            print(
                'Run "lrm init" to create a starter workspace.toml',
                file=sys.stderr,
            )
            sys.exit(1)
        config = load_config(config_path)

    if args.command == 'build':
        cmd_build(args, config)
    elif args.command == 'promote':
        cmd_promote(args, config)
    elif args.command == 'remove':
        cmd_remove(args, config)
    elif args.command == 'list':
        cmd_list(args, config)
    elif args.command == 'serve':
        profile = args.profile or config['defaults']['profile']
        if profile not in config['profiles']:
            print(f"Error: Unknown profile '{profile}'", file=sys.stderr)
            sys.exit(1)
        profile_url = config['profiles'][profile].get('url')
        port = _resolve_port(args.port, profile_url)
        profile_dir = config['profiles'][profile]['output']
        if not os.path.isdir(profile_dir):
            os.makedirs(profile_dir, exist_ok=True)
        serve(profile_dir, port=port, url=profile_url)
    elif args.command == 'clean':
        if args.pool:
            from lrm.pool import clean_pool
            pool_dir = get_pool_path(config)
            keep = args.keep or config['defaults']['keep']
            removed = clean_pool(pool_dir, keep)
            print(f'Cleaned {len(removed)} entries from pool.')
        elif args.profile:
            from lrm.pool import clean_pool
            if args.profile not in config['profiles']:
                print(f"Error: Unknown profile '{args.profile}'", file=sys.stderr)
                sys.exit(1)
            profile_dir = config['profiles'][args.profile]['output']
            keep = args.keep or config['defaults']['keep']
            removed = clean_pool(profile_dir, keep)
            print(f'Cleaned {len(removed)} entries from {args.profile}.')
            from lrm.xmlgen import generate_repo_xml
            profile = config['profiles'][args.profile]
            for ch_name, channel in config.get('channels', {}).items():
                generate_repo_xml(
                    profile_dir, channel, profile,
                    config['repo'].get('title', 'LMS Plugins'),
                    plugins=config.get('plugins', {}),
                )
        else:
            print('Specify --pool or --profile to clean.', file=sys.stderr)
            sys.exit(1)
    elif args.command == 'deploy':
        if args.profile not in config['profiles']:
            print(f"Error: Unknown profile '{args.profile}'", file=sys.stderr)
            sys.exit(1)
        profile_dir = config['profiles'][args.profile]['output']
        deploy(profile_dir, netlify=args.netlify)
    elif args.command == 'init':
        _cmd_init(args)


def _cmd_init(args):
    import textwrap
    target_dir = os.path.abspath(args.path)
    config_path = os.path.join(target_dir, 'workspace.toml')

    if os.path.exists(config_path):
        print(f'workspace.toml already exists at {config_path}')
        sys.exit(1)

    content = textwrap.dedent('''\
        [repo]
        title = "My LMS Plugins"

        [plugins]
        # Simple form (path only):
        # MyPlugin = "../MyPlugin"

        # Extended form (path + repo title/description):
        # [plugins.MyPlugin]
        # path = "../MyPlugin"
        # title = "My Plugin - Does something useful"
        # desc = "Longer description shown in the LMS plugin repository."

        [channels.stable]
        file = "lms-repo.xml"
        title = "Stable Releases"

        [channels.dev]
        file = "dev.xml"
        title = "Development Builds"

        [profiles.local]
        url = "http://localhost:7890"
        output = "output/local"

        [profiles.prod]
        url = "https://example.com"
        output = "output/prod"

        [pool]
        keep = 10   # auto-clean after each build, keep last N per plugin

        [defaults]
        profile = "local"
        channel = "dev"
        keep = 3    # default for profile output cleaning
    ''')

    os.makedirs(target_dir, exist_ok=True)
    with open(config_path, 'w') as f:
        f.write(content)
    print(f'Created {config_path}')
    print('Edit it to set your plugin paths and profile URLs.')


if __name__ == '__main__':
    main()
