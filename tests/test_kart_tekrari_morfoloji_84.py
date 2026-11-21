"""Görev 84 A1-4: aynı besinin yalın ve çekimli biçimleri (kuzu ciğer / kuzu ciğeri, ekmek / ekmeği) TEK karttır.

Kök neden: `chat_guvenlik._uygunluk_kartlari` tekilleştirmeyi `normalize_catalog_text` tam eşitliğiyle yapıyordu; iyelik eki ve
ünsüz yumuşaması (k→ğ) eşleşmiyordu. Çözüm: Türkçe biçimbilim motoru (`turkce_eslestirici`), kelime listesi yok."""
from __future__ import annotations

from src.chat_guvenlik import _tekillestir
from src.quality.besin_karari import DIKKAT, KACIN, KararKarti


def _k(ad, karar=KACIN, **kw):
    return KararKarti(yemek=ad, karar=karar, **kw)


def test_ciger_yalin_ve_iyelik_tek_kart():
    sonuc = _tekillestir([_k("kuzu ciğer"), _k("kuzu ciğeri")])
    assert len(sonuc) == 1


def test_ekmek_yumusama_her_iki_sirada_tek_kart():
    assert len(_tekillestir([_k("tam buğday ekmek"), _k("tam buğday ekmeği")])) == 1
    assert len(_tekillestir([_k("tam buğday ekmeği"), _k("tam buğday ekmek")])) == 1


def test_ayni_besinde_siki_karar_kalir():
    sonuc = _tekillestir([_k("kuzu ciğer", DIKKAT), _k("kuzu ciğeri", KACIN)])
    assert [k.karar for k in sonuc] == [KACIN]
    sonuc = _tekillestir([_k("kuzu ciğeri", KACIN), _k("kuzu ciğer", DIKKAT)])
    assert [k.karar for k in sonuc] == [KACIN]


def test_atilan_kartin_ilac_dipnotu_kaybolmaz():
    sonuc = _tekillestir([_k("kahve", DIKKAT, ilac_dipnotlari=("not A",)), _k("kahveyi", KACIN, ilac_dipnotlari=("not B",))])
    assert len(sonuc) == 1 and set(sonuc[0].ilac_dipnotlari) == {"not A", "not B"}


def test_farkli_besinler_birlesmez():
    assert len(_tekillestir([_k("ekmek"), _k("ekmek kadayıfı")])) == 2
    assert len(_tekillestir([_k("süt"), _k("sütlaç")])) == 2
    assert len(_tekillestir([_k("kuzu ciğer"), _k("tavuk ciğeri")])) == 2
