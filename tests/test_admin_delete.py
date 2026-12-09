from app.models import db, Enquiry, EnquirySubmission


def test_delete_requires_login_confirmation_and_removes_context(app):
    client = app.test_client()
    client.post('/contact', data=dict(name='Test', phone='1234567890', consent='yes'))
    row = db.session.scalar(db.select(Enquiry))
    message_id = row.id
    path = f'/admin/messages/{message_id}/delete'
    assert client.get(path).status_code == 405
    assert client.post(path, data={'confirm': 'yes'}).status_code == 302
    client.post('/admin/login', data=dict(username='admin', password='test-password'))
    assert path in client.get('/admin').get_data(as_text=True)
    assert client.get(path).status_code == 405
    assert db.session.get(Enquiry, message_id) is not None
    assert client.post(path).status_code == 400
    app.config['WTF_CSRF_ENABLED'] = True
    assert client.post(path, data={'confirm': 'yes'}).status_code == 400
    import re
    page = client.get('/admin').get_data(as_text=True)
    token = re.search(r'name="csrf_token" value="([^"]+)"', page).group(1)
    assert client.post(path, data={'confirm': 'yes', 'csrf_token': token}).json == {'ok': True}
    assert db.session.get(Enquiry, message_id) is None
    assert db.session.get(EnquirySubmission, message_id) is None
    assert client.get(path).status_code == 405


def test_delete_cannot_access_another_application(app):
    client = app.test_client()
    client.post('/contact', data=dict(name='Test', phone='1234567890', consent='yes'))
    row = db.session.scalar(db.select(Enquiry))
    row.app_id = 'another-application'
    db.session.commit()
    client.post('/admin/login', data=dict(username='admin', password='test-password'))
    path = f'/admin/messages/{row.id}/delete'
    assert client.get(path).status_code == 405
    assert client.post(path, data={'confirm': 'yes'}).status_code == 404
    assert db.session.get(Enquiry, row.id) is not None


def test_ajax_delete_and_inbox_pagination(app):
    from datetime import datetime, timezone
    for number in range(11):
        db.session.add(Enquiry(app_id=app.config['APP_ID'], name=f'Sender {number}',
                               phone='1234567890', consent_at=datetime.now(timezone.utc)))
    db.session.commit()
    client = app.test_client()
    client.post('/admin/login', data=dict(username='admin', password='test-password'))
    page = client.get('/admin').get_data(as_text=True)
    assert page.count('class="enquiry-card"') == 10
    assert 'class="inbox-pagination"' in page
    assert 'id="delete-dialog"' in page
    assert 'data-delete-url=' in page
    page_two = client.get('/admin?page=2').get_data(as_text=True)
    assert page_two.count('class="enquiry-card"') == 1
    row = db.session.scalar(db.select(Enquiry).order_by(Enquiry.id))
    response = client.post(f'/admin/messages/{row.id}/delete', data={'confirm': 'yes'},
                           headers={'Accept': 'application/json'})
    assert response.status_code == 200
    assert response.json == {'ok': True}
    assert 'Location' not in response.headers
    page = client.get('/admin').get_data(as_text=True)
    assert page.count('class="enquiry-card"') == 10
    assert 'class="inbox-pagination"' not in page
