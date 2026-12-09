from datetime import datetime, timezone
from .extensions import db


class Enquiry(db.Model):
    __tablename__ = 'contact_enquiries'
    id = db.Column(db.Integer, primary_key=True)
    app_id = db.Column(db.String(80), nullable=False, index=True)
    name = db.Column(db.String(120), nullable=False)
    company = db.Column(db.String(200), nullable=False, default='')
    phone = db.Column(db.String(40), nullable=False)
    topic = db.Column(db.String(200), nullable=False, default='')
    message = db.Column(db.Text, nullable=False, default='')
    consent_at = db.Column(db.DateTime(timezone=True), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False,
                           default=lambda: datetime.now(timezone.utc), index=True)
    status = db.Column(db.String(20), nullable=False, default='new')
    telegram_sent = db.Column(db.Boolean, nullable=False, default=False)
    email_sent = db.Column(db.Boolean, nullable=False, default=False)
    submission = db.relationship('EnquirySubmission', uselist=False, lazy='selectin',
                                 cascade='all, delete-orphan', back_populates='enquiry')

    def as_dict(self):
        fields = ('id', 'app_id', 'name', 'company', 'phone', 'topic', 'message',
                  'status', 'telegram_sent', 'email_sent')
        return {**{key: getattr(self, key) for key in fields},
                'submission': self.submission.data if self.submission else None,
                'created_at': self.created_at.isoformat(),
                'consent_at': self.consent_at.isoformat()}


class EnquirySubmission(db.Model):
    """Separate table so existing enquiries need no column changes."""
    __tablename__ = 'contact_enquiry_submissions'
    enquiry_id = db.Column(db.Integer, db.ForeignKey('contact_enquiries.id'), primary_key=True)
    data = db.Column(db.JSON, nullable=False)
    enquiry = db.relationship('Enquiry', back_populates='submission')
