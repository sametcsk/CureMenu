"""KVKK rıza ekranları (Görev 21c): kutular önceden işaretsiz, metinler güvenli render, eski localStorage onayı yok."""
import re
from pathlib import Path

FRONTEND = Path(__file__).resolve().parents[1] / "frontend"


def _oku(yol: str) -> str:
    return (FRONTEND / yol).read_text(encoding="utf-8")


def _kutu(html: str, kutu_id: str) -> str:
    eslesme = re.search(rf'<input[^>]*id="{kutu_id}"[^>]*>', html)
    assert eslesme, f"{kutu_id} yok"
    return eslesme.group(0)


def test_kayit_kutulari_zorunlu_ve_onceden_isaretsiz():
    html = _oku("kayit.html")
    for kutu_id in ("aydinlatmaCheck", "kosullarCheck", "yasCheck"):
        etiket = _kutu(html, kutu_id)
        assert 'type="checkbox"' in etiket and "required" in etiket and "checked" not in etiket.replace("required", "")
    assert 'href="/aydinlatma"' in html and 'href="/kullanim-kosullari"' in html
    assert "18 yaşından büyüğüm" in html


def test_eski_localstorage_onayi_kalkti():
    for dosya in [*FRONTEND.glob("*.html"), *FRONTEND.glob("*.js"), *FRONTEND.glob("modules/*.js")]:
        metin = dosya.read_text(encoding="utf-8")
        if dosya.name == "auth-manager.js":
            # çıkışta eski anahtar temizlenir ama artık yazılmaz/okunmaz
            assert "getItem('cm_disclaimer_ok')" not in metin and "setItem('cm_disclaimer_ok'" not in metin
        else:
            assert "cm_disclaimer_ok" not in metin, dosya.name
    assert "disclaimerCheck" not in _oku("kayit.html")


def test_kayit_sunucuya_riza_yazar_ve_saglik_rizasindan_once_profil_kaydetmez():
    html = _oku("kayit.html")
    assert "ConsentGate.ver(tur, 'kayit')" in html
    assert html.index("ConsentGate.ac(") < html.index("/api/profile/save")


def test_rıza_ekrani_kutulari_isaretsiz_metinler_guvenli():
    js = _oku("modules/consent-gate.js")
    assert "checked = true" not in js and "checked: true" not in js and "'checked'" not in js
    assert "kutu.checked = false" in js
    # innerHTML yalnız DOMPurify'dan geçen metinle yazılır
    for eslesme in re.finditer(r"\.innerHTML\s*=", js):
        satir = js[: eslesme.start()].count("\n")
        baglam = "\n".join(js.splitlines()[max(0, satir - 6): satir + 1])
        assert "guvenliMetin" in baglam, "sanitize edilmemiş innerHTML"
    assert "DOMPurify.sanitize" in js
    assert "showModal()" in js and "aria-labelledby" in js
    assert "KAPALI_BILGISI = 'CureBot, plan üretimi, fotoğraf ve tahlil okuma kapalı olacak.'" in js


def test_yurtdisi_kutusu_istege_bagli_digerleri_zorunlu():
    js = _oku("modules/consent-gate.js")
    assert re.search(r"yurtdisi:\s*\{\s*zorunlu:\s*false", js)
    for tur in ("aydinlatma_okundu", "kullanim_kosullari", "saglik"):
        assert re.search(rf"{tur}:\s*\{{\s*zorunlu:\s*true", js)


def test_dashboard_rıza_betikleri_ve_aile_beyani():
    html = _oku("dashboard.html")
    assert html.index("consent-gate.js") < html.index("/static/app.js")
    assert 'id="consentList"' in html and 'id="consentPanel"' in html
    assert "checked" not in _kutu(html, "m_aile_beyan")
    app = _oku("app.js")
    assert "ConsentGate.zorunluKontrol()" in app


def test_api_client_403_consent_required_ekranini_acar():
    js = _oku("modules/api-client.js")
    assert "consent_required" in js and "ConsentGate?.istendi" in js
    assert js.count("await rizaKontrol(res)") == 2  # safeFetchJson ve safeFetchStream


def test_aile_beyani_zorunlu_ve_surum_gonderilir():
    js = _oku("modules/profile-family-manager.js")
    assert "aile_beyan_surumu" in js and "m_aile_beyan" in js
    assert "18 yaşından küçükse velisi/vasisiyim" in js  # küçük yaşta beyanın veli cümlesi vurgulanır


def test_yasal_sayfa_markdowni_dompurify_ile_render_eder():
    js = _oku("modules/yasal.js")
    assert "DOMPurify.sanitize(marked.parse(" in js
    assert "textContent" in js
