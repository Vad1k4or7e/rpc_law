from configparser import ConfigParser
import runpy

import pytest

from tools.prepare_deploy import render


def test_prepare_shared_server_config(tmp_path):
    output = tmp_path / 'local'
    render('/home/webuser/websites/prc_law', 'webuser', 'webgroup', 8123, output)
    settings = runpy.run_path(str(output / 'gunicorn.conf.py'))
    assert settings['bind'] == '127.0.0.1:8123'
    assert 'proxy_pass http://127.0.0.1:8123;' in (output / 'nginx-proxy.conf').read_text()
    service = ConfigParser(interpolation=None, strict=False)
    service.read(output / 'prc_law.service')
    assert service['Service']['User'] == 'webuser'
    assert service['Service']['Group'] == 'webgroup'
    assert service['Service']['WorkingDirectory'] == '/home/webuser/websites/prc_law'
    assert service['Service']['ProtectHome'] == 'read-only'
    assert service['Service']['ReadWritePaths'] == '/home/webuser/websites/prc_law/instance'
    assert '--config /etc/prc_law/gunicorn.conf.py' in service['Service']['ExecStart']
    assert '/var/www/letsencrypt/prc_law;' in (output / 'nginx-http.conf').read_text()
    assert 'sqlite:////home/webuser/websites/prc_law/instance/enquiries.sqlite' in (
        output / 'prc_law.env.example').read_text()


def test_prepare_requires_explicit_overwrite_and_preserves_other_files(tmp_path):
    output = tmp_path / 'local'
    render('/srv/prc_law', 'deploy', 'deploy', 8123, output)
    (output / 'keep.txt').write_text('existing local data')
    with pytest.raises(ValueError, match='already exist'):
        render('/srv/prc_law', 'deploy', 'deploy', 8124, output)
    assert '8123' in (output / 'gunicorn.conf.py').read_text()
    render('/srv/prc_law', 'deploy', 'deploy', 8124, output, force=True)
    assert '8124' in (output / 'gunicorn.conf.py').read_text()
    assert (output / 'keep.txt').read_text() == 'existing local data'


@pytest.mark.parametrize('path,user,port', [
    ('relative/path', 'deploy', 8123),
    ('/home/deploy/../other', 'deploy', 8123),
    ('/home/deploy/%h', 'deploy', 8123),
    ('/srv/prc_law', 'root', 8123),
    ('/srv/prc_law', 'deploy\nUser=root', 8123),
    ('/srv/prc_law', 'deploy', 80),
])
def test_prepare_rejects_unsafe_settings_before_writing(tmp_path, path, user, port):
    output = tmp_path / 'local'
    with pytest.raises(ValueError):
        render(path, user, 'deploy', port, output)
    assert not output.exists()
