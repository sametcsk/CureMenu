"""LLM'e giden kısıt özeti (T3-F2, docs/design/t3_veri_azaltma.md).

İlke: LLM'e teşhis değil, kısıt gider. Hastalık, alerji ve ilaç adı, yaş/boy/kilo,
tıbbi geçmiş ve notlar prompt'a girmez. Giden yalnız deterministik katmanın ürettiği
gıda terimleri, ilaç-besin kurallarının gıda terimleri (ilaç adı yok), yaş grubu,
beslenme hedefi ve "kayıtlı koşul var" gibi adsız bayraklardır.

Karar vermez: güvenlik denetimi `check_rules` / `check_medication_food_safety` içinde,
gerçek profil üzerinde kalır. Yeni klinik eşleme icat etmez; kategori etiketi yalnız
registry kuralındaki onaylı `llm_etiketi` alanından gelir (bugün hiçbir kuralda yok).
"""
from __future__ import annotations

from contextvars import ContextVar
from dataclasses import dataclass

from src.medical_knowledge.medication_rules import rules_for_medication
from src.medical_knowledge.normalizer import MedicationNormalizer
from src.models import BeslenmeHedefi
from src.quality.food_constraints import resolve_food_constraints
from src.rules.registry import load_food_constraint_registry


@dataclass(frozen=True)
class KisitOzeti:
    hard_avoid: tuple[str, ...] = ()
    caution: tuple[str, ...] = ()
    etiketler: tuple[str, ...] = ()
    ilac_kacin: tuple[str, ...] = ()        # severity=avoid ilaç kuralı gıda terimleri
    ilac_dikkat: tuple[str, ...] = ()       # severity=caution ilaç kuralı gıda terimleri
    yas_grubu: str = ""
    hedefler: tuple[str, ...] = ()
    kosul_var: bool = False                 # tanınan sağlık koşulu var (ad gitmez)
    ilac_dogrulanamadi: bool = False        # tanınmayan ilaç kaydı var (ad gitmez)
    bilinmeyen_var: bool = False            # unresolved_profile_items dolu
    serbest_gecmis_var: bool = False        # tıbbi geçmiş / not serbest metni var (içerik gitmez)

    def onarim_ogeleri(self) -> tuple[str, ...]:
        """Onarım turunda LLM'e ham bulgu metni (alerji/ilaç adı taşır) yerine giden gıda-yalnız liste."""
        return _tekil([*self.hard_avoid, *self.ilac_kacin]) or ("any food that conflicts with the profile constraints",)

    def metin(self) -> str:
        satirlar = ["PROFILE CONSTRAINTS (deterministically derived; health condition, allergy and "
                    "medication names are intentionally withheld — do not guess or name them):"]
        if self.hard_avoid:
            satirlar.append("- Forbidden foods (never use them or foods containing/derived from them): "
                            + ", ".join(self.hard_avoid))
        if self.caution:
            satirlar.append("- Caution foods (avoid featuring them; recommend professional review): "
                            + ", ".join(self.caution))
        if self.ilac_kacin:
            satirlar.append("- Medication-food rule, avoid these foods: " + ", ".join(self.ilac_kacin))
        if self.ilac_dikkat:
            satirlar.append("- Medication-food rule, caution foods (do not tell the user to add, remove or "
                            "change their usual intake of these; refer questions to a pharmacist): "
                            + ", ".join(self.ilac_dikkat))
        if self.etiketler:
            satirlar.append("- Approved dietary labels: " + ", ".join(self.etiketler))
        if self.kosul_var:
            satirlar.append("- A health condition is recorded. Only the constraints listed here are verified; "
                            "give generally balanced suggestions and do not claim condition-specific suitability.")
        if self.ilac_dogrulanamadi:
            satirlar.append("- An unrecognized medication is recorded; medication-food interactions could not "
                            "be verified. Do not claim the suggestion is interaction-free.")
        if self.bilinmeyen_var:
            satirlar.append("- Some profile items could not be verified. Do not claim the suggestion is safe "
                            "for this profile.")
        if self.serbest_gecmis_var:
            satirlar.append("- Free-text medical history or notes are recorded but not shared here. Do not claim "
                            "the suggestion is suitable for this person's full medical history.")
        if self.yas_grubu:
            satirlar.append(f"- Age group: {self.yas_grubu}")
        if self.hedefler:
            satirlar.append("- Nutrition goal: " + ", ".join(self.hedefler))
        if len(satirlar) == 1:
            satirlar.append("- No recorded food restrictions.")
        return "\n".join(satirlar)


_HEDEFLER = frozenset(h.value for h in BeslenmeHedefi)


