"""Chrome's automatic workspace discovery, available only in DEV mode."""
from pathlib import Path, PureWindowsPath
import re

from flask import Blueprint, current_app, jsonify, request

bp = Blueprint('devtools', __name__)
WORKSPACE_UUID = 'cf1492e3-61e5-48bf-9f1b-51b3212b0521'


@bp.get('/.well-known/appspecific/com.chrome.devtools.json')
def workspace():
    root = str(Path(current_app.root_path).parent.resolve())
    # Windows Chrome needs the Windows path when Flask runs under WSL.
    mounted_drive = re.fullmatch(r'/mnt/([a-zA-Z])/(.+)', root)
    if mounted_drive and 'Windows' in request.user_agent.string:
        drive, relative = mounted_drive.groups()
        root = str(PureWindowsPath(drive.upper() + ':/', relative))
    response = jsonify(workspace={'root': root, 'uuid': WORKSPACE_UUID})
    response.headers['Cache-Control'] = 'no-store'
    return response
