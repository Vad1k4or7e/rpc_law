from xml.etree import ElementTree

import pytest

from app import create_app


def test_crawler_endpoints_use_configured_origin(app):
    app.config['SITE_URL'] = 'https://legal.example'
    client = app.test_client()
    response = client.get('/robots.txt', base_url='https://untrusted.example')
    assert response.mimetype == 'text/plain'
    assert 'Disallow: /admin' in response.text
    assert 'Sitemap: https://legal.example/sitemap.xml' in response.text
    sitemap = client.get('/sitemap.xml', base_url='https://untrusted.example')
    assert sitemap.mimetype == 'application/xml'
    root = ElementTree.fromstring(sitemap.data)
    namespace = {'s': 'http://www.sitemaps.org/schemas/sitemap/0.9'}
    assert [entry.text for entry in root.findall('s:url/s:loc', namespace)] == [
        'https://legal.example/', 'https://legal.example/privacy']


def test_dev_robots_disallows_indexing(app):
    app.config['DEV'] = True
    assert app.test_client().get('/robots.txt').text == 'User-agent: *\nDisallow: /\n'


def test_local_sitemap_without_production_domain(app):
    app.config['SITE_URL'] = ''
    response = app.test_client().get('/sitemap.xml', base_url='http://localhost:5000')
    assert 'http://localhost:5000/privacy' in response.text


@pytest.mark.parametrize('origin', ['example.com', 'https://example.com/path',
                                  'https://user:password@example.com', 'https://example.com?q=1'])
def test_invalid_site_url_is_rejected(app, origin):
    with pytest.raises(ValueError, match='SITE_URL'):
        create_app(dict(app.config, SITE_URL=origin))
