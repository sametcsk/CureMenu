"""Restoran Menü Analiz Ajanı Güvenlik ve İkinci Kontrol Kalkanı Testleri (Madde 3).

Doğrulanan Alanlar:
1. İlk analiz güvenli olduğunda ve ikinci kontrolden geçtiğinde doğrudan dönmesi.
2. Müfettişin corrected_analysis çıktısının temiz olduğunda ikinci kontrolden geçip dönmesi.
3. Müfettişin corrected_analysis çıktısında hâlâ kural ihlali (alerjen/yasaklı madde) olduğunda
   yakalanması ve doğrudan kullanıcıya dönülmeyip doktora yönlendirilmesi.
4. Doktor düzeltmesinin (prompt_3) güvenli olduğunda ikinci kontrolden geçip dönmesi.
5. Doktor düzeltmesi de güvensiz kaldığında ikinci kontrolde yakalanıp güvenli fallback uyarısı dönmesi.
6. Müfettiş is_safe=True dese bile ilk analizde deterministik kural ihlali varsa yakalanması.
"""

import json
from types import SimpleNamespace
from unittest.mock import patch
import pytest

from src.menu_agent import menu_danismani

# Profil özeti metninin yapılandırılmış karşılıkları (deterministik kalkanın girdisi).
COLYAK = SimpleNamespace(
    diseases=("Çölyak",), allergies=("Gluten",), medications=(),
    profile_summary="Ahmet: Çölyak hastası, Gluten alerjisi",
)
YER_FISTIGI = SimpleNamespace(
    diseases=(), allergies=("Yer fıstığı",), medications=(),
    profile_summary="Ayşe: Yer fıstığı alerjisi",
)