def _tekil(degerler) -> tuple[str, ...]:
    gorulen: set[str] = set()
    sonuc: list[str] = []
    for deger in degerler:
        metin = str(deger or "").strip()
        if metin and metin.casefold() not in gorulen:
            gorulen.add(metin.casefold())
            sonuc.append(metin)
    return tuple(sonuc)


def _alan(snapshot, ad: str) -> list:
    deger = snapshot.get(ad) if isinstance(snapshot, dict) else getattr(snapshot, ad, None)
    return list(deger or [])


def _yas_grubu(yaslar: list) -> str:
    gecerli = [y for y in yaslar if isinstance(y, int) and not isinstance(y, bool) and y >= 0]
    if not gecerli:
        return ""
    en_kucuk = min(gecerli)  # aile özetinde en kırılgan üye belirler
    if en_kucuk < 2:
        return "young child (under 2)"
    if en_kucuk < 18:
        return "child (under 18)"
    return "older adult (65+)" if en_kucuk >= 65 else "adult"


def llm_kisit_ozeti(snapshot) -> KisitOzeti:
    """ResolvedProfileSnapshot ya da onun `state_payload()` sözlüğü -> KisitOzeti."""
    hastaliklar = _alan(snapshot, "diseases")
    ilaclar = _alan(snapshot, "medications")
    fc = resolve_food_constraints({
        "hastaliklar": hastaliklar,
        "alerjiler": _alan(snapshot, "allergies"),
        "ilaclar": ilaclar,
        "intoleranslar": _alan(snapshot, "intolerances"),
    })

    kurallar = {k.get("rule_id"): k for k in load_food_constraint_registry().get("profile_rules", [])}
    etiketler = [kurallar.get(e.get("rule_id"), {}).get("llm_etiketi") for e in fc.evidence]

    ilac_kacin: list[str] = []
    ilac_dikkat: list[str] = []
    normalize = MedicationNormalizer().normalize_many(ilaclar) if ilaclar else []
    for ilac in normalize:
        for kural in rules_for_medication(ilac.normalized_name):
            (ilac_kacin if kural.severity == "avoid" else ilac_dikkat).extend(kural.risk_terms)

    hard_avoid = _tekil(fc.hard_avoid_ingredients)
    yasak = {t.casefold() for t in hard_avoid}
    return KisitOzeti(
        hard_avoid=hard_avoid,
        caution=_tekil(fc.caution_ingredients),
        etiketler=_tekil(etiketler),
        ilac_kacin=_tekil(ilac_kacin),
        # Zaten yasak olan gıda "dikkat" listesinde ikinci kez, çelişkili görünmez.
        ilac_dikkat=_tekil(t for t in ilac_dikkat if t.casefold() not in yasak),
        yas_grubu=_yas_grubu(_alan(snapshot, "ages")),
        # Hedef serbest metin olabilir: yalnız bilinen enum değerleri gider (PHI / enjeksiyon kanalı yok).
        hedefler=_tekil(h for h in _alan(snapshot, "goals") if h in _HEDEFLER),
        serbest_gecmis_var=any(str(v or "").strip() for ad in ("medical_history", "notes") for v in _alan(snapshot, ad)),
        kosul_var=bool(fc.health_considerations),
        ilac_dogrulanamadi=any(not ilac.normalized_name for ilac in normalize),
        bilinmeyen_var=bool(fc.unresolved_profile_items),
    )


def llm_kisit_metni(snapshot) -> str:
    metin = llm_kisit_ozeti(snapshot).metin()
    kararlar = _TUR_KARARLARI.get()
    if not kararlar:
        return metin
    satirlar = "\n".join(f"- {yemek}: {karar}" for yemek, karar in kararlar)
    return (f"{metin}\n\nBu turda kural motorunun verdiği kesin kararlar (bunlarla ÇELİŞME; 'Kaçın' olanı "
            f"önerme ya da uygun diye sunma, 'Dikkat' olanı koşulsuz uygun deme):\n{satirlar}")


# Görev 25c: sohbet turunun deterministik karar kartları. İstek başında kurulur; araç ajanı ve graf
# düğümleri `llm_kisit_metni` üzerinden görür. Yalnız (besin adı, karar) gider: gerekçe metni ilaç
# adı taşıyabildiği için LLM'e girmez (T3-F2).
_TUR_KARARLARI: ContextVar[tuple[tuple[str, str], ...]] = ContextVar("tur_kararlari", default=())


def tur_kararlarini_kur(kararlar) -> object:
    return _TUR_KARARLARI.set(tuple((str(y), str(k)) for y, k in kararlar))


def tur_kararlarini_bitir(belirtec) -> None:
    _TUR_KARARLARI.reset(belirtec)
