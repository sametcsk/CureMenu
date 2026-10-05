// Herkese açık hukuki metin sayfası: /aydinlatma, /gizlilik, /kullanim-kosullari
const sayfa = location.pathname.replace(/^\/+|\/+$/g, '');

function guvenliHtml(markdown) {
    return DOMPurify.sanitize(marked.parse(markdown), { USE_PROFILES: { html: true } });
}

async function yukle() {
    const baslik = document.getElementById('yasal-baslik');
    const bilgi = document.getElementById('yasal-bilgi');
    const govde = document.getElementById('yasal-metin');
    try {
        const yanit = await fetch(`/api/legal/${encodeURIComponent(sayfa)}`);
        if (!yanit.ok) throw new Error(String(yanit.status));
        const veri = await yanit.json();
        document.title = `CureMenu - ${veri.baslik}`;
        baslik.textContent = veri.baslik;
        const taslak = veri.durum === 'taslak' ? ' · TASLAK' : '';
        bilgi.textContent = `Sürüm: ${veri.surum} · Yürürlük tarihi: ${veri.yururluk}${taslak}`;
        govde.innerHTML = guvenliHtml(veri.metin);
    } catch (_hata) {
        baslik.textContent = 'Metin yüklenemedi';
        bilgi.textContent = '';
    }
}

yukle();
