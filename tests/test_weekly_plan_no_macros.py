"""Haftalık Plan — LLM Tahmini Kalori/Makro Yasağı (Madde 0.4).

Doğrulanan Alanlar:
1. Model öğün adının yanına parantezli kcal/makro yazsa bile plan çıktısında sayı kalmaz.
2. Öğün adının kendisi (ör. "Menemen") aynen korunur; porsiyon gramajı ("30 g peynir") silinmez.
3. Sayısal enerji değeri içeren not/uyarı maddesi tamamen düşer, cümle ortasından sayı silinmez.
4. Prompt artık kalori/makro yazmayı emretmez.
5. Alternatif öğün akışı: model kalori ekleyerek kopyalasa bile "eski" eşleşmesi bozulmaz.
6. Parantezsiz kalan enerji değerleri de deterministik son taramada eleniyor.
"""

import json
import re
from types import SimpleNamespace
from unittest.mock import patch

from test_api import login_with_profile

from src.models import PlanTaslagi
from src.nodes import haftalik_plan_olustur, makro_ifadelerini_temizle

KCAL_DESENI = re.compile(r"\d+\s*kcal", re.IGNORECASE)
MAKRO_DESENI = re.compile(r"\d+\s*g\s*[PKY]\b")

MAKROLU_LLM_YANITI = json.dumps(
    {
        "days": [
            {
                "day": "Pazartesi",
                "breakfast": "Menemen (320 kcal, 15g P, 10g K, 20g Y)",
                "lunch": "Mercimek Çorbası (300 kcal, 12g P, 40g K, 8g Y)",
                "dinner": "Fırında Levrek (15g P, 10g K, 20g Y)",
                "snacks": ["Bir avuç badem (180 kcal)"],
                "notes": ["Günlük toplam yaklaşık 1800 kcal", "Bol su içmeyi unutmayın."],
                "meal_details": {
                    "breakfast": {"name": "Menemen", "ingredients": ["yumurta", "domates"]},
                    "lunch": {"name": "Mercimek Çorbası", "ingredients": ["kırmızı mercimek"]},
                    "dinner": {"name": "Fırında Levrek", "ingredients": ["levrek"]},
                },
                "snack_details": [{"name": "Badem", "ingredients": ["badem"]}],
            }
        ],
        "summary": "Dengeli bir hafta.",
        "warnings": ["Günde 1800 kalori hedefleyin.", "İlaç saatlerinizi aksatmayın."],
        "confidence": {"medical_risk": 0.1},
    },
    ensure_ascii=False,
)


PARANTEZSIZ_LLM_YANITI = json.dumps(
    {
        "days": [
            {
                "day": "Pazartesi",
                "breakfast": "Menemen 320 kcal",
                "lunch": "Mercimek Çorbası - 300 kkal",
                "dinner": "Omlet (2 yumurta, 30 g peynir)",
                "snacks": ["Bir avuç badem 180 kcal", "Yeşil elma"],
                "notes": ["Günde 2 litre su için.", "Akşam yemeği 600 kalori olmalı"],
                "meal_details": {
                    "breakfast": {"name": "Menemen", "ingredients": ["yumurta"]},
                    "lunch": {"name": "Mercimek Çorbası", "ingredients": ["mercimek"]},
                    "dinner": {"name": "Omlet", "ingredients": ["yumurta", "peynir"]},
                },
                "snack_details": [{"name": "Badem", "ingredients": ["badem"]}],
            }
        ],
        "summary": "Bu hafta günde ortalama 1800 kalori alacaksınız. Günde 2 litre su için.",
        "warnings": ["İlaç saatlerinizi aksatmayın."],
        "confidence": {"medical_risk": 0.1},
    },
    ensure_ascii=False,
)


