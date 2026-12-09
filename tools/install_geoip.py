"""One-time download of the public DB-IP City Lite database."""
import gzip
from pathlib import Path
import re
import shutil
from urllib.request import urlopen
from urllib.error import HTTPError, URLError

target = Path(__file__).resolve().parents[1] / 'instance/geoip-city.mmdb'
if target.exists():
    print('Local GeoIP database already exists; kept unchanged.')
else:
    try:
        page = urlopen('https://db-ip.com/db/download/ip-to-city-lite', timeout=30).read().decode()
    except (HTTPError, URLError):
        page = ''
    urls = re.findall(r'https://download\.db-ip\.com/free/dbip-city-lite-\d{4}-\d{2}\.mmdb\.gz', page)
    # Public DB-IP Lite mirror documented by wp-statistics/DbIP-City-lite.
    url = urls[0] if urls else 'https://cdn.jsdelivr.net/npm/dbip-city-lite/dbip-city-lite.mmdb.gz'
    print('Downloading', url, flush=True)
    target.parent.mkdir(exist_ok=True)
    temporary = target.with_suffix('.mmdb.part')
    try:
        with urlopen(url, timeout=60) as source, gzip.GzipFile(fileobj=source) as archive, temporary.open('wb') as output:
            shutil.copyfileobj(archive, output, length=1024 * 1024)
        import maxminddb
        with maxminddb.open_database(str(temporary)) as reader:
            print('Verified database:', reader.metadata().database_type)
        temporary.replace(target)
        print('Installed', target, target.stat().st_size, 'bytes.')
    finally:
        temporary.unlink(missing_ok=True)
