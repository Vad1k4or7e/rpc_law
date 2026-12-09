from html.parser import HTMLParser

import pytest

from app.legal import LEGAL_DOCUMENT_VERSION
from app.models import db, Enquiry


class FormConsent(HTMLParser):
    def __init__(self):
        super().__init__()
        self.checkbox = None
        self.links = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'input' and attrs.get('name') == 'consent':
            self.checkbox = attrs
        if tag == 'a':
            self.links.append(attrs.get('href'))


def test_policy_and_consent_are_separate_public_documents(app):
    client = app.test_client()
    for path in ('/privacy', '/consent'):
        response = client.get(path)
        assert response.status_code == 200
        assert LEGAL_DOCUMENT_VERSION in response.text
        assert 'Cloudflare' not in response.text
        assert 'Turnstile' not in response.text
    page = FormConsent()
    page.feed(client.get('/').text)
    assert page.checkbox['type'] == 'checkbox'
    assert 'required' in page.checkbox
    assert 'checked' not in page.checkbox
    assert '/consent' in page.links
    assert '/privacy' in page.links


@pytest.mark.parametrize('consent', ['', 'no'])
def test_unaccepted_consent_saves_no_enquiry(app, consent):
    response = app.test_client().post('/contact', data={
        'name': 'Test', 'phone': '1234567890', 'consent': consent})
    assert response.status_code == 400
    assert db.session.scalar(db.select(db.func.count()).select_from(Enquiry)) == 0


def test_accepted_document_version_is_saved_privately(app):
    response = app.test_client().post('/contact', data={
        'name': 'Test', 'phone': '1234567890', 'consent': 'yes'})
    assert response.status_code == 201
    row = db.session.scalar(db.select(Enquiry))
    assert row.consent_at is not None
    assert row.submission.data['consent'] == {
        'accepted': True, 'document': '/consent',
        'version': LEGAL_DOCUMENT_VERSION, 'policy_version': LEGAL_DOCUMENT_VERSION}
    assert set(response.json) == {'message'}
