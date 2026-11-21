
import hashlib
import hmac
import os
import re
import threading
import time
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from langchain_chroma import Chroma
    from langchain_huggingface import HuggingFaceEmbeddings

from src.logger import get_logger, log_failure
from src.config import settings
from src.privacy.redaction import dumps_redacted_json, redact_text
from src.quality.retrieval_filter import filter_retrieval_results

logger = get_logger(__name__)


_vector_db = None
_klinik_db = None
_official_klinik_db = None
_embeddings = None
_yukleme_kilidi = threading.RLock()  # açılış ısıtması ile ilk istek aynı anda yüklemesin (Görev 72 K6)

MODEL_NAME = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
CHROMA_DIR = settings.CHROMA_PERSIST_DIR
# Chroma HNSW dizinini yalnız her `sync_threshold` yeni vektörde diske yazar (varsayılan 1000): 1000'in altındaki koleksiyon
# diskte boş başlıkla kalıyordu ("Nothing found on disk"). En küçük geçerli değer 2 (1 reddedilir).
HNSW_KALICI_METADATA = {"hnsw:sync_threshold": 2}
MEMORY_NAMESPACE_VERSION = "v1"
MEMORY_NAMESPACE_RE = re.compile(r"^memory_v1_[0-9a-f]{64}$")
ACCOUNT_MEMORY_KEY_RE = re.compile(r"^account_v1_[0-9a-f]{64}$")


def build_memory_namespace(account_id: str, subject_id: str) -> str:
    """Return an opaque, account-scoped namespace for persisted user memory."""
    account = (account_id or "").strip()
    subject = (subject_id or "").strip()
    if not account or not subject:
        raise ValueError("account_id and subject_id are required")

    payload = f"{MEMORY_NAMESPACE_VERSION}|account:{account}|subject:{subject}".encode("utf-8")
    digest = hmac.new(
        settings.jwt_secret_key.encode("utf-8"),
        payload,
        hashlib.sha256,
    ).hexdigest()
    return f"memory_{MEMORY_NAMESPACE_VERSION}_{digest}"


