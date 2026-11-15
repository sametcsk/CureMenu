"""Tur bağlamı: kimlik/hedef/profil/DB sunucudan gelir, modelden ASLA gelmez (araç şemalarında bu alanlar yoktur)."""
from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass, field

from src.budget import baglam as butce_baglam
from src.budget.servis import Baglam
from src.database import etkilesim_logla, loglari_getir_db
from src.logger import get_logger
from src.profile_context import NETLESTIRME_SECENEKLERI, history_matches_snapshot, konusma_curebot_loglari, onceki_curebot_hedefi

logger = get_logger(__name__)

GECMIS_TUR_SAYISI = 6  # modele giden son tur sayısı (v1 `son_loglar` ile aynı kaynak: interaction_logs, yazılırken maskeli)


@dataclass
class TurBaglami:
    kimlik: str  # telefon/e-posta (get_current_user)
    account_id: str
    snapshot: object  # ResolvedProfileSnapshot (hedef kişi çözülmüş)
    db: sqlite3.Connection
    ilaclar: list[str] | None = None  # profil + mesajda anılan ilaçlar (v1 ile aynı birleştirme); None → profil ilaçları
    konusma_id: str = ""  # boşsa süreklilik/geçmiş yok (hesap geneli geçmiş v2'ye SIZMAZ)
    gecmis: list[dict] = field(default_factory=list)  # [{"role": "user"|"assistant", "content": ...}], eskiden yeniye
    _butce: Baglam | None = field(default=None, repr=False)

    def butce(self) -> Baglam:
        """Bütçe bağlamı (tembel): aile/çoklu hedefte `HTTPException(422)` fırlatır; `araclar.calistir` bunu koda çevirir."""
        if self._butce is None:
            self._butce = butce_baglam.kur(self.kimlik, self.account_id, self.snapshot.target_key, self.db)
        return self._butce


def konusma_oku(kimlik: str, konusma_id: str | None, db: sqlite3.Connection) -> tuple[str | None, list[dict]]:
    """(önceki hedef, konuşma günlükleri yeniden→eskiye). v1 ile AYNI kaynak ve aynı süzgeç (`_conversation_curebot_logs`,
    `_previous_curebot_target`); fark: konuşma kimliği yoksa hesap geneli geçmiş OKUNMAZ."""
    if not konusma_id:
        return None, []
    loglar = konusma_curebot_loglari(loglari_getir_db(kimlik, limit=50, conn=db), konusma_id)
    return onceki_curebot_hedefi(loglar), loglar


def netlestirme_kaydet(kimlik: str, konusma_id: str, mesaj: str, cevap: str, secenekler, db) -> None:
    """Görev 72 K1: v2 netleştirme turu da "bekleyen soru" olarak yazılır (v1 ile aynı metadata alanı). Hedefsiz tur;
    konuşma kimliği yoksa yazılmaz. Best-effort: günlük hatası ürün isteğini bozmaz."""
    if not konusma_id:
        return
    meta = {"conversation_id": konusma_id, "ambiguity_status": "clarification_required", "response_path": "v2:netlestirme",
            NETLESTIRME_SECENEKLERI: [cid for cid, _ in secenekler]}
    try:
        etkilesim_logla(kimlik, "", "CureBot", mesaj, cevap, json.dumps(meta, ensure_ascii=False), conn=db)
    except Exception as e:  # noqa: BLE001 — günlük best-effort
        logger.info("event=curebot_v2_tur_kayit_hatasi error_type=%s", type(e).__name__)


def gecmis_mesajlari(loglar: list[dict], snapshot, n: int = GECMIS_TUR_SAYISI) -> list[dict]:
    """Aynı hedef/profil parmak izine ait son `n` tur, eskiden yeniye. Metinler günlüğe yazılırken maskelenmiştir."""
    uygun = [l for l in loglar if history_matches_snapshot(l, snapshot)][:n]
    mesajlar: list[dict] = []
    for l in reversed(uygun):
        mesajlar += [{"role": "user", "content": str(l.get("istek") or "")}, {"role": "assistant", "content": str(l.get("cevap") or "")}]
    return mesajlar


def tur_kaydet(tb: TurBaglami, mesaj: str, cevap: str, yol: str) -> None:
    """Turu `interaction_logs`a yazar (maskeleme `etkilesim_logla` içinde). Konuşma kimliği yoksa yazılmaz. Best-effort:
    günlük hatası ürün isteğini bozmaz."""
    if not tb.konusma_id:
        return
    from src.routers.chat import _history_response_text

    try:
        meta = {**tb.snapshot.history_metadata(), "conversation_id": tb.konusma_id, "response_path": f"v2:{yol}"}
        etkilesim_logla(tb.kimlik, tb.snapshot.target_name, "CureBot", mesaj, _history_response_text(cevap),
                        json.dumps(meta, ensure_ascii=False), conn=tb.db)
    except Exception as e:  # noqa: BLE001 — günlük best-effort
        logger.info("event=curebot_v2_tur_kayit_hatasi error_type=%s", type(e).__name__)
