"""Tur bağlamı: kimlik/hedef/profil/DB sunucudan gelir, modelden ASLA gelmez (araç şemalarında bu alanlar yoktur)."""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field

from src.budget import baglam as butce_baglam
from src.budget.servis import Baglam


@dataclass
class TurBaglami:
    kimlik: str  # telefon/e-posta (get_current_user)
    account_id: str
    snapshot: object  # ResolvedProfileSnapshot (hedef kişi çözülmüş)
    db: sqlite3.Connection
    ilaclar: list[str] | None = None  # profil + mesajda anılan ilaçlar (v1 ile aynı birleştirme); None → profil ilaçları
    _butce: Baglam | None = field(default=None, repr=False)

    def butce(self) -> Baglam:
        """Bütçe bağlamı (tembel): aile/çoklu hedefte `HTTPException(422)` fırlatır; `araclar.calistir` bunu koda çevirir."""
        if self._butce is None:
            self._butce = butce_baglam.kur(self.kimlik, self.account_id, self.snapshot.target_key, self.db)
        return self._butce
