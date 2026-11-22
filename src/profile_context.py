"""Canonical profile target resolution for all personalized runtime flows."""

from __future__ import annotations

from dataclasses import dataclass, replace
import hashlib
import json
import sqlite3
import unicodedata
from typing import Any

from fastapi import HTTPException

from src.database import profil_getir_db
from src.memory import build_memory_namespace
from src.messages import HEDEF_BULUNAMADI, HEDEF_BULUNAMADI_KODU, PROFIL_BULUNAMADI, PROFIL_GEREKLI
from src.models import AileUyesi, KullaniciProfili
from src.privacy.llm_context import llm_icin_maskele, uye_etiketi, uye_etiketleri
from src.profil_utils import aile_profil_ozeti_olustur, profil_ozeti_olustur
from src.target_resolution import (
    AYRISTIRILMADI, TargetResolution, parse_multi_key, resolve_target_from_message, secenek_cevabi, secenek_listesi,
)

# Görev 72 K1: netleştirme turunun metadata'sında sunulan seçeneklerin kimlikleri ("bekleyen soru" durumu).
NETLESTIRME_SECENEKLERI = "netlestirme_secenekleri"
BEKLEYEN_SECIM_KAYNAGI = "pending_choice"
CIPLAK_AD_KAYNAGI = "bare_name"  # Görev 84 A1-3: bekleyen soru yok, mesaj yalnız bir seçenek etiketi


class HedefBulunamadi(HTTPException):
    """Görev 84 A2: `kimin_icin` / `client_hint` oturumdaki hesabın kendi üyesi değil (yabancı/silinmiş/olmayan).

    `HTTPException` (404) alt sınıfıdır; `api.py` bunu tek biçim 404 `{"code": "HEDEF_BULUNAMADI", "detail": ...}`
    olarak döndürür (üye varlığı sızmaz).
    """

    def __init__(self) -> None:
        super().__init__(status_code=404, detail={"code": HEDEF_BULUNAMADI_KODU, "detail": HEDEF_BULUNAMADI})


def _profil_yok_hatasi(requested_target: str) -> None:
    if str(requested_target or "kendim").strip() not in ("", "kendim", "aile"):
        raise HedefBulunamadi()
    raise HTTPException(status_code=404, detail=PROFIL_BULUNAMADI)


def _hedef_sahip_mi(profile: KullaniciProfili, requested_target: str) -> None:
    """Hedef kimliği oturumdaki hesabın kendi ana/aile üyesi değilse `HedefBulunamadi` fırlatır."""
    target = str(requested_target or "kendim").strip() or "kendim"
    if target in ("kendim", "aile"):
        return
    main = profile.ana_kullanici
    if target.startswith("multi:"):
        ids = parse_multi_key(target)
        if len(ids) < 2:
            raise HedefBulunamadi()
        for cid in ids:
            if cid == "kendim" or (main is not None and cid == main.id):
                continue
            if not any(item.id == cid for item in profile.aile_uyeleri):
                raise HedefBulunamadi()
        return
    if main is not None and target == main.id:
        return
    folded = _fold_profile_key(target)
    if not any(item.id == target or _fold_profile_key(item.ad) == folded for item in profile.aile_uyeleri):
        raise HedefBulunamadi()


def _dedupe(values: list[str]) -> tuple[str, ...]:
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        cleaned = str(value or "").strip()
        key = cleaned.casefold()
        if cleaned and key not in seen:
            seen.add(key)
            result.append(cleaned)
    return tuple(result)


def _fold_profile_key(value: str) -> str:
    text = unicodedata.normalize("NFKD", str(value or "").strip().casefold())
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return text.replace("ı", "i")


