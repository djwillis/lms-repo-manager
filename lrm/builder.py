"""Plugin zip building -- stage, version-inject, zip to pool."""
import os
import shutil
import tempfile
import zipfile
from lrm.xmlgen import inject_version


def build_plugin(plugin_id, version, config, pool_dir):
    """Build a versioned plugin zip and place it in the pool.

    Args:
        plugin_id: The plugin key in config['plugins'].
        version: The version string to inject.
        config: Parsed workspace config dict.
        pool_dir: Absolute path to the pool directory.

    Returns:
        Absolute path to the created zip file.

    Raises:
        ValueError: If plugin_id is not in config['plugins'].
        FileNotFoundError: If the plugin source directory does not exist.
    """
    plugins = config.get('plugins', {})
    if plugin_id not in plugins:
        raise ValueError(f"Unknown plugin: {plugin_id}")

    src_path = plugins[plugin_id]['path']
    src_folder = os.path.basename(src_path)
    if not os.path.isdir(src_path):
        raise FileNotFoundError(f"Plugin source not found: {src_path}")

    install_xml = os.path.join(src_path, 'install.xml')
    if not os.path.isfile(install_xml):
        raise FileNotFoundError(f"install.xml not found in {src_path}")

    os.makedirs(pool_dir, exist_ok=True)

    with tempfile.TemporaryDirectory() as tmp:
        staging = os.path.join(tmp, src_folder)

        shutil.copytree(
            src_path, staging,
            ignore=shutil.ignore_patterns(
                '.git', '__pycache__', '*.pyc', '.DS_Store',
            ),
        )

        inject_version(os.path.join(staging, 'install.xml'), version)

        zip_name = f'{plugin_id}-{version}.zip'
        zip_path = os.path.join(pool_dir, zip_name)

        with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zf:
            for root, dirs, files in os.walk(staging):
                dirs[:] = [d for d in dirs if d not in ('.git', '__pycache__')]
                for file in files:
                    if file.endswith('.pyc'):
                        continue
                    file_path = os.path.join(root, file)
                    rel = os.path.relpath(file_path, start=staging).replace(
                        os.sep, '/'
                    )
                    arcname = f'{src_folder}/{rel}'
                    zf.write(file_path, arcname)

        return zip_path
