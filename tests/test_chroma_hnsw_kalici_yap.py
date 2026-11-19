"""Mevcut küçük Chroma koleksiyonunu HNSW'si diske yazılacak biçimde yeniden kurar; veri aynen taşınır.

Kaynak: `scripts/chroma_hnsw_kalici_yap.py` (kullanici_hafizasi gibi başka kaynağı olmayan koleksiyon için:
yedek → dışa aktar → sil → eşikli oluştur → aynı vektörlerle geri yükle → doğrula). Yeniden gömme YOK.
"""
import os
import sqlite3

import chromadb
import pytest

from scripts.chroma_hnsw_kalici_yap import calistir
from src.memory import HNSW_KALICI_METADATA


def _vektor_dizini(kok, ad):
    baglanti = sqlite3.connect(f"file:{kok / 'chroma.sqlite3'}?mode=ro", uri=True)
    try:
        sid = baglanti.execute(
            "SELECT s.id FROM segments s JOIN collections c ON c.id = s.collection WHERE c.name = ? AND s.scope = 'VECTOR'",
            (ad,),
        ).fetchone()[0]
    finally:
        baglanti.close()
    return kok / sid


@pytest.fixture()
def kok(tmp_path):
    istemci = chromadb.PersistentClient(path=str(tmp_path / "chroma"))
    kol = istemci.create_collection("hafiza")  # varsayılan eşik: diske yazılmaz
    for i in range(0, 45, 15):
        kol.add(
            ids=[f"id{j}" for j in range(i, i + 15)],
            embeddings=[[((j * 7 + k) % 11) / 11.0 for k in range(16)] for j in range(i, i + 15)],
            documents=[f"belge {j}" for j in range(i, i + 15)],
            metadatas=[{"hesap": f"h{j % 3}", "n": j} for j in range(i, i + 15)],
        )
    del istemci
    return tmp_path / "chroma"


def test_sorun_onkosulu_varsayilan_koleksiyon_diske_yazilmamis(kok):
    assert "index_metadata.pickle" not in os.listdir(_vektor_dizini(kok, "hafiza"))


def test_kuru_calistirma_degistirmez(kok, tmp_path):
    rapor = calistir(str(kok), "hafiza", apply=False, yedek_dizini=str(tmp_path / "yedek"))
    assert rapor["gerekli"] is True and rapor["yedek"] is None
    assert "index_metadata.pickle" not in os.listdir(_vektor_dizini(kok, "hafiza"))


def test_apply_veriyi_aynen_tasir_ve_diske_yazdirir(kok, tmp_path):
    onceki = chromadb.PersistentClient(path=str(kok)).get_collection("hafiza").get(include=["documents", "metadatas", "embeddings"])
    rapor = calistir(str(kok), "hafiza", apply=True, yedek_dizini=str(tmp_path / "yedek"))
    assert rapor["yeniden_kuruldu"] is True and rapor["adet"] == 45
    assert (tmp_path / "yedek").is_dir() and any((tmp_path / "yedek").iterdir())

    assert "index_metadata.pickle" in os.listdir(_vektor_dizini(kok, "hafiza"))
    kol = chromadb.PersistentClient(path=str(kok)).get_collection("hafiza")
    assert kol.metadata["hnsw:sync_threshold"] == HNSW_KALICI_METADATA["hnsw:sync_threshold"]
    sonraki = kol.get(include=["documents", "metadatas", "embeddings"])
    sirala = lambda g: sorted(range(len(g["ids"])), key=lambda i: g["ids"][i])  # noqa: E731
    a, b = sirala(onceki), sirala(sonraki)
    assert [onceki["ids"][i] for i in a] == [sonraki["ids"][i] for i in b]
    assert [onceki["documents"][i] for i in a] == [sonraki["documents"][i] for i in b]
    assert [onceki["metadatas"][i] for i in a] == [sonraki["metadatas"][i] for i in b]
    for i, j in zip(a, b):
        assert list(onceki["embeddings"][i]) == pytest.approx(list(sonraki["embeddings"][j]), abs=1e-6)
    sonuc = kol.query(query_embeddings=[[0.5] * 16], n_results=3)
    assert len(sonuc["ids"][0]) == 3


def test_tekrar_calistirma_no_op_ve_yedeksiz(kok, tmp_path):
    calistir(str(kok), "hafiza", apply=True, yedek_dizini=str(tmp_path / "y1"))
    ikinci = calistir(str(kok), "hafiza", apply=True, yedek_dizini=str(tmp_path / "y2"))
    assert ikinci["gerekli"] is False and ikinci["yeniden_kuruldu"] is False and ikinci["yedek"] is None
    assert not (tmp_path / "y2").exists()


def test_olmayan_koleksiyon_acik_hata(kok, tmp_path):
    with pytest.raises(ValueError):
        calistir(str(kok), "yok_boyle", apply=True, yedek_dizini=str(tmp_path / "y"))