def _profile_fingerprint(members: list[AileUyesi]) -> str:
    payload = [
        {
            "id": member.id,
            "diseases": sorted(_dedupe(member.hastaliklar or []), key=str.casefold),
            "allergies": sorted(_dedupe(member.alerjiler or []), key=str.casefold),
            "medications": sorted(_dedupe(member.ilaclar or []), key=str.casefold),
            "goal": str(member.hedef or ""),
            "medical_history": str(member.tibbi_gecmis or ""),
            "notes": str(member.notlar or ""),
            # Görev 19 alanları yalnız doluysa girer: boş profillerin parmak izi (ve hafıza
            # alan adı) değişmez.
            **{
                anahtar: deger
                for anahtar, deger in (
                    ("intolerances", sorted(_dedupe(member.intoleranslar or []), key=str.casefold)),
                    ("supplements", sorted(_dedupe(member.takviyeler or []), key=str.casefold)),
                    ("meal_pattern", member.ogun_duzeni.value if member.ogun_duzeni else ""),
                    ("cooking", member.yemek_hazirlama.value if member.yemek_hazirlama else ""),
                )
                if deger
            },
        }
        for member in members
    ]
    canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def profile_fingerprint_map(profile: KullaniciProfili) -> dict[str, Any]:
    """Return backend-owned fingerprints for every selectable profile target."""
    result: dict[str, Any] = {"members": {}}
    if profile.ana_kullanici is not None:
        result["self"] = _profile_fingerprint([profile.ana_kullanici])
    if profile.aile_uyeleri:
        result["members"] = {
            member.id: _profile_fingerprint([member])
            for member in profile.aile_uyeleri
        }
    all_members = profile.tum_uyeler()
    if all_members:
        result["family"] = _profile_fingerprint(all_members)
    return result


@dataclass(frozen=True)
class ResolvedProfileSnapshot:
    account_id: str
    target_id: str
    target_name: str
    target_scope: str
    target_key: str
    source: str
    profile_fingerprint: str
    diseases: tuple[str, ...]
    allergies: tuple[str, ...]
    medications: tuple[str, ...]
    goals: tuple[str, ...]
    ages: tuple[int, ...]
    genders: tuple[str, ...]
    medical_history: tuple[str, ...]
    notes: tuple[str, ...]
    family_member_id: str | None
    profile_summary: str
    relationship: str = ""
    intolerances: tuple[str, ...] = ()
    supplements: tuple[str, ...] = ()
    meal_pattern: tuple[str, ...] = ()
    cooking_ability: tuple[str, ...] = ()
    # Görev 72 K2: hesabın tüm kişi adları (veri) — besin çıkarımında kişi aralıklarını ayırmak için. LLM'e, günlüğe,
    # state/history payload'ına girmez.
    kisi_adlari: tuple[str, ...] = ()
    # Görev 84 A1-1: "seçili + kendim" birleşimi turunda sonraki turun hedef sürekliliği (birleşim değil seçili kişi).
    # Yalnız birleşim turlarında dolu; günlük metadata'sına `target_devam` olarak yazılır.
    devam_hedefi: str = ""
    # Görev 84 İş 3: çoklu hedefte (multi/family) kişi başı karar bölümü için salt-okunur üye dilimleri.
    # LLM'e, günlüğe veya state/history payload'ına girmez.
    uye_profilleri: tuple[dict[str, Any], ...] = ()

    @property
    def memory_namespace(self) -> str:
        subject = f"{self.target_scope}:{self.target_id}:profile:{self.profile_fingerprint}"
        return build_memory_namespace(self.account_id, subject)

    def quality_profile(self) -> dict[str, Any]:
        return {
            "hastaliklar": list(self.diseases),
            "alerjiler": list(self.allergies),
            "ilaclar": list(self.medications),
            "intoleranslar": list(self.intolerances),
            "yas": min(self.ages) if self.ages else 30,
            "cinsiyet": self.genders[0] if len(self.genders) == 1 else "",
            "hedef": ", ".join(self.goals),
            "notlar": list(self.notes),
        }

    def history_metadata(self) -> dict[str, str]:
        return {
            "target_key": self.target_key,
            "target_id": self.target_id,
            "target_name": self.target_name,
            "target_scope": self.target_scope,
            "profile_fingerprint": self.profile_fingerprint,
            **({"target_devam": self.devam_hedefi} if self.devam_hedefi else {}),
        }

    def state_payload(self) -> dict[str, Any]:
        return {
            **self.history_metadata(),
            "source": self.source,
            "diseases": list(self.diseases),
            "allergies": list(self.allergies),
            "medications": list(self.medications),
            "goals": list(self.goals),
            "ages": list(self.ages),
            "genders": list(self.genders),
            "medical_history": list(self.medical_history),
            "notes": list(self.notes),
            "family_member_id": self.family_member_id,
            # Yalnız doluysa: boş profillerin payload'ı değişmez.
            **({"intolerances": list(self.intolerances)} if self.intolerances else {}),
        }