class TestParantezsizEnerjiTemizligi:
    """Parantez içinde olmayan kalori ifadeleri de plan çıktısında kalmamalıdır."""

    @patch("src.nodes.invoke_with_model_fallback")
    def test_ogun_adindan_parantezsiz_kalori_silinir_ad_korunur(self, mock_invoke) -> None:
        """"Menemen 320 kcal" ve "... - 300 kkal" yalnızca sayı+birim+ayraç kadar kırpılır."""
        mock_invoke.return_value = PlanTaslagi.model_validate_json(PARANTEZSIZ_LLM_YANITI)

        gun = haftalik_plan_olustur("Diyabet hastası", "")["days"][0]

        assert gun["breakfast"] == "Menemen"
        assert gun["lunch"] == "Mercimek Çorbası"
        assert gun["dinner"] == "Omlet (2 yumurta, 30 g peynir)"

    @patch("src.nodes.invoke_with_model_fallback")
    def test_parantezsiz_enerji_iceren_atistirmalik_ve_not_duser(self, mock_invoke) -> None:
        """Enerji sayısı taşıyan atıştırmalık/not maddesi komple düşer, diğerleri kalır."""
        mock_invoke.return_value = PlanTaslagi.model_validate_json(PARANTEZSIZ_LLM_YANITI)

        gun = haftalik_plan_olustur("Diyabet hastası", "")["days"][0]

        assert gun["snacks"] == ["Yeşil elma"]
        assert gun["notes"] == ["Günde 2 litre su için."]

    @patch("src.nodes.invoke_with_model_fallback")
    def test_summary_yalnizca_enerji_cumlesini_duser(self, mock_invoke) -> None:
        """Özet cümlelere bölünür; enerji cümlesi düşer, sayılı ama enerji olmayan cümle korunur."""
        mock_invoke.return_value = PlanTaslagi.model_validate_json(PARANTEZSIZ_LLM_YANITI)

        plan = haftalik_plan_olustur("Diyabet hastası", "")

        assert plan["summary"] == "Günde 2 litre su için."
        assert KCAL_DESENI.search(json.dumps(plan, ensure_ascii=False)) is None


class TestHaftalikPlanMakroTemizligi:
    """Plan öğün alanlarında LLM tahmini enerji/makro sayısı bulunmamalıdır."""

    @patch("src.nodes.invoke_with_model_fallback")
    def test_model_makro_yazsa_bile_planda_kcal_ve_makro_kalmaz(self, mock_invoke) -> None:
        """Sahte LLM yanıtındaki parantezli kalori/makro ifadeleri deterministik olarak silinir."""
        mock_invoke.return_value = PlanTaslagi.model_validate_json(MAKROLU_LLM_YANITI)

        plan = haftalik_plan_olustur("Diyabet hastası", "Karnabahar sevmiyor")
        cikti = json.dumps(plan, ensure_ascii=False)

        assert KCAL_DESENI.search(cikti) is None, cikti
        assert MAKRO_DESENI.search(cikti) is None, cikti

    @patch("src.nodes.invoke_with_model_fallback")
    def test_ogun_adi_korunur(self, mock_invoke) -> None:
        """Sayılar silinirken öğün adının kendisi bozulmaz."""
        mock_invoke.return_value = PlanTaslagi.model_validate_json(MAKROLU_LLM_YANITI)

        plan = haftalik_plan_olustur("Diyabet hastası", "Karnabahar sevmiyor")
        gun = plan["days"][0]

        assert gun["breakfast"] == "Menemen"
        assert gun["lunch"] == "Mercimek Çorbası"
        assert gun["dinner"] == "Fırında Levrek"
        assert gun["snacks"] == ["Bir avuç badem"]

    def test_porsiyon_gramaji_silinmez(self) -> None:
        """Malzeme/porsiyon gramajı taşıyan parantezler korunur, makro parantezleri silinir."""
        for korunan in ("Omlet (2 yumurta, 30 g peynir)", "Yulaf lapası (50 g yulaf ezmesi)", "Köfte (100 g kıyma)"):
            assert makro_ifadelerini_temizle(korunan) == korunan

        assert makro_ifadelerini_temizle("Menemen (15g P, 10g K, 20g Y)") == "Menemen"
        assert makro_ifadelerini_temizle("Menemen (320 kcal)") == "Menemen"
        assert makro_ifadelerini_temizle("Menemen (300 kalori)") == "Menemen"

    @patch("src.nodes.invoke_with_model_fallback")
    def test_enerji_sayisi_iceren_not_ve_uyari_maddesi_tamamen_duser(self, mock_invoke) -> None:
        """Kalori sayısı taşıyan madde komple atılır; diğer maddeler bozulmadan kalır."""
        mock_invoke.return_value = PlanTaslagi.model_validate_json(MAKROLU_LLM_YANITI)

        plan = haftalik_plan_olustur("Diyabet hastası", "Karnabahar sevmiyor")

        assert plan["days"][0]["notes"] == ["Bol su içmeyi unutmayın."]
        assert plan["warnings"] == ["İlaç saatlerinizi aksatmayın."]

    @patch("src.nodes.invoke_with_model_fallback")
    def test_prompt_artik_kalori_makro_emretmez(self, mock_invoke) -> None:
        """Prompt öğün alanında kalori/makro istemez; yalnızca öğün adı ister."""
        mock_invoke.return_value = PlanTaslagi.model_validate_json(MAKROLU_LLM_YANITI)

        haftalik_plan_olustur("Diyabet hastası", "Karnabahar sevmiyor")
        prompt = mock_invoke.call_args_list[0][0][0]

        assert "MUST include the estimated Calories" not in prompt
        assert KCAL_DESENI.search(prompt) is None
        assert "Meal fields contain the meal name only" in prompt
        assert "including notes, summary and warnings" in prompt


