"""Küçük klinik koleksiyonun HNSW dizini diske yazılır (Chroma varsayılanı 1000'in altında hiç yazmıyordu).

Kök: `hnsw:sync_threshold` varsayılan 1000; 395 parçalık `clinical_official_evidence_v1` diskte yalnız başlangıç
başlığıyla kaldı (index_metadata.pickle yok, link_lists.bin 0 bayt). Bu hâlde ikinci okuyucu oluşturulurken
"Error creating hnsw segment reader: Nothing found on disk" hatası alınıyordu.
"""
import os
import sqlite3

from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings

from src import ingest_rag
from src.config import settings


class _SahteGomme(Embeddings):
    def embed_documents(self, texts):
        return [self._v(t) for t in texts]

    def embed_query(self, text):
        return self._v(text)

    @staticmethod
    def _v(metin):
        tohum = sum(ord(c) for c in metin) % 97
        return [((tohum + i) % 13) / 13.0 for i in range(16)]


def test_kucuk_koleksiyonun_hnsw_dizini_diske_yazilir(tmp_path, monkeypatch):
    klasor = tmp_path / "kaynak"
    klasor.mkdir()
    sayfalar = [
        Document(page_content=f"Klinik kural {i}. " + "içerik " * 60, metadata={"source": "s.pdf", "page": i + 1})
        for i in range(40)
    ]
    monkeypatch.setattr(ingest_rag, "load_source_pages", lambda *a, **k: (sayfalar, []))
    monkeypatch.setattr(ingest_rag, "_get_embeddings", lambda: _SahteGomme())
    chroma_dizini = tmp_path / "chroma"
    monkeypatch.setattr(settings, "CHROMA_PERSIST_DIR", str(chroma_dizini))

    ozet = ingest_rag.build_collection(klasor, collection_name="kucuk_deneme", rebuild=True, manifest_path=tmp_path / "m.json")
    assert 0 < ozet["persisted_count"] < 1000  # varsayılan eşiğin altında

    baglanti = sqlite3.connect(f"file:{chroma_dizini / 'chroma.sqlite3'}?mode=ro", uri=True)
    try:
        segment = baglanti.execute(
            "SELECT s.id FROM segments s JOIN collections c ON c.id = s.collection "
            "WHERE c.name = 'kucuk_deneme' AND s.scope = 'VECTOR'"
        ).fetchone()[0]
    finally:
        baglanti.close()
    dosyalar = set(os.listdir(chroma_dizini / segment))
    assert "index_metadata.pickle" in dosyalar
    assert os.path.getsize(chroma_dizini / segment / "link_lists.bin") > 0
