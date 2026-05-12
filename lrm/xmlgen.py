"""install.xml reading and lms-repo.xml generation."""
import hashlib
import os
import re
import sys
import zipfile
import xml.etree.ElementTree as ET


# Plugin filename grammar: <plugin-id>-<version>.zip where <version> begins with
# a digit run followed by at least one dotted segment, optionally suffixed by a
# pre-release tag (e.g. "-dev", ".rc1"). Anchored on .zip and the digit-dot
# prefix so plugin IDs containing hyphens still split correctly.
_ZIP_FILENAME_RE = re.compile(
    r'^(.+)-(\d+(?:\.\d+)+(?:[-.][A-Za-z0-9._-]+)?)\.zip$'
)


def parse_zip_filename(filename):
    """Extract (plugin_id, version) from a plugin zip filename.

    Returns (None, None) if the filename does not match the expected shape.
    """
    m = _ZIP_FILENAME_RE.match(filename)
    if m:
        return m.group(1), m.group(2)
    return None, None


def _extract_meta(root):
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


def read_install_xml(path):
    """Extract plugin metadata from an install.xml file.

    Returns a dict with keys: id, version, creator, title, desc, icon, module.
    Returns None if the file does not exist or cannot be parsed.
    """
    try:
        tree = ET.parse(path)
        return _extract_meta(tree.getroot())
    except (ET.ParseError, FileNotFoundError, OSError):
        return None


_VERSION_TAG_RE = re.compile(r'(<version>)([^<]*)(</version>)')


def inject_version(path, version):
    """Replace the contents of the <version> tag in an install.xml file.

    Operates as a textual replacement rather than an ElementTree round-trip so
    comments, whitespace, and attribute ordering in the source XML are
    preserved.
    """
    with open(path, 'r', encoding='utf-8') as f:
        content = f.read()
    new_content, n = _VERSION_TAG_RE.subn(
        lambda m: m.group(1) + version + m.group(3),
        content, count=1,
    )
    if n == 0:
        print(
            f"Warning: no <version> tag found in {path}; not updated",
            file=sys.stderr,
        )
        return
    if new_content != content:
        with open(path, 'w', encoding='utf-8') as f:
            f.write(new_content)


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
                        return _extract_meta(tree.getroot())
    except (ET.ParseError, zipfile.BadZipFile, KeyError, OSError):
        pass
    return None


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

        uuid = meta.get('id')
        if not uuid:
            print(
                f"Warning: skipping {entry} -- install.xml has no <id> "
                "(UUID is required for the repository manifest).",
                file=sys.stderr,
            )
            continue

        mtime = os.path.getmtime(zip_path)
        if uuid not in by_uuid or mtime > by_uuid[uuid][0]:
            # Derive a human-readable name from the zip filename
            pkg_name, _ = parse_zip_filename(entry)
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
