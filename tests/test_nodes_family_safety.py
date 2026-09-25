"""Aile Ortak Menü Güvenlik ve Onarım Testleri (Madde 2).

Doğrulanan Alanlar:
1. İki kişilik aile (Diyabetli + Çölyak) ortak kısıtlarının birleştirilmesi.
2. Üretilen menünün deterministik kontrolü ve onarım döngüsü (max 2).
3. Onarım döngüsü tükendiğinde 422 fail-closed fırlatılması.
4. Yalnızca metin özeti verildiğinde de deterministik kısıtların yakalanması.
5. Üç kişilik ailede çoklu kısıtların (Diyabet + Çölyak + Fıstık alerjisi) birleştirilmesi.
"""

from types import SimpleNamespace
from unittest.mock import patch
import pytest
from fastapi import HTTPException

from src.nodes import aile_ortak_menu_olustur


class TestAileOrtakMenuSafety:
    """Aile ortak menü fonksiyonunun deterministik kural ve onarım testleri."""

    @patch("src.nodes.invoke_with_model_fallback")
    def test_diyabet_ve_colyakli_aile_icin_guvenli_menu_basarili(self, mock_invoke) -> None:
        """Diyabet ve Çölyak hastası iki birey için güvenli menü üretimi."""
        safe_menu_text = (
            "### Ortak Aile Menüsü\n"
            "1. Zeytinyağlı Taze Fasulye - Şekersiz ve glutensizdir.\n"
            "2. Izgara Somon ve Buharda Brokoli - Rafine şekersiz ve glutensizdir.\n"
            "3. Mercimek Çorbası (Unsuz) - Glutensiz ve düşük glisemik indeksli.\n"
            "4. Fırında Tavuk ve Mevsim Salatası - Şeker ve gluten içermez.\n"
            "5. Etli Kuru Fasulye - Şekersiz ve glutensiz geleneksel yemek."
        )
        mock_invoke.return_value = SimpleNamespace(content=safe_menu_text)

        family_profiles = [
            {"ad": "Ahmet", "hastaliklar": ["Diyabet"], "alerjiler": []},
            {"ad": "Ayşe", "hastaliklar": ["Çölyak"], "alerjiler": ["Gluten"]},
        ]
        profil_ozeti = "1. Ahmet: Diyabet hastası\n2. Ayşe: Çölyak hastası, Gluten alerjisi"

        sonuc = aile_ortak_menu_olustur(profil_ozeti, family_profiles=family_profiles)

        assert mock_invoke.call_count == 1
        assert "Zeytinyağlı Taze Fasulye" in sonuc
        assert "Izgara Somon" in sonuc

    @patch("src.nodes.invoke_with_model_fallback")
    def test_ihlal_durumunda_onarima_girer_ve_duzelince_basarili_doner(self, mock_invoke) -> None:
        """İlk denemede yasaklı malzeme üreten modelin onarımla düzeltilmesi."""
        # 1. deneme: Yasaklı malzeme (buğday unu / şeker) içeriyor
        unsafe_draft = (
            "1. Şekerli Baklava ve Buğday Ekmeği\n"
            "2. Izgara Tavuk"
        )
        # 2. deneme (onarım sonrası): Güvenli menü
        safe_repair = (
            "1. Zeytinyağlı Enginar\n"
            "2. Izgara Tavuk ve Mevsim Salatası\n"
            "3. Fırın Somon\n"
            "4. Yeşil Mercimek Yemeği\n"
            "5. Etli Biber Dolması (Karabuğdaylı)"
        )
        mock_invoke.side_effect = [
            SimpleNamespace(content=unsafe_draft),
            SimpleNamespace(content=safe_repair),
        ]

        family_profiles = [
            {"ad": "Ahmet", "hastaliklar": ["Diyabet"], "alerjiler": []},
            {"ad": "Ayşe", "hastaliklar": ["Çölyak"], "alerjiler": ["Gluten"]},
        ]
        profil_ozeti = "Ahmet: Diyabet, Ayşe: Çölyak"

        sonuc = aile_ortak_menu_olustur(profil_ozeti, family_profiles=family_profiles)

        # İki çağrı yapılmış olmalı (1 ilk + 1 onarım)
        assert mock_invoke.call_count == 2
        assert "Zeytinyağlı Enginar" in sonuc
        # Onarım promptunda yasaklı maddelere dair uyarı bulunmalı
        onarım_prompt = mock_invoke.call_args_list[1][0][0]
        assert "KRİTİK GÜVENLİK DÜZELTME TALİMATI" in onarım_prompt

    @patch("src.nodes.invoke_with_model_fallback")
    def test_onarima_ragmen_guvensiz_kalirsa_422_fail_closed(self, mock_invoke) -> None:
        """Model onarım denemelerine rağmen sürekli yasaklı malzeme üretirse 422 fırlatılmalı."""
        unsafe_draft = "1. Şekerli irmik tatlısı ve buğday böreği"
        # 1 ilk deneme + 2 onarım denemesi = toplam 3 çağrı, hepsi güvensiz
        mock_invoke.side_effect = [
            SimpleNamespace(content=unsafe_draft),
            SimpleNamespace(content=unsafe_draft),
            SimpleNamespace(content=unsafe_draft),
        ]

        family_profiles = [
            {"ad": "Ahmet", "hastaliklar": ["Diyabet"], "alerjiler": []},
            {"ad": "Ayşe", "hastaliklar": ["Çölyak"], "alerjiler": ["Gluten"]},
        ]
        profil_ozeti = "Ahmet: Diyabet, Ayşe: Çölyak"

        with pytest.raises(HTTPException) as exc_info:
            aile_ortak_menu_olustur(profil_ozeti, family_profiles=family_profiles)

        assert exc_info.value.status_code == 422
        assert "güvenli bir ortak menü oluşturulamadı" in exc_info.value.detail
        assert mock_invoke.call_count == 3

    @patch("src.nodes.invoke_with_model_fallback")
    def test_metin_ozeti_uzerinden_otomatik_kisit_yakalama(self, mock_invoke) -> None:
        """family_profiles verilmediğinde metin üzerinden kısıtların yakalanması."""
        unsafe_draft = "1. Peynirli buğday böreği ve sütlü tatlı"
        safe_repair = "1. Fırın Somon ve Zeytinyağlı Enginar"
        mock_invoke.side_effect = [
            SimpleNamespace(content=unsafe_draft),
            SimpleNamespace(content=safe_repair),
        ]

        profil_ozeti = "Ahmet Bey Çölyak hastası ve Ayşe Hanım Süt alerjisi var"
        sonuc = aile_ortak_menu_olustur(profil_ozeti)

        assert mock_invoke.call_count == 2
        assert "Zeytinyağlı Enginar" in sonuc

    @patch("src.nodes.invoke_with_model_fallback")
    def test_uc_kisilik_aile_coklu_kisit_birlestirme(self, mock_invoke) -> None:
        """3 kişilik ailede (Diyabet + Çölyak + Fıstık) ortak güvenli menü kontrolü."""
        unsafe_draft = "1. Fıstık ezmeli buğday pankeki ve şekerli çay"
        safe_repair = "1. Fırında Levrek, Haşlanmış Patates ve Mevsim Salatası"
        mock_invoke.side_effect = [
            SimpleNamespace(content=unsafe_draft),
            SimpleNamespace(content=safe_repair),
        ]

        family_profiles = [
            {"ad": "Ahmet", "hastaliklar": ["Diyabet"], "alerjiler": []},
            {"ad": "Ayşe", "hastaliklar": ["Çölyak"], "alerjiler": ["Gluten"]},
            {"ad": "Mehmet", "hastaliklar": [], "alerjiler": ["Fıstık"]},
        ]
        profil_ozeti = "Ahmet: Diyabet, Ayşe: Çölyak, Mehmet: Fıstık alerjisi"

        sonuc = aile_ortak_menu_olustur(profil_ozeti, family_profiles=family_profiles)

        assert mock_invoke.call_count == 2
        assert "Fırında Levrek" in sonuc

    @patch("src.nodes.invoke_with_model_fallback")
    def test_karisik_alerji_degerinde_cozulemeyen_parca_menuyu_bloke_eder(self, mock_invoke) -> None:
        """"susam, fındık": denetim yalnız çözülen terimleri değil, üyenin yazdığı alerjiyi de görür (T1-c)."""
        mock_invoke.return_value = SimpleNamespace(content="1. Susamlı kraker ve mevsim salatası")
        family_profiles = [{"ad": "Mehmet", "hastaliklar": [], "alerjiler": ["susam, fındık"]}]

        with pytest.raises(HTTPException) as exc_info:
            aile_ortak_menu_olustur("Mehmet: susam, fındık alerjisi", family_profiles=family_profiles)

        assert exc_info.value.status_code == 422
