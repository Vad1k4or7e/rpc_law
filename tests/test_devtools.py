from pathlib import Path
from uuid import UUID

import pytest

from app import create_app


@pytest.mark.parametrize('dev', [False, True])
def test_workspace_discovery(app, dev):
    configured = create_app(dict(app.config, DEV=dev, DEBUG=False))
    client = configured.test_client()
    path = '/.well-known/appspecific/com.chrome.devtools.json'
    response = client.get(path)
    if not dev:
        assert response.status_code == 404
        assert configured.root_path not in response.get_data(as_text=True)
        return
    assert response.status_code == 200 and response.is_json
    workspace = response.json['workspace']
    assert workspace['root'] == str(Path(configured.root_path).parent.resolve())
    assert UUID(workspace['uuid']).version == 4
    assert client.get(path).json == response.json
    assert response.headers['Cache-Control'] == 'no-store'


def test_windows_chrome_with_wsl_root(app):
    configured = create_app(dict(app.config, DEV=True, DEBUG=False))
    configured.root_path = '/mnt/c/Users/developer/project/app'
    response = configured.test_client().get(
        '/.well-known/appspecific/com.chrome.devtools.json',
        headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/140'})
    # This path conversion applies on WSL/Linux, where /mnt/c is absolute.
    if Path('/mnt/c').is_absolute() and str(Path('/mnt/c').resolve()).startswith('/mnt/'):
        assert response.json['workspace']['root'] == r'C:\Users\developer\project'
