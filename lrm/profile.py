"""Profile management -- promote, remove, and list plugins in output profiles."""
import os
import shutil
import xml.etree.ElementTree as ET
from lrm.xmlgen import generate_repo_xml, parse_zip_filename, read_install_xml


def _find_zip_in_pool(pool_dir, plugin_id, version):
    """Locate a specific plugin zip in the pool."""
    expected = f'{plugin_id}-{version}.zip'
    zip_path = os.path.join(pool_dir, expected)
    if os.path.isfile(zip_path):
        return zip_path
    raise FileNotFoundError(f"Zip not found in pool: {expected}")


def promote(plugin_id, version, profile_name, channel_name, config, pool_dir):
    """Copy a zip from the pool into a profile output dir and regenerate XML."""
    profile = config['profiles'][profile_name]
    channel = config['channels'][channel_name]
    output_dir = profile['output']

    src = _find_zip_in_pool(pool_dir, plugin_id, version)
    dst = os.path.join(output_dir, os.path.basename(src))

    os.makedirs(output_dir, exist_ok=True)
    shutil.copy2(src, dst)

    # Copy plugin icon to profile output as <plugin_id>.png
    _copy_plugin_icon(plugin_id, config, output_dir)

    # Copy workspace inc_repo/ contents (robots.txt, favicon, etc.)
    _copy_inc_repo(config, output_dir)

    generate_repo_xml(
        output_dir, channel, profile,
        config['repo'].get('title', 'LMS Plugins'),
        plugins=config.get('plugins', {}),
    )


def remove(plugin_id, profile_name, channel_name, config, profile_dir_override=None):
    """Remove a plugin from a channel within a profile.

    If channel_name is None, removes from all channels. After XML regeneration,
    any zip no longer referenced by any channel is deleted.
    """
    profile = config['profiles'][profile_name]
    output_dir = profile_dir_override or profile['output']

    # Sweep any stragglers from an interrupted previous remove(): a kill between
    # the rename and the restore step would otherwise strand these files.
    try:
        for entry in os.listdir(output_dir):
            if entry.endswith('.tmp-remove'):
                try:
                    os.remove(os.path.join(output_dir, entry))
                except OSError:
                    pass
    except OSError:
        pass

    if channel_name:
        channels_to_remove_from = {channel_name: config['channels'][channel_name]}
    else:
        channels_to_remove_from = dict(config.get('channels', {}))

    all_channels = config.get('channels', {})

    # Find zips belonging to this plugin
    plugin_zips = []
    try:
        for entry in os.listdir(output_dir):
            if entry.startswith(f'{plugin_id}-') and entry.endswith('.zip'):
                plugin_zips.append(os.path.join(output_dir, entry))
    except OSError:
        return

    # Temporarily move zips out so they are excluded from regeneration
    saved = {}
    for zip_path in plugin_zips:
        tmp_path = zip_path + '.tmp-remove'
        os.rename(zip_path, tmp_path)
        saved[tmp_path] = zip_path

    try:
        # Regenerate channel XMLs we are removing from (zips hidden, so excluded)
        for ch_name, channel in channels_to_remove_from.items():
            generate_repo_xml(
                output_dir, channel, profile,
                config['repo'].get('title', 'LMS Plugins'),
                plugins=config.get('plugins', {}),
            )

        # Restore zips still referenced by channels NOT being removed from
        for tmp_path, orig_path in list(saved.items()):
            zip_name = os.path.basename(orig_path)
            still_needed = False
            for ch_name, channel in all_channels.items():
                if ch_name in channels_to_remove_from:
                    continue
                xml_path = os.path.join(output_dir, channel['file'])
                if not os.path.isfile(xml_path):
                    continue
                try:
                    tree = ET.parse(xml_path)
                    for plugin_el in tree.getroot().findall('.//plugin'):
                        url_el = plugin_el.find('url')
                        if url_el is not None and url_el.text and zip_name in url_el.text:
                            still_needed = True
                            break
                except (ET.ParseError, OSError):
                    pass
                if still_needed:
                    break

            if still_needed:
                os.rename(tmp_path, orig_path)
                del saved[tmp_path]
    finally:
        # Remove any temp files left (not restored = not needed)
        for tmp_path in saved:
            try:
                os.remove(tmp_path)
            except OSError:
                pass


def list_profile(output_dir):
    """Return a dict of {plugin_id: version} for zips in a profile directory."""
    result = {}
    try:
        for entry in os.listdir(output_dir):
            if not entry.endswith('.zip'):
                continue
            pid, ver = parse_zip_filename(entry)
            if pid:
                result[pid] = ver
    except OSError:
        pass
    return result


def _copy_plugin_icon(plugin_id, config, output_dir):
    """Copy a plugin's icon from source to the profile output as <plugin_id>.png."""
    pkg_info = config.get('plugins', {}).get(plugin_id)
    if not pkg_info:
        return

    src_dir = pkg_info['path']
    install_xml = os.path.join(src_dir, 'install.xml')
    meta = read_install_xml(install_xml)
    if not meta or not meta.get('icon'):
        return

    # install.xml icon path is relative to LMS root, e.g. plugins/SlimPing/html/images/icon_svg.png
    # The source tree mirrors this under HTML/EN/
    icon_src = os.path.join(src_dir, 'HTML', 'EN', meta['icon'])
    if not os.path.isfile(icon_src):
        return

    icon_dst = os.path.join(output_dir, f'{plugin_id}.png')
    shutil.copy2(icon_src, icon_dst)


def _copy_inc_repo(config, output_dir):
    """Copy inc_repo/ directory contents (recursively) into the profile output."""
    ws_dir = config.get('_workspace_dir')
    if not ws_dir:
        return
    inc_dir = os.path.join(ws_dir, 'inc_repo')
    if not os.path.isdir(inc_dir):
        return
    for name in os.listdir(inc_dir):
        src = os.path.join(inc_dir, name)
        dst = os.path.join(output_dir, name)
        if os.path.isdir(src):
            shutil.copytree(src, dst, dirs_exist_ok=True)
        elif os.path.isfile(src):
            shutil.copy2(src, dst)