def _resolve_members(profile: KullaniciProfili, requested_target: str) -> tuple[list[AileUyesi], str, str, str, str, str | None]:
    _hedef_sahip_mi(profile, requested_target)
    target = str(requested_target or "kendim").strip()
    if target == "aile":
        members = profile.tum_uyeler()
        if not members:
            raise HTTPException(status_code=400, detail=PROFIL_GEREKLI)
        return members, "family", "Tüm Aile", "family", "aile", None

    main = profile.ana_kullanici

    if target.startswith("multi:"):
        # An explicit set of two or more members. Canonical (sorted) order makes
        # the member list, target key, and fingerprint independent of the order
        # the people were mentioned in the message.
        canonical = sorted(dict.fromkeys(parse_multi_key(target)))
        # Canonical, order-independent key so "multi:A+B" and "multi:B+A" resolve to
        # the same target_key (and therefore the same saved artifact / history bucket).
        canonical_key = "multi:" + "+".join(canonical)
        selected: list[AileUyesi] = []
        labels: list[str] = []
        for cid in canonical:
            if cid == "kendim":
                if main is None:
                    raise HTTPException(status_code=400, detail=PROFIL_GEREKLI)
                selected.append(main)
                labels.append("Sen")
            else:
                member = next((item for item in profile.aile_uyeleri if item.id == cid), None)
                if member is None:
                    raise HTTPException(status_code=400, detail=PROFIL_GEREKLI)
                selected.append(member)
                labels.append(member.ad)
        if len(selected) < 2:
            raise HTTPException(status_code=400, detail=PROFIL_GEREKLI)
        return selected, canonical_key, " + ".join(labels), "multi", canonical_key, None
    if target == "kendim" or (main is not None and target == main.id):
        if main is None:
            raise HTTPException(status_code=400, detail=PROFIL_GEREKLI)
        return [main], main.id, main.ad, "self", "kendim", main.id

    folded = _fold_profile_key(target)
    member = next(
        (
            item
            for item in profile.aile_uyeleri
            if item.id == target or _fold_profile_key(item.ad) == folded
        ),
        None,
    )
    if member is None:
        raise HTTPException(status_code=400, detail=PROFIL_GEREKLI)
    return [member], member.id, member.ad, "member", member.id, member.id