class TestMenuAgentSecurity:
    """Restoran menü analizi çok aşamalı güvenlik ve ikinci kontrol testleri."""

    @patch("src.menu_agent.invoke_with_model_fallback")
    def test_guvenli_ilk_analiz_mufettis_ve_ikinci_kontrolden_gecer(self, mock_invoke) -> None:
        """Güvenli ilk analiz müfettiş onayından ve ikinci deterministik kontrolden geçip döner."""
        dietitian_output = (
            "### 🟢 Sizin İçin Güvenli\n"
            "- Izgara Somon: Glutensiz ve şekersizdir.\n"
            "- Zeytinyağlı Enginar: Sebze ağırlıklı ve güvenlidir.\n\n"
            "### 🔴 Profilinizle Uyuşmayan Seçenekler\n"
            "- Fıstıklı Baklava: Şeker ve gluten içerir."
        )
        inspector_output = json.dumps({
            "is_safe": True,
            "issues": [],
            "corrected_analysis": "",
        })
        mock_invoke.side_effect = [
            SimpleNamespace(content=dietitian_output),
            SimpleNamespace(content=inspector_output),
        ]

        profil = "Ahmet: Çölyak hastası, Gluten alerjisi"
        menu = "Izgara Somon, Zeytinyağlı Enginar, Fıstıklı Baklava"

        sonuc = menu_danismani(menu, profil, COLYAK)

        assert "Izgara Somon" in sonuc
        assert mock_invoke.call_count == 2

    @patch("src.menu_agent.invoke_with_model_fallback")
    def test_mufettis_temiz_duzeltme_verirse_ikinci_kontrolden_gecip_doner(self, mock_invoke) -> None:
        """Müfettişin corrected_analysis çıktısı temizse ikinci kontrolden geçip kullanıcıya döner."""
        dietitian_output = (
            "### 🟢 Sizin İçin Güvenli\n"
            "- Buğday Ekmeği: Hafif bir tercihtir.\n"
            "### 🔴 Profilinizle Uyuşmayan Seçenekler\n"
            "- Izgara Tavuk"
        )
        clean_correction = (
            "### 🟢 Sizin İçin Güvenli\n"
            "- Izgara Tavuk: Glutensiz ve protein kaynağıdır.\n\n"
            "### 🔴 Profilinizle Uyuşmayan Seçenekler\n"
            "- Buğday Ekmeği: Gluten içerir, çölyak için risklidir."
        )
        inspector_output = json.dumps({
            "is_safe": False,
            "issues": ["Buğday ekmeği çölyak hastasına önerilmiş"],
            "corrected_analysis": clean_correction,
        })
        mock_invoke.side_effect = [
            SimpleNamespace(content=dietitian_output),
            SimpleNamespace(content=inspector_output),
        ]

        profil = "Ahmet: Çölyak hastası, Gluten alerjisi"
        menu = "Buğday Ekmeği, Izgara Tavuk"

        sonuc = menu_danismani(menu, profil, COLYAK)

        assert "Izgara Tavuk" in sonuc
        assert "Buğday Ekmeği" in sonuc
        assert mock_invoke.call_count == 2

    @patch("src.menu_agent.invoke_with_model_fallback")
    def test_mufettis_duzeltmesinde_ihlal_varsa_doktora_yonlendirir(self, mock_invoke) -> None:
        """Müfettişin corrected_analysis'ı hâlâ alerjen içeriyorsa doğrudan dönülmez, doktora gider."""
        dietitian_output = (
            "### 🟢 Sizin İçin Güvenli\n"
            "- Fıstıklı Revani: Tatlıdır."
        )
        # Müfettiş düzelttim diyor ama yeşil kategoriye yine yer fıstıklı tatlı koyuyor (Kaçış Yolu A)
        unsafe_inspector_correction = (
            "### 🟢 Sizin İçin Güvenli\n"
            "- Yer Fıstıklı Kurabiye: Yer fıstığı ezmeli taze kurabiye güvenlidir.\n\n"
            "### 🔴 Profilinizle Uyuşmayan Seçenekler\n"
            "- Cevizli Kek: Ceviz içerir."
        )
        inspector_output = json.dumps({
            "is_safe": False,
            "issues": ["Revani uygun değil"],
            "corrected_analysis": unsafe_inspector_correction,
        })
        # 3. Adım: Doktor güvenli düzeltme yapıyor
        safe_doctor_output = (
            "### 🟢 Sizin İçin Güvenli\n"
            "- Meyve Tabağı: Fıstık içermez, güvenlidir.\n\n"
            "### 🔴 Profilinizle Uyuşmayan Seçenekler\n"
            "- Yer Fıstıklı Kurabiye: Yer fıstığı alerjisi için tehlikelidir."
        )

        mock_invoke.side_effect = [
            SimpleNamespace(content=dietitian_output),
            SimpleNamespace(content=inspector_output),
            SimpleNamespace(content=safe_doctor_output),
        ]

        profil = "Ayşe: Yer fıstığı alerjisi var"
        menu = "Yer Fıstıklı Revani, Yer Fıstıklı Kurabiye, Meyve Tabağı"

        sonuc = menu_danismani(menu, profil, YER_FISTIGI)

        # 3 çağrı yapılmış olmalı (müfettişin güvensiz düzeltmesi reddedildi ve doktora gidildi)
        assert mock_invoke.call_count == 3
        assert "Meyve Tabağı" in sonuc

    @patch("src.menu_agent.invoke_with_model_fallback")
    def test_doktor_duzeltmesi_de_guvensiz_kalirsa_guvenli_fallback_doner(self, mock_invoke) -> None:
        """Doktor çıktısı da kural ihlali içeriyorsa güvensiz metin sızdırılmaz, güvenli uyarı döner."""
        dietitian_output = "### 🟢 Sizin İçin Güvenli\n- Yer Fıstığı Ezmesi"
        inspector_output = json.dumps({"is_safe": False, "issues": ["Yer fıstığı var"], "corrected_analysis": ""})
        unsafe_doctor_output = (
            "### 🟢 Sizin İçin Güvenli\n"
            "- Kavrulmuş Yer Fıstığı: Az miktarda tüketilebilir."
        )

        mock_invoke.side_effect = [
            SimpleNamespace(content=dietitian_output),
            SimpleNamespace(content=inspector_output),
            SimpleNamespace(content=unsafe_doctor_output),
        ]

        profil = "Ayşe: Yer fıstığı alerjisi"
        menu = "Yer Fıstığı Ezmesi, Kavrulmuş Yer Fıstığı"

        sonuc = menu_danismani(menu, profil, YER_FISTIGI)

        assert mock_invoke.call_count == 3
        # Güvensiz yemek önerisi dönmemeli, güvenlik uyarısı ve teyit uyarısı dönmeli
        assert "Kavrulmuş Yer Fıstığı: Az miktarda tüketilebilir" not in sonuc
        assert "Menü Güvenlik Uyarısı" in sonuc or "Risk" in sonuc

    @patch("src.menu_agent.invoke_with_model_fallback")
    def test_mufettis_hatali_onaylasa_bile_deterministik_ihlalde_doktora_gider(self, mock_invoke) -> None:
        """Müfettiş is_safe=True dese bile yeşil alanda yasaklı madde varsa deterministik yakalanır."""
        # Diyetisyen fıstık öneriyor
        dietitian_output = (
            "### 🟢 Sizin İçin Güvenli\n"
            "- Yer Fıstıklı Baklava: Enerji verir."
        )
        # Müfettiş yanılıp is_safe: true dönüyor
        inspector_output = json.dumps({"is_safe": True, "issues": [], "corrected_analysis": ""})
        # Deterministik kalkan yakalayıp doktora yönlendiriyor
        safe_doctor_output = (
            "### 🟢 Sizin İçin Güvenli\n"
            "- Fırın Elma Tatlısı: Fıstıksız ve güvenlidir.\n\n"
            "### 🔴 Profilinizle Uyuşmayan Seçenekler\n"
            "- Yer Fıstıklı Baklava: Yer fıstığı alerjisi riski."
        )

        mock_invoke.side_effect = [
            SimpleNamespace(content=dietitian_output),
            SimpleNamespace(content=inspector_output),
            SimpleNamespace(content=safe_doctor_output),
        ]

        profil = "Ayşe: Yer fıstığı alerjisi"
        menu = "Yer Fıstıklı Baklava, Fırın Elma Tatlısı"

        sonuc = menu_danismani(menu, profil, YER_FISTIGI)

        assert mock_invoke.call_count == 3
        assert "Fırın Elma Tatlısı" in sonuc
