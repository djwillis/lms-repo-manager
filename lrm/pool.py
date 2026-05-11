"""Pool management -- immutable build artifact storage."""
import os
import re


def get_pool_path(config):
    """Return the absolute path to the pool directory."""
    return os.path.abspath(config.get('pool', {}).get('path', 'pool'))


def list_pool(pool_dir):
    """Return a list of zip filenames in the pool, newest first."""
    try:
        entries = os.listdir(pool_dir)
    except OSError:
        return []
    zips = [e for e in entries if e.endswith('.zip')]
    zips.sort(
        key=lambda x: os.path.getmtime(os.path.join(pool_dir, x)),
        reverse=True,
    )
    return zips


def _get_plugin_id_from_zip(filename):
    """Extract the plugin ID from a zip filename like SlimPing-0.2.0071-dev.zip."""
    m = re.match(r'^(.+)-(\d+\.\d+\.\d+.*?)\.zip$', filename)
    return m.group(1) if m else None


def clean_pool(pool_dir, keep):
    """Remove old zips from the pool, keeping the last `keep` per plugin.

    Returns a list of removed filenames.
    """
    if not keep or keep <= 0:
        return []

    try:
        entries = os.listdir(pool_dir)
    except OSError:
        return []

    by_plugin = {}
    for entry in entries:
        if not entry.endswith('.zip'):
            continue
        pid = _get_plugin_id_from_zip(entry)
        if pid is None:
            continue
        by_plugin.setdefault(pid, []).append(entry)

    removed = []
    for pid, zips in by_plugin.items():
        zips.sort(
            key=lambda x: os.path.getmtime(os.path.join(pool_dir, x)),
            reverse=True,
        )
        for old in zips[keep:]:
            try:
                os.remove(os.path.join(pool_dir, old))
                removed.append(old)
            except OSError:
                pass

    return removed


def auto_clean_pool(config, pool_dir):
    """Run clean_pool using pool.keep from config, falling back to defaults.keep.

    If both are 0 or missing, does nothing. Returns removed filenames.
    """
    pool_cfg = config.get('pool', {})
    keep = pool_cfg.get('keep') or config.get('defaults', {}).get('keep', 10)
    if keep and keep > 0:
        return clean_pool(pool_dir, keep)
    return []