def build_account_memory_key(account_id: str) -> str:
    """Return a stable opaque key used only for account-scoped memory lifecycle operations."""
    account = (account_id or "").strip()
    if not account:
        raise ValueError("account_id is required")
    digest = hmac.new(
        settings.jwt_secret_key.encode("utf-8"),
        f"{MEMORY_NAMESPACE_VERSION}|account:{account}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return f"account_{MEMORY_NAMESPACE_VERSION}_{digest}"


def _is_memory_namespace(value: str) -> bool:
    return bool(MEMORY_NAMESPACE_RE.fullmatch(value or ""))


def _get_embeddings() -> "HuggingFaceEmbeddings":
    global _embeddings
    if _embeddings is None:
        with _yukleme_kilidi:
            if _embeddings is None:
                # Ağır (torch+transformers): içe aktarmada değil; açılışta arka planda `isit` yükler (Görev 72 K6).
                from langchain_huggingface import HuggingFaceEmbeddings

                _embeddings = HuggingFaceEmbeddings(
                    model_name=MODEL_NAME,
                    model_kwargs={"local_files_only": settings.EMBEDDINGS_LOCAL_ONLY},
                )
    return _embeddings


def _baska_iplik_yukluyor() -> bool:
    """Görev 84: başka bir iş parçacığı (açılış ısıtması) kilidi tutuyorsa True. İstek yolu bu durumda beklemez
    (soğuk model yükü ~60 sn, istek son tarihi ~29 sn). Kilidi hiç kimse tutmuyorsa False: tembel yükleme eskisi gibi."""
    if _yukleme_kilidi.acquire(blocking=False):
        _yukleme_kilidi.release()
        return False
    return True


def _get_vector_db() -> "Chroma":
    global _vector_db
    if _vector_db is not None:
        return _vector_db
    with _yukleme_kilidi:
        if _vector_db is None:
            from langchain_chroma import Chroma

            _vector_db = Chroma(
                collection_name="kullanici_hafizasi",
                embedding_function=_get_embeddings(),
                persist_directory=CHROMA_DIR,
                collection_metadata=HNSW_KALICI_METADATA,
            )
    return _vector_db


def isit_ucuz() -> None:
    """Açılış ısıtmasının UCUZ kısmı (Görev 83/84; `api.py` lifespan BEKLER): vektör DB kütüphanesi, besin sözlüğü, kısıt çözücü.

    Bunlar ilk istekte `chat_guvenlik.tur_baslat` son tarih sayacı açıkken ~3 sn ödenirdi (`tests/test_dogal_yol_sure_62.py`).
    En iyi çaba: hata uygulamayı düşürmez."""
    bas = time.perf_counter()
    try:
        from langchain_chroma import Chroma  # noqa: F401 — yalnız içe aktarma yükünü öder
        from src.quality.besin_karari import besin_adlarini_cikar
        from src.quality.food_constraints import resolve_food_constraints

        besin_adlarini_cikar("elma")
        resolve_food_constraints({"hastaliklar": [], "alerjiler": [], "ilaclar": [], "intoleranslar": []})
    except Exception as e:  # noqa: BLE001 — ısıtma ürünü kırmaz
        log_failure(logger, "memory_warmup", e, component="memory")
    logger.info("event=isitma_ucuz component=memory sure_sn=%.2f", time.perf_counter() - bas)  # yalnız süre (sıfır PHI)


def isit_model() -> None:
    """Açılış ısıtmasının AĞIR kısmı (Görev 72 K6, Görev 84: lifespan BEKLEMEZ, arka plan iş parçacığı): vektör DB + gömme modeli + ilk gömme.

    Model zaten yüklüyse (ör. testlerin sahte gömmesi) hiçbir şey yapmaz. Hazır olmadan gelen istek `_yukleme_kilidi`nde yüklemenin
    bitmesini bekler (çift yükleme yok); hafıza/klinik kanıt çağrıları hata verirse zaten boş/`kanit_alinamadi` döner (fail-closed)."""
    bas = time.perf_counter()
    try:
        if _embeddings is None:
            _get_vector_db()
            _get_embeddings().embed_query("isitma")
    except Exception as e:  # noqa: BLE001 — ısıtma ürünü kırmaz
        log_failure(logger, "memory_warmup", e, component="memory")
    logger.info("event=isitma_model component=memory sure_sn=%.2f", time.perf_counter() - bas)  # yalnız süre (sıfır PHI)


def isit() -> None:
    """Geriye uyumlu tam ısıtma (ucuz + ağır, sırayla); lifespan iki parçayı ayrı çağırır."""
    isit_ucuz()
    isit_model()


def geri_bildirim_ekle(
    kullanici_id: str,
    mesaj: str,
    metadata: dict[str, Any] | None = None,
    *,
    account_id: str | None = None,
):
    if not _is_memory_namespace(kullanici_id):
        raise ValueError("opaque memory namespace is required")
    try:
        vector_db = _get_vector_db()
        safe_metadata = {
            "kullanici_id": kullanici_id,
            "created_at_epoch": int(time.time()),
        }
        if account_id:
            safe_metadata["account_key"] = build_account_memory_key(account_id)
        if metadata:
            safe_metadata["context_json"] = dumps_redacted_json(metadata)
        vector_db.add_texts(
            texts=[redact_text(mesaj or "")],
            metadatas=[safe_metadata],
        )
        logger.info("Hafızaya eklendi")
    except RuntimeError as e:
        log_failure(logger, "memory_write", e, component="memory")


def delete_account_memory(account_id: str, namespaces: set[str] | None = None) -> int:
    """Delete only user-memory records owned by one account; clinical collections are untouched."""
    import chromadb

    account_key = build_account_memory_key(account_id)
    client = chromadb.PersistentClient(path=CHROMA_DIR)
    collection_names = {
        getattr(collection, "name", str(collection))
        for collection in client.list_collections()
    }
    if "kullanici_hafizasi" not in collection_names:
        return 0

    collection = client.get_collection("kullanici_hafizasi")
    before = collection.count()
    collection.delete(where={"account_key": account_key})
    for namespace in namespaces or set():
        if _is_memory_namespace(namespace):
            collection.delete(where={"kullanici_id": namespace})
    return max(0, before - collection.count())


def delete_expired_user_memory(cutoff_epoch: int, *, apply: bool = False) -> int:
    """Count or delete timestamped user-memory records older than the retention cutoff."""
    import chromadb

    client = chromadb.PersistentClient(path=CHROMA_DIR)
    collection_names = {
        getattr(collection, "name", str(collection))
        for collection in client.list_collections()
    }
    if "kullanici_hafizasi" not in collection_names:
        return 0
    collection = client.get_collection("kullanici_hafizasi")
    where = {"created_at_epoch": {"$lt": int(cutoff_epoch)}}
    matches = collection.get(where=where, include=["metadatas"])
    count = len(matches.get("ids") or [])
    if apply and count:
        collection.delete(where=where)
    return count

def export_account_memory(account_id: str, namespaces: set[str] | None = None) -> list[dict]:
    """Hesabın vektör hafızası kayıtları (tercih notu, tahlil özeti): metin + oluşma zamanı.

    Gömme vektörü ve ham metadata dışa verilmez; kullanıcının okuyabileceği içerik yeterlidir.
    """
    import chromadb

    client = chromadb.PersistentClient(path=CHROMA_DIR)
    names = {getattr(c, "name", str(c)) for c in client.list_collections()}
    if "kullanici_hafizasi" not in names:
        return []
    collection = client.get_collection("kullanici_hafizasi")
    filtreler = [{"account_key": build_account_memory_key(account_id)}]
    filtreler += [{"kullanici_id": ns} for ns in sorted(namespaces or ()) if _is_memory_namespace(ns)]
    gorulen: dict[str, dict] = {}
    for where in filtreler:
        sonuc = collection.get(where=where, include=["documents", "metadatas"])
        for kayit_id, belge, meta in zip(sonuc.get("ids") or [], sonuc.get("documents") or [], sonuc.get("metadatas") or []):
            gorulen.setdefault(kayit_id, {
                "metin": belge,
                "olusturma_epoch": (meta or {}).get("created_at_epoch"),
            })
    return sorted(gorulen.values(), key=lambda k: k.get("olusturma_epoch") or 0)


def delete_orphan_user_memory(valid_account_ids: list[str], *, apply: bool = False) -> int:
    """Hesabı artık olmayan kullanıcı hafızası kayıtlarını sayar ya da siler.

    `account_key` taşıyan ama sahibi (profil) kalmamış kayıtlar silinmiş hesabın artığıdır.
    `account_key`'i olmayan eski kayıtlar buraya girmez; onları süre sınırı temizler.
    """
    import chromadb

    client = chromadb.PersistentClient(path=CHROMA_DIR)
    names = {getattr(c, "name", str(c)) for c in client.list_collections()}
    if "kullanici_hafizasi" not in names:
        return 0
    collection = client.get_collection("kullanici_hafizasi")
    gecerli = {build_account_memory_key(a) for a in valid_account_ids}
    matches = collection.get(include=["metadatas"])
    yetim = [
        kayit_id
        for kayit_id, meta in zip(matches.get("ids") or [], matches.get("metadatas") or [])
        if (meta or {}).get("account_key") and meta["account_key"] not in gecerli
    ]
    if apply and yetim:
        collection.delete(ids=yetim)
    return len(yetim)


def hafizadakini_getir(kullanici_id: str, mesaj: str, k_adet: int = 3) -> list[str]:
    if not _is_memory_namespace(kullanici_id):
        return []
    if _vector_db is None and _baska_iplik_yukluyor():  # Görev 84: model ısınıyor; kişiselleştirme bağlamı güvenlik kapısı değil → beklemeden boş
        logger.info("event=hafiza_atlandi component=memory neden=model_yukleniyor")
        return []
    try:
        vector_db = _get_vector_db()
    except Exception as e:
        log_failure(logger, "memory_initialize", e, component="memory")
        return []

    try:
        sonuclar = vector_db.similarity_search(
            query=mesaj, 
            k=k_adet,
            filter={"kullanici_id": kullanici_id}
        )
    except Exception as e:
        log_failure(logger, "memory_search", e, component="memory")
        return []
        
    return [doc.page_content for doc in sonuclar]

class ClinicalEvidence(str):
    def __new__(cls, content):
        obj = super().__new__(cls, content)
        obj.citations = []
        obj.evidence_policy = "official_scoped_only"
        obj.review_required = True
        obj.clinical_review_status = "not_established"
        # Sorgu yapılamadıysa (istisna) "eşleşme yok"tan ayrı, açık durum: çağıran bunu sessiz boşluk sanmaz.
        obj.kanit_alinamadi = False
        obj.hata_turu = ""
        return obj

def klinik_bilgi_getir(sorgu: str, k_adet: int = 3) -> str:
    global _klinik_db, _official_klinik_db
    if _embeddings is None and _baska_iplik_yukluyor():  # Görev 84: beklemeden fail-closed (kanıt alınamadı ≠ eşleşme yok)
        logger.info("event=klinik_kanit_atlandi component=memory neden=model_yukleniyor")
        sonuc = ClinicalEvidence("")
        sonuc.kanit_alinamadi = True
        sonuc.hata_turu = "ModelYukleniyor"
        return sonuc
    try:
        from langchain_chroma import Chroma

        if _klinik_db is None:
            _klinik_db = Chroma(
                collection_name=settings.CLINICAL_RAG_COLLECTION,
                embedding_function=_get_embeddings(),
                persist_directory=CHROMA_DIR,
            )
        if _official_klinik_db is None:
            _official_klinik_db = Chroma(
                collection_name=settings.CLINICAL_OFFICIAL_RAG_COLLECTION,
                embedding_function=_get_embeddings(),
                persist_directory=CHROMA_DIR,
            )
        
        candidate_count = max(k_adet * 10, 40)
        ham_sonuclar = _klinik_db.similarity_search_with_score(query=sorgu, k=candidate_count)
        if _official_klinik_db._collection.count() > 0:
            ham_sonuclar.extend(
                _official_klinik_db.similarity_search_with_score(query=sorgu, k=candidate_count)
            )
        sonuclar = filter_retrieval_results(
            sorgu,
            ham_sonuclar,
            limit=k_adet,
            evidence_context="health_claim",
        )
        if not sonuclar:
            return ClinicalEvidence("")
            
        birlestirilmis_metin = "\n\n--- KLİNİK KAYNAK ---\n"
        citations = []
        for result in sonuclar:
            doc = result.document
            score = result.distance
            kaynak = doc.metadata.get("source", "Bilinmeyen Kaynak")
            kaynak_adi = os.path.basename(kaynak)
            page = doc.metadata.get("page_label") or doc.metadata.get("page")
            page_label = f", sayfa {page}" if page is not None else ""
            birlestirilmis_metin += f"[{kaynak_adi}{page_label}]:\n{doc.page_content}\n\n"
            citations.append({
                "source_id": f"{kaynak_adi}{page_label}",
                "title": kaynak_adi,
                "page": page,
                "similarity_score": score,
                "lexical_score": result.lexical_score,
                "matched_terms": list(result.matched_terms),
                "evidence_span": doc.page_content[:200],
                "authority": doc.metadata.get("authority"),
                "authority_tier": doc.metadata.get("authority_tier", 3),
                "source_role": doc.metadata.get("source_role"),
                "source_url": doc.metadata.get("source_url"),
                "scope_version": doc.metadata.get("scope_version"),
                "file_sha256": doc.metadata.get("file_sha256"),
                "registry_source_id": doc.metadata.get("registry_source_id"),
                "verification_status": "source_verified",
                "clinical_review_status": "pending",
                "review_required": True,
            })
            
        result = ClinicalEvidence(birlestirilmis_metin)
        result.citations = citations
        result.clinical_review_status = "pending"
        return result
    except Exception as e:
        log_failure(logger, "clinical_evidence_search", e, component="memory")
        sonuc = ClinicalEvidence("")
        sonuc.kanit_alinamadi = True
        sonuc.hata_turu = type(e).__name__
        return sonuc
