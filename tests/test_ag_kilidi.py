"""Test ağ kilidinin kendisi: gerçek LLM istemcisi ve dış socket anında hata, yutulsa bile kırmızı.

`_test_ag_kilidi` ihlal listesini verir; bu testler girişimi doğruladıktan sonra listeyi
temizler ki kendi teardown'ları kırmızı olmasın.
"""
import socket

import pytest


def test_gercek_llm_istemcisi_kurulamaz(_test_ag_kilidi):
    import src.llm as llm

    with pytest.raises(RuntimeError, match="test ağa çıkamaz"):
        llm.build_llm("gemini-3.1-flash-lite")
    assert _test_ag_kilidi == ["build_llm"]
    _test_ag_kilidi.clear()


def test_yutulan_llm_girisimi_de_kaydedilir(_test_ag_kilidi):
    """Ürün kodu hatayı yutsa bile girişim kayıtlıdır ve teardown testi düşürür."""
    import src.llm as llm

    try:
        llm.invoke_with_model_fallback("merhaba")
    except Exception:
        pass  # fail-open bir çağıranın yapacağı gibi
    assert "build_llm" in _test_ag_kilidi
    _test_ag_kilidi.clear()


def test_dis_socket_baglantisi_kurulamaz(_test_ag_kilidi):
    with pytest.raises(RuntimeError, match="test ağa çıkamaz"):
        socket.create_connection(("93.184.216.34", 80), timeout=1)
    assert _test_ag_kilidi and _test_ag_kilidi[0].startswith("socket:")
    _test_ag_kilidi.clear()


def test_dis_host_adi_cozumlenemez(_test_ag_kilidi):
    """Windows asyncio (Proactor) connect yamasını atlar; ad çözümlemesi yine yakalanır."""
    with pytest.raises(RuntimeError, match="test ağa çıkamaz"):
        socket.getaddrinfo("example.com", 443)
    assert _test_ag_kilidi == ["dns:example.com"]
    _test_ag_kilidi.clear()


def test_asyncio_dis_baglanti_yakalanir(_test_ag_kilidi):
    import asyncio

    async def _baglan():
        await asyncio.open_connection("example.com", 443)

    with pytest.raises(RuntimeError, match="test ağa çıkamaz"):
        asyncio.run(_baglan())
    assert "dns:example.com" in _test_ag_kilidi
    _test_ag_kilidi.clear()


def test_localhost_serbest(_test_ag_kilidi):
    sunucu = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sunucu.bind(("127.0.0.1", 0))
    sunucu.listen(1)
    istemci = socket.create_connection(sunucu.getsockname(), timeout=1)
    istemci.close()
    sunucu.close()
    assert _test_ag_kilidi == []