def resolve_profile_snapshot_from_profile(
    account_id: str,
    profile: KullaniciProfili,
    requested_target: str,
) -> ResolvedProfileSnapshot:
    members, target_id, target_name, target_scope, target_key, family_member_id = _resolve_members(
        profile,
        requested_target,
    )
    diseases = _dedupe([value for member in members for value in (member.hastaliklar or [])])
    allergies = _dedupe([value for member in members for value in (member.alerjiler or [])])
    medications = _dedupe([value for member in members for value in (member.ilaclar or [])])
    goals = _dedupe([member.hedef for member in members if member.hedef])
    medical_history = _dedupe([member.tibbi_gecmis for member in members if member.tibbi_gecmis])
    notes = _dedupe([
        llm_icin_maskele(member.notlar)[:1000]
        for member in members
        if member.notlar
    ])
    if target_scope == "family":
        summary = aile_profil_ozeti_olustur(profile)
    elif target_scope == "multi":
        # Per-person breakdown (each member's own constraints) plus a combined
        # safety directive. The union above (diseases/allergies/...) still drives
        # the deterministic RuleEngine; this text lets the model word per-person
        # adaptations without losing anyone's restriction.
        lines = ["SEÇİLİ KİŞİLER ORTAK İSTEĞİ:"]
        ana_id = profile.ana_kullanici.id if profile.ana_kullanici else None
        etiketler = uye_etiketleri(members, ana_id)
        lines.extend(f"- {profil_ozeti_olustur(member, etiketler[member.id])}" for member in members)
        lines.append(
            "Öneri, seçili kişilerin TÜM alerji/hastalık/ilaç kısıtlarına AYNI ANDA uymalı. "
            "Ortak güvenli bir taban seçenek öner; gerekiyorsa kişi bazlı küçük uyarlama belirt. "
            "Hepsine aynı anda güvenli tek bir seçenek yoksa bunu söyle ve ayrı uyarlamalar öner."
        )
        summary = "\n".join(lines)
    else:
        ana = profile.ana_kullanici is not None and members[0].id == profile.ana_kullanici.id
        summary = profil_ozeti_olustur(members[0], uye_etiketi(members[0], ana_kullanici=ana))
    ana_id = profile.ana_kullanici.id if profile.ana_kullanici else None
    uye_profilleri: tuple[dict[str, Any], ...] = ()
    if target_scope in ("multi", "family") and len(members) >= 2:
        sirali_uyeler = sorted(members, key=lambda m: 1 if (ana_id is not None and m.id == ana_id) else 0)
        uye_profilleri = tuple(
            {
                "hedef_etiketi": "Senin için" if (ana_id is not None and m.id == ana_id) else f"{m.ad} için",
                "kisi_tipi": "self" if (ana_id is not None and m.id == ana_id) else "member",
                "hastaliklar": list(m.hastaliklar or ()),
                "alerjiler": list(m.alerjiler or ()),
                "ilaclar": list(m.ilaclar or ()),
                "intoleranslar": list(m.intoleranslar or ()),
                "dietary_preferences": [m.hedef] if m.hedef else [],
            }
            for m in sirali_uyeler
        )
    return ResolvedProfileSnapshot(
        account_id=account_id,
        target_id=target_id,
        target_name=target_name,
        target_scope=target_scope,
        target_key=target_key,
        source="profile_db",
        profile_fingerprint=_profile_fingerprint(members),
        diseases=diseases,
        allergies=allergies,
        medications=medications,
        goals=goals,
        ages=tuple(member.yas for member in members),
        genders=tuple(member.cinsiyet.value for member in members),
        medical_history=medical_history,
        notes=notes,
        family_member_id=family_member_id,
        profile_summary=summary,
        relationship=(members[0].yakinlik or "") if target_scope == "member" and members else "",
        intolerances=_dedupe([value for member in members for value in (member.intoleranslar or [])]),
        supplements=_dedupe([value for member in members for value in (member.takviyeler or [])]),
        meal_pattern=_dedupe([member.ogun_duzeni.value for member in members if member.ogun_duzeni]),
        cooking_ability=_dedupe([member.yemek_hazirlama.value for member in members if member.yemek_hazirlama]),
        kisi_adlari=_dedupe([uye.ad for uye in profile.tum_uyeler()]),
        uye_profilleri=uye_profilleri,
    )


def resolve_profile_snapshot(
    kimlik: str,
    requested_target: str,
    *,
    db: sqlite3.Connection,
) -> ResolvedProfileSnapshot:
    """Snapshot by identity: the caller hands whatever the JWT `sub` carried.

    The first parameter is `kimlik`, not `account_id`: every caller passes the
    value from `get_current_user()`, which is a phone number today and can be an
    e-mail address after the identity seam. `profil_getir_db` resolves it; the
    name now says what is actually passed. The snapshot keeps carrying that same
    string (memory namespaces are derived from it), so nothing downstream shifts.
    """
    profile = profil_getir_db(kimlik, conn=db)
    if profile is None:
        _profil_yok_hatasi(requested_target)
    return resolve_profile_snapshot_from_profile(kimlik, profile, requested_target)


