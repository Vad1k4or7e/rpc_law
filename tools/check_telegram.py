import asyncio
from importlib.metadata import version
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from aiogram import Bot
from app import create_app

app = create_app({'DEV': True, 'DEBUG': False})


async def check():
    print('aiogram:', version('aiogram'), flush=True)
    token = app.config['TEST_BOT_TOKEN']
    try:
        async with Bot(token=token).context() as bot:
            await bot.get_me(request_timeout=10)
        print('Developer bot authentication and connection: OK')
    except Exception as error:
        message = str(error)
        for key, value in app.config.items():
            if isinstance(value, str) and len(value) >= 4 and any(part in key for part in ('KEY', 'TOKEN', 'USER', 'MAIL', 'CHAT')):
                message = message.replace(value, '[redacted]')
        print(type(error).__name__ + ': ' + message[:700])


asyncio.run(check())
