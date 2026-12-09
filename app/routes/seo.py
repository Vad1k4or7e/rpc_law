"""Crawler discovery for public, indexable pages only."""
from xml.etree.ElementTree import Element, SubElement, tostring

from flask import Blueprint, Response, current_app, request, url_for

bp = Blueprint('seo', __name__)


def site_url():
    return current_app.config['SITE_URL'] or request.url_root.rstrip('/')


@bp.get('/robots.txt')
def robots():
    if current_app.config['DEV']:
        body = 'User-agent: *\nDisallow: /\n'
    else:
        body = ('User-agent: *\nAllow: /\nDisallow: /admin\nDisallow: /api/\n'
                'Disallow: /contact\nDisallow: /theme\nDisallow: /.well-known/\n'
                f'\nSitemap: {site_url()}/sitemap.xml\n')
    return Response(body, mimetype='text/plain')


@bp.get('/sitemap.xml')
def sitemap():
    namespace = 'http://www.sitemaps.org/schemas/sitemap/0.9'
    root = Element('urlset', xmlns=namespace)
    for endpoint in ('main.index', 'main.privacy'):
        entry = SubElement(root, 'url')
        SubElement(entry, 'loc').text = site_url() + url_for(endpoint)
    return Response(tostring(root, encoding='utf-8', xml_declaration=True),
                    mimetype='application/xml')