def resolve_target_snapshot(
    kimlik: str,
    message: str,
    client_hint: str,
    *,
    previous_target: str | None = None,
    db: sqlite3.Connection,
) -> tuple[ResolvedProfileSnapshot | None, TargetResolution]:
    """Resolve the chat target from the message (fail-closed) and build its snapshot.

    Canonical entry point for CureBot: the message decides the person when it names
    one; the client hint is used only when the message names nobody. When the
    reference is ambiguous the snapshot is None and ``resolution.needs_clarification``
    is True, and the caller must ask for clarification instead of falling back to
    any profile. Kept here (not in a router) so personalized flows never read the
    raw profile directly.

    `kimlik` is the JWT `sub` value (phone today, possibly e-mail), not the
    immutable account id -- see `resolve_profile_snapshot`.
    """
    profile = profil_getir_db(kimlik, conn=db)
    if profile is None:
        _profil_yok_hatasi(client_hint)
    _hedef_sahip_mi(profile, client_hint)
    resolution = resolve_target_from_message(profile, message, client_hint, previous_target)
    if resolution.needs_clarification:
        return None, resolution
    snapshot = _devamli(resolve_profile_snapshot_from_profile(kimlik, profile, resolution.target), resolution)
    return snapshot, resolution


def _devamli(snapshot: ResolvedProfileSnapshot, resolution: TargetResolution) -> ResolvedProfileSnapshot:
    """Görev 84 A1-1: "seçili + kendim" birleşimi yalnız o turun hedefidir; günlüğe seçili kişi devam hedefi olarak
    yazılır, böylece sonraki tur birleşimi sürdürmez (G1: birleşim o tur aynen kurulur)."""
    return replace(snapshot, devam_hedefi=resolution.secili_kimlik) if resolution.secili_kimlik else snapshot


async def resolve_target_snapshot_ayristirarak(
    kimlik: str,
    message: str,
    client_hint: str,
    *,
    previous_target: str | None = None,
    db: sqlite3.Connection,
    bekleyen: tuple[str, tuple[str, ...]] | None = None,
) -> tuple[ResolvedProfileSnapshot | None, TargetResolution, Any]:
    """Görev 67: `resolve_target_snapshot` + hedef çıkarımı için ayrıştırma. Üyeli hesapta mesaj hedeften ÖNCE bir kez
    ayrıştırılır (LLM yalnız kişi göndermelerini işaretler, eşleme deterministik); dönen ayrıştırma turun kalanında
    yeniden kullanılır (ikinci çağrı yok). Üyesiz hesapta hedef her zaman kendisidir, çağrı yapılmaz → `AYRISTIRILMADI`.
    Ayrıştırma düşerse (None) üyeli hesapta hedef kesinleşmez: "Kimin için?" sorulur (kurucu kararı 1; LLM yok).

    Görev 72 K1: `bekleyen` = (asıl mesaj, seçenek kimlikleri) — konuşmanın son turu cevaplanmamış netleştirmeyse
    (`bekleyen_soru`). Mesaj o seçeneklerden birine birebir eşitse hedef o seçenektir (kaynak `pending_choice`) ve
    ayrıştırma ASIL mesaj üzerinde yapılır; çağıran turu asıl mesajla işler. Eşleşmezse durum düşer, mesaj normal turdur.
    Netleştirme sonucunda `secenekler` doldurulur (hızlı yanıt düğmeleri + bir sonraki turun bekleyen durumu)."""
    from src import sohbet_ayristirici  # geç içe aktarma: llm katmanı bu modülün içe aktarma zincirine girmez

    profile = profil_getir_db(kimlik, conn=db)
    if profile is None:
        _profil_yok_hatasi(client_hint)
    _hedef_sahip_mi(profile, client_hint)
    secim = secenek_cevabi(profile, message, set(bekleyen[1]), BEKLEYEN_SECIM_KAYNAGI) if bekleyen else None
    if secim is not None and not secim.needs_clarification:
        asil = bekleyen[0]
        ayristirma = await sohbet_ayristirici.ayristir(asil, "mesaj") if profile.aile_uyeleri else AYRISTIRILMADI
        return resolve_profile_snapshot_from_profile(kimlik, profile, secim.target), secim, ayristirma
    if profile.aile_uyeleri and (ciplak := secenek_cevabi(profile, message, None, CIPLAK_AD_KAYNAGI)) is not None \
            and not ciplak.needs_clarification:  # Görev 84 A1-3: mesaj yalnız bir kişi adı/etiketi: ayrıştırıcı (LLM) çağrılmaz
        return resolve_profile_snapshot_from_profile(kimlik, profile, ciplak.target), ciplak, AYRISTIRILMADI
    ayristirma = await sohbet_ayristirici.ayristir(message, "mesaj") if profile.aile_uyeleri else AYRISTIRILMADI
    resolution = resolve_target_from_message(profile, message, client_hint, previous_target, ayristirma=ayristirma)
    if resolution.needs_clarification:
        return None, replace(resolution, secenekler=tuple(netlestirme_secenekleri(profile, resolution))), ayristirma
    return _devamli(resolve_profile_snapshot_from_profile(kimlik, profile, resolution.target), resolution), resolution, ayristirma


