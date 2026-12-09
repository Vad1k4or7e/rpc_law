"""Independent, retryable delivery channels; the database remains the source of truth."""
import asyncio
import smtplib
import ssl
from email.message import EmailMessage

from aiogram import Bot
from flask import current_app
from .models import db
from .submission import SIGNAL_LABELS


async def send_telegram(config, text):
    async with Bot(token=config['TELEGRAM_BOT_TOKEN']).context() as bot:
        # Telegram limits text to 4096 characters. Send the full enquiry in chunks.
        for offset in range(0, len(text), 4000):
            await bot.send_message(config['TELEGRAM_ADMIN_CHAT_ID'], text[offset:offset + 4000],
                                   parse_mode=None, request_timeout=15)


def _message_text(enquiry):
    text = (f'Новое обращение №{enquiry.id} [{enquiry.app_id}]\n'
            f'Имя: {enquiry.name}\nКомпания: {enquiry.company}\n'
            f'Телефон: {enquiry.phone}\nТема: {enquiry.topic}\n\n{enquiry.message}')
    if enquiry.submission:
        info = enquiry.submission.data
        location = info['location']
        place = ', '.join(location.get(key, '') for key in ('country', 'region', 'city') if location.get(key))
        signals = ', '.join(SIGNAL_LABELS.get(flag, flag) for flag in info['spam_signals'])
        text += (f'\n\nIP: {info["ip"]}\nМестоположение по IP (приблизительно): {place or "не определено"}'
                 f'\nСигналы спама: {signals or "не обнаружены"}\nTurnstile: {info["turnstile"]}')
    return text


def _settings(developer):
    config = current_app.config
    if developer:
        # Never fall back to owner credentials in DEV mode.
        user = config['DEV_TEST_SMTP_USER']
        return dict(TELEGRAM_BOT_TOKEN=config['TEST_BOT_TOKEN'],
                    TELEGRAM_ADMIN_CHAT_ID=config['TEST_CHAT_ID'] or config['TEST_CHAT_I'],
                    SMTP_USERNAME=user, SMTP_PASSWORD=config['DEV_TEST__SMPT_KEY'],
                    ADMIN_EMAIL=config['DEV_TEST_MAIL_TO'], MAIL_FROM=user,
                    SMTP_HOST=config['SMTP_HOST'], SMTP_PORT=config['SMTP_PORT'])
    user = config['YANDEX_SMTP_USER'] or config['SMTP_USERNAME']
    return dict(TELEGRAM_BOT_TOKEN=config['BOT_TOKEN'] or config['TELEGRAM_BOT_TOKEN'],
                TELEGRAM_ADMIN_CHAT_ID=config['CHAT_ID'] or config['TELEGRAM_ADMIN_CHAT_ID'],
                SMTP_USERNAME=user, SMTP_PASSWORD=config['YANDEX_SMTP_KEY'] or config['SMTP_PASSWORD'],
                ADMIN_EMAIL=config['YANDEX_MAIL_TO'] or config['ADMIN_EMAIL'],
                MAIL_FROM=user if config['YANDEX_SMTP_USER'] else config['MAIL_FROM'] or user,
                SMTP_HOST=config['SMTP_HOST'], SMTP_PORT=config['SMTP_PORT'])


def send_email(config, enquiry, text, developer=False):
    mail = EmailMessage()
    mail['Subject'] = ('[DEV] ' if developer else '') + f'Новое обращение №{enquiry.id}'
    mail['From'] = config['MAIL_FROM']
    mail['To'] = config['ADMIN_EMAIL']
    mail.set_content(text)
    with smtplib.SMTP_SSL(config['SMTP_HOST'], config['SMTP_PORT'],
                          context=ssl.create_default_context(), timeout=15) as smtp:
        smtp.login(config['SMTP_USERNAME'], config['SMTP_PASSWORD'])
        refused = smtp.send_message(mail)
        if refused:
            raise smtplib.SMTPRecipientsRefused(refused)


def _send_message(enquiry, developer):
    config = _settings(developer)
    text = ('[DEV]\n' if developer else '') + _message_text(enquiry)
    enquiry_id = enquiry.id
    results = {}
    channels = (
        ('telegram', 'telegram_sent', ('TELEGRAM_BOT_TOKEN', 'TELEGRAM_ADMIN_CHAT_ID')),
        ('email', 'email_sent', ('SMTP_USERNAME', 'SMTP_PASSWORD', 'ADMIN_EMAIL')),
    )
    for channel, sent_field, required in channels:
        if getattr(enquiry, sent_field):
            results[channel] = {'status': 'sent'}
            continue
        if not all(config[key] for key in required):
            results[channel] = {'status': 'error', 'error': 'not_configured'}
            continue
        try:
            if channel == 'telegram':
                asyncio.run(send_telegram(config, text))
            else:
                send_email(config, enquiry, text, developer)
            setattr(enquiry, sent_field, True)
            db.session.commit()
            results[channel] = {'status': 'sent'}
        except Exception as error:
            db.session.rollback()
            code = 'authentication_failed' if isinstance(error, smtplib.SMTPAuthenticationError) else 'delivery_failed'
            results[channel] = {'status': 'error', 'error': code}
            # Keep credentials, provider responses and visitor data out of public errors.
            current_app.logger.warning('%s notification failed for enquiry %s (%s)',
                                       channel, enquiry_id, type(error).__name__)
    return results


def send_developer_message(enquiry):
    return _send_message(enquiry, developer=True)


def send_owner_message(enquiry):
    return _send_message(enquiry, developer=False)


def deliver(enquiry):
    # Retries keep the original destination even if DEV changes later.
    info = enquiry.submission.data if enquiry.submission else {}
    target = info.get('notification_target', 'developer' if current_app.config['DEV'] else 'owner')
    return send_developer_message(enquiry) if target == 'developer' else send_owner_message(enquiry)
