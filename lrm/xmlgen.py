"""install.xml reading and lms-repo.xml generation."""
import hashlib
import os
import re
import zipfile
import xml.etree.ElementTree as ET


def read_install_xml(path):
    """Extract plugin metadata from an install.xml file.

    Returns a dict with keys: id, version, creator, name, desc.
    Returns None if the file does not exist or cannot be parsed.
    """
    try:
        tree = ET.parse(path)
        root = tree.getroot()

        def _text(tag):
            el = root.find(tag)
            return el.text if el is not None else None

        return {
            'id': _text('id'),
            'version': _text('version') or '0.0.1',
            'creator': _text('creator') or 'Unknown',
            'name': _text('name') or _text('id') or 'Unknown',
            'desc': _text('description') or '',
            'icon': _text('icon'),
        }
    except (ET.ParseError, FileNotFoundError, OSError):
        return None


def inject_version(path, version):
    """Update the version tag in an install.xml file."""
    tree = ET.parse(path)
    root = tree.getroot()
    version_tag = root.find('version')
    if version_tag is not None:
        version_tag.text = version
        tree.write(path, encoding='utf-8', xml_declaration=True)


def _sha1(path):
    """Calculate SHA1 hex digest of a file."""
    sha = hashlib.sha1()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(65536), b''):
            sha.update(chunk)
    return sha.hexdigest()


def _read_metadata_from_zip(zip_path):
    """Extract plugin metadata from a zip's embedded install.xml."""
    try:
        with zipfile.ZipFile(zip_path, 'r') as zf:
            for name in zf.namelist():
                if name.endswith('/install.xml'):
                    with zf.open(name) as f:
                        tree = ET.parse(f)
                        root = tree.getroot()

                        def _text(tag):
                            el = root.find(tag)
                            return el.text if el is not None else None

                        return {
                            'id': _text('id'),
                            'version': _text('version') or '0.0.1',
                            'creator': _text('creator') or 'Unknown',
                            'title': _text('name') or _text('id') or 'Unknown',
                            'desc': _text('description') or '',
                            'icon': _text('icon'),
                            'module': _text('module'),
                        }
    except (ET.ParseError, zipfile.BadZipFile, KeyError, OSError):
        pass
    return None


def _parse_zip_filename(filename):
    """Extract plugin ID and version from a zip filename like SlimPing-0.2.0071-dev.zip."""
    m = re.match(r'^(.+)-(\d+\..+)\.zip$', filename)
    if m:
        return m.group(1), m.group(2)
    return None, None


def _is_string_token(text):
    """Return True if text looks like an LMS string token (PLUGIN_*)."""
    return bool(text and re.match(r'^PLUGIN_[A-Z_]+$', text))


def _module_to_name(module):
    """Extract the LMS plugin name from a module path.

    LMS derives the plugin name from the <module> field in install.xml:
      Plugins::SlimPing::Plugin         -> SlimPing
      Plugins::Audiobookshelf::Plugin   -> Audiobookshelf
      Slim::Plugin::InfoBrowser::Plugin -> InfoBrowser
    """
    if not module:
        return None
    m = re.match(r'^(?:Plugins|Slim::Plugin)::(.+?)::', module)
    return m.group(1) if m else None


def generate_repo_xml(output_dir, channel, profile, repo_title, plugins=None):
    """Generate an lms-repo.xml (or channel XML) file for a profile+channel.

    Scans output_dir for plugin zips, groups by UUID (from install.xml id),
    and writes one entry per plugin — the latest version.  The plugin ``name``
    attribute uses the short name (config key).  String tokens (PLUGIN_*) in
    title/desc fall back to the config-provided title/desc, then the short name.
    """
    root = ET.Element('extensions')
    details = ET.SubElement(root, 'details')
    title_el = ET.SubElement(details, 'title')
    title_el.set('lang', 'EN')
    title_el.text = repo_title

    plugins_node = ET.SubElement(root, 'plugins')
    plugins = plugins or {}

    try:
        entries = sorted(os.listdir(output_dir))
    except OSError:
        entries = []

    # Group zips by UUID, keeping track of mtime for latest-version selection
    by_uuid = {}
    for entry in entries:
        if not entry.endswith('.zip'):
            continue
        zip_path = os.path.join(output_dir, entry)
        meta = _read_metadata_from_zip(zip_path)
        if meta is None:
            continue

        mtime = os.path.getmtime(zip_path)
        uuid = meta['id']
        if uuid not in by_uuid or mtime > by_uuid[uuid][0]:
            # Derive a human-readable name from the zip filename
            pkg_name, _ = _parse_zip_filename(entry)
            by_uuid[uuid] = (mtime, entry, meta, pkg_name)

    # Emit one entry per UUID (latest version)
    for uuid, (_, entry, meta, pkg_name) in sorted(by_uuid.items()):
        zip_path = os.path.join(output_dir, entry)
        sha = _sha1(zip_path)

        pkg_cfg = plugins.get(pkg_name, {})

        # Derive the LMS plugin name from the <module> field — this is what
        # LMS uses internally to match plugins for upgrades, so it must not
        # change across builds.
        lms_name = _module_to_name(meta.get('module'))
        if not lms_name:
            lms_name = pkg_name or meta['id']

        plugin = ET.SubElement(plugins_node, 'plugin')
        plugin.set('name', lms_name)
        plugin.set('version', meta['version'])
        plugin.set('minTarget', '8.5')
        plugin.set('maxTarget', '*')

        # Resolve title — prefer config override, then non-token, then short name
        title = pkg_cfg.get('title')
        if not title:
            title = meta['title'] if not _is_string_token(meta['title']) else None
        if not title:
            title = pkg_name or meta['id']

        pt = ET.SubElement(plugin, 'title')
        pt.set('lang', 'EN')
        pt.text = title

        # Resolve description — config override, then non-token, then fallback
        desc = pkg_cfg.get('desc')
        if not desc:
            desc = meta['desc'] if not _is_string_token(meta['desc']) else None
        if not desc:
            desc = f'{title} plugin'

        pd = ET.SubElement(plugin, 'desc')
        pd.set('lang', 'EN')
        pd.text = desc

        pc = ET.SubElement(plugin, 'creator')
        pc.text = meta['creator']

        # Icon — include if the png exists in the output directory
        icon_name = f'{pkg_name}.png'
        if os.path.isfile(os.path.join(output_dir, icon_name)):
            pi = ET.SubElement(plugin, 'icon')
            pi.text = f"{profile['url']}/{icon_name}"

        pu = ET.SubElement(plugin, 'url')
        pu.text = f"{profile['url']}/{entry}"

        ps = ET.SubElement(plugin, 'sha')
        ps.text = sha

    tree = ET.ElementTree(root)
    ET.indent(tree, space='    ')
    xml_path = os.path.join(output_dir, channel['file'])
    tree.write(xml_path, encoding='utf-8', xml_declaration=True)
    return xml_path
