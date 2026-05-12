"""Deploy helpers -- rsync/scp hints and optional Netlify push."""
import os
import tempfile
import zipfile


def deploy(profile_dir, netlify=False, site_id=None, token=None):
    """Deploy a profile output directory.

    Without --netlify: prints the rsync/scp command to deploy manually.
    With --netlify: pushes the folder as a zip to the Netlify API.
    """
    if not netlify:
        print(f'Deploy folder: {profile_dir}')
        print()
        print('To deploy, copy the folder to your web server:')
        print(f'  rsync -av {profile_dir}/ user@host:/var/www/lms-plugins/')
        print()
        print('Or use --netlify to push directly to Netlify.')
        return

    if site_id is None:
        site_id = os.environ.get('NETLIFY_SITE_ID')
    if token is None:
        token = os.environ.get('NETLIFY_TOKEN')

    if not site_id or not token:
        raise RuntimeError(
            'Netlify deployment requires NETLIFY_SITE_ID and NETLIFY_TOKEN '
            'environment variables. Set them in your environment or shell profile.'
        )

    try:
        import requests
    except ImportError:
        raise RuntimeError(
            'Netlify deployment requires the requests library. '
            'Install with: pip install requests'
        )

    with tempfile.NamedTemporaryFile(suffix='.zip', delete=False) as tmp:
        deploy_zip_path = tmp.name

    try:
        with zipfile.ZipFile(deploy_zip_path, 'w', zipfile.ZIP_DEFLATED) as zf:
            for root, dirs, files in os.walk(profile_dir):
                for file in files:
                    file_path = os.path.join(root, file)
                    arcname = os.path.relpath(file_path, profile_dir)
                    zf.write(file_path, arcname)

        api_url = f'https://api.netlify.com/api/v1/sites/{site_id}/deploys'
        headers = {
            'Authorization': f'Bearer {token}',
            'Content-Type': 'application/zip',
        }

        print(f'Deploying {profile_dir} to Netlify site {site_id}...')
        try:
            with open(deploy_zip_path, 'rb') as f:
                response = requests.post(
                    api_url, headers=headers, data=f, timeout=120,
                )
        except requests.RequestException as e:
            raise RuntimeError(f'Netlify deploy failed: {e}') from e

        if response.status_code in (200, 201):
            data = response.json()
            print('Deployed successfully!')
            print(f'  URL: {data.get("ssl_url")}')
            print(f'  Deploy ID: {data.get("id")}')
        else:
            print(f'Deploy failed: HTTP {response.status_code}')
            print(response.text)
            raise RuntimeError(f'Netlify deploy returned {response.status_code}')
    finally:
        if os.path.exists(deploy_zip_path):
            os.remove(deploy_zip_path)