class TestAlternatifOgunMakroTemizligi:
    """Alternatif öğün akışında eski öğün eşleşmesi sayı yüzünden bozulmamalıdır."""

    @patch("src.routers.tools.invoke_with_model_fallback")
    def test_model_kalori_ekleyerek_kopyalasa_bile_eski_eslesme_korunur(self, mock_llm, client) -> None:
        """Model "Menemen (320 kcal)" döndürse bile eski alan plandaki string'e eşit kalır."""
        login_with_profile(client, "5557000401", "Alt Makro", alerjiler=[])
        mock_llm.return_value = SimpleNamespace(
            content=json.dumps(
                {"degisen_ogunler": [{"eski": "Menemen (320 kcal)", "yeni": "Zeytinli salata (180 kcal, 5g P)", "ingredients": ["zeytin", "domates"]}]},
                ensure_ascii=False,
            )
        )

        res = client.post(
            "/api/plan-action",
            json={"action_type": "alternative", "meal_text": "Menemen", "plan_text": "Kahvaltı: Menemen", "kimin_icin": "kendim"},
        )

        assert res.status_code == 200 and res.json()["success"] is True
        degisen = res.json()["result"]["degisen_ogunler"][0]
        assert degisen["eski"] == "Menemen"
        assert degisen["yeni"] == "Zeytinli salata"
        assert KCAL_DESENI.search(res.text) is None
        assert MAKRO_DESENI.search(res.text) is None

    @patch("src.routers.tools.invoke_with_model_fallback")
    def test_alternatif_promptu_kalori_kopyalamayi_istemez(self, mock_llm, client) -> None:
        """Prompt artık eski öğünün kalori değerleriyle kopyalanmasını istemez."""
        login_with_profile(client, "5557000402", "Alt Prompt", alerjiler=[])
        mock_llm.return_value = SimpleNamespace(
            content=json.dumps(
                {"degisen_ogunler": [{"eski": "Menemen", "yeni": "Zeytinli salata", "ingredients": ["zeytin"]}]},
                ensure_ascii=False,
            )
        )

        client.post(
            "/api/plan-action",
            json={"action_type": "alternative", "meal_text": "Menemen", "plan_text": "Kahvaltı: Menemen", "kimin_icin": "kendim"},
        )
        gonderilen = str(mock_llm.call_args_list[0][0][0])

        assert "including calorie values" not in gonderilen
        assert KCAL_DESENI.search(gonderilen) is None
