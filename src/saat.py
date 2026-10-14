"""
CureMenu — Uygulamanın tek saat kaynağı.

"Şu an" ve "bugün" yalnız buradan alınır; testler `_kaynak`ı değiştirerek saati sabitler
(tests/conftest.py → `sabit_saat`). `simdi()` her çağrıda `_kaynak`ı okur, bu yüzden
`from src.saat import bugun` ile alan modüller de sabitlenmiş saati görür.

Saat dilimi: sunucu (Render) UTC'de koşar, kullanıcı Türkiye'de (UTC+3). 00:00–03:00 arası
kayıtta `date.today()` önceki günü verirdi; gün artık `settings.APP_TZ`'ye göre hesaplanır.

NAIVE dönüş (bilinçli): DB'deki zaman damgaları tzinfo'suz ISO metinleridir ve metin olarak
karşılaştırılır (örn. öneri `bitis` > şimdi). Aware değer yazmak `+03:00` ekini getirir ve bu
karşılaştırmaları bozar; bu yüzden `simdi()` APP_TZ yerel saatini tzinfo'su kaldırılmış döndürür.
Dikkat: TZ ayarlanmamış üretimde bu modülden ÖNCE yazılmış damgalar naive UTC'dir (yerelde
yazılanlar yerel saat); eski ve yeni kayıtlar arasında en fazla 3 saatlik kayma olabilir.
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

from src.config import settings


def _utc_simdi() -> datetime:
    return datetime.now(timezone.utc)


# Testler bu kaynağı değiştirir; her zaman AWARE bir an döndürmelidir.
_kaynak = _utc_simdi


def simdi() -> datetime:
    """APP_TZ yerel saati, tzinfo'suz (naive) — DB'deki mevcut damgalarla aynı biçim."""
    return _kaynak().astimezone(ZoneInfo(settings.APP_TZ)).replace(tzinfo=None)


def bugun() -> date:
    """Kullanıcının (APP_TZ) takvim günü."""
    return simdi().date()