def netlestirme_secenekleri(profile: KullaniciProfili, resolution: TargetResolution) -> list[tuple[str, str]]:
    """Sorunun adayları (kimlik, etiket); aday yoksa Kendim / her üye / Tüm aile. Etiketler `secenek_listesi`nden
    (hesabın üye adları + sabit etiketler) gelir ki düğme metni cevap eşlemesiyle birebir aynı olsun."""
    hepsi = secenek_listesi(profile)
    adaylar = {cid for cid, _ in resolution.candidates}
    return [s for s in hepsi if s[0] in adaylar] or hepsi


def log_metadata(item: dict) -> dict:
    try:
        value = item.get("metadata") or "{}"
        return json.loads(value) if isinstance(value, str) else dict(value)
    except (TypeError, ValueError, json.JSONDecodeError):
        return {}


def konusma_curebot_loglari(logs: list[dict], conversation_id: str | None) -> list[dict]:
    """Bir konuşmanın CureBot turları (yeniden→eskiye). Konuşma kimliği yoksa eski istemciler için hesap geneli;
    kimlik verilince başka bir tarayıcı konuşmasının turu hedef sürekliliğini ya da bekleyen soruyu etkileyemez."""
    curebot_logs = [item for item in logs if item.get("sayfa") == "CureBot"]
    if not conversation_id:
        return curebot_logs
    return [item for item in curebot_logs if str(log_metadata(item).get("conversation_id") or "") == conversation_id]


def onceki_curebot_hedefi(logs: list[dict]) -> str | None:
    """En son CureBot turunun çözülmüş hedefi (süreklilik); günlükten okunur. Netleştirme turları hedefsizdir, atlanır."""
    for item in logs:  # loglari_getir_db yeniden→eskiye döner
        if item.get("sayfa") != "CureBot":
            continue
        metadata = log_metadata(item)
        if devam := str(metadata.get("target_devam") or "").strip():  # Görev 84 A1-1: birleşim turu → seçili kişi
            return devam
        scope = str(metadata.get("target_scope") or "").strip()
        target_id = str(metadata.get("target_id") or "").strip()
        if not scope or not target_id:
            continue
        return {"self": "kendim", "family": "aile"}.get(scope, target_id)
    return None


def bekleyen_soru(logs: list[dict]) -> tuple[str, tuple[str, ...]] | None:
    """Görev 72 K1: konuşmanın SON turu cevaplanmamış netleştirmeyse (asıl mesaj, seçenek kimlikleri). Asıl mesaj o turun
    `istek` alanıdır (zaten saklanıyor; yeni veri yüzeyi yok). Son tur netleştirme değilse durum yoktur."""
    if not logs:
        return None
    secenekler = log_metadata(logs[0]).get(NETLESTIRME_SECENEKLERI)
    asil = str(logs[0].get("istek") or "").strip()
    if not isinstance(secenekler, list) or not secenekler or not asil:
        return None
    return asil, tuple(str(s) for s in secenekler)


def history_matches_snapshot(record: dict[str, Any], snapshot: ResolvedProfileSnapshot) -> bool:
    raw = record.get("metadata")
    if not raw:
        return False
    try:
        metadata = json.loads(raw) if isinstance(raw, str) else dict(raw)
    except (TypeError, ValueError, json.JSONDecodeError):
        return False
    return (
        metadata.get("target_id") == snapshot.target_id
        and metadata.get("target_scope") == snapshot.target_scope
        and metadata.get("profile_fingerprint") == snapshot.profile_fingerprint
    )
