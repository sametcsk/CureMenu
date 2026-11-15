(function() {
    const CONFIRM_PHRASE = 'hesabımı sil';
    // API sözleşmesi değişmedi: istekte hâlâ confirmation: "DELETE" gider.
    const API_CONFIRMATION = 'DELETE';
    const phraseOk = (v) => v.trim().toLocaleLowerCase('tr-TR') === CONFIRM_PHRASE;

    const $ = (id) => document.getElementById(id);
    const say = (id, text) => { const el = $(id); if (el) el.textContent = text; };
    const COK_DENEME = 'Çok fazla deneme yaptın; bir süre sonra tekrar dene.';

    // Görev 72 K7a: 401 yalnız oturum (erişim jetonu bitti, ör. sayfa 15+ dk açık) → bir kez yenile ve aynı isteği
    // tekrarla. Yanlış şifre 403 + code `sifre_hatali` döner ve TEKRARLANMAZ (saatlik hak yanmaz).
    async function oturumluIstek(yol, secenekler = {}) {
        const istek = () => fetch((window.API || '') + yol, { credentials: 'include', ...secenekler });
        let res = await istek();
        if (res.status === 401 && typeof refreshAccessToken === 'function' && await refreshAccessToken()) {
            res = await istek();
        }
        return res;
    }

    async function sifreHatasiMi(res) {
        if (res.status !== 403) return false;
        try { return (await res.clone().json()).code === 'sifre_hatali'; } catch (_) { return false; }
    }

    const OTURUM_BITTI = 'Oturumun sona erdi; lütfen yeniden giriş yap.';

    async function downloadMyData() {
        const btn = $('privacyExportBtn');
        btn.disabled = true;
        say('privacyExportMsg', 'Hazırlanıyor...');
        try {
            const res = await oturumluIstek('/api/account/export');
            if (res.status === 429) { say('privacyExportMsg', 'Saatte en fazla 3 kez indirebilirsin. Biraz sonra tekrar dene.'); return; }
            if (!res.ok) { say('privacyExportMsg', 'Veriler indirilemedi. Biraz sonra tekrar dene.'); return; }
            const blob = new Blob([JSON.stringify(await res.json(), null, 2)], { type: 'application/json' });
            const url = URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = url;
            a.download = 'curemenu-verilerim.json';
            document.body.appendChild(a);
            a.click();
            a.remove();
            URL.revokeObjectURL(url);
            say('privacyExportMsg', 'Dosya indirildi.');
        } catch (_) {
            say('privacyExportMsg', 'Bağlantı kurulamadı. Biraz sonra tekrar dene.');
        } finally {
            btn.disabled = false;
        }
    }

    async function saveContact() {
        const btn = $('contactSaveBtn');
        const email = $('contactEmail').value.trim();
        const kullanici_adi = $('contactName').value.trim();
        if (!email && !kullanici_adi) { say('contactMsg', 'E-posta veya hesap adı gir.'); return; }
        btn.disabled = true;
        say('contactMsg', '');
        try {
            const body = { sifre: $('contactPassword').value };
            if (email) body.email = email;
            if (kullanici_adi) body.kullanici_adi = kullanici_adi;
            const res = await oturumluIstek('/api/account/contact', {
                method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
            });
            if (await sifreHatasiMi(res)) { say('contactMsg', 'Şifre doğrulanamadı.'); return; }  // sifre_hatali
            if (res.status === 401) { say('contactMsg', OTURUM_BITTI); return; }
            if (res.status === 429) { say('contactMsg', COK_DENEME); return; }
            if (res.status === 409) { say('contactMsg', 'Bu e-posta adresi başka bir hesapta kayıtlı.'); return; }
            if (res.status === 422) { say('contactMsg', 'Girdiğin bilgiyi kontrol et.'); return; }
            if (!res.ok) { say('contactMsg', 'Güncellenemedi. Biraz sonra tekrar dene.'); return; }
            if (kullanici_adi) localStorage.setItem('cm_kullanici_adi', kullanici_adi);
            $('contactPassword').value = '';
            say('contactMsg', 'Bilgilerin güncellendi.');
        } catch (_) {
            say('contactMsg', 'Bağlantı kurulamadı.');
        } finally {
            btn.disabled = false;
        }
    }

    async function changePassword() {
        const btn = $('pwChangeBtn');
        const eski = $('pwOld').value, yeni = $('pwNew').value;
        if (eski.length < 1 || yeni.length < 6) { say('pwMsg', 'Mevcut şifreni ve en az 6 karakterli yeni şifreyi gir.'); return; }
        if (yeni !== $('pwNew2').value) { say('pwMsg', 'Yeni şifreler aynı değil.'); return; }
        if (yeni === eski) { say('pwMsg', 'Yeni şifre eskisinden farklı olmalı.'); return; }
        btn.disabled = true;
        say('pwMsg', '');
        try {
            const res = await oturumluIstek('/api/account/password', {
                method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ eski_sifre: eski, yeni_sifre: yeni }),
            });
            if (await sifreHatasiMi(res)) { say('pwMsg', 'Mevcut şifre doğrulanamadı.'); return; }  // sifre_hatali
            if (res.status === 401) { say('pwMsg', OTURUM_BITTI); return; }
            if (res.status === 422) { say('pwMsg', 'Yeni şifre en az 6 karakter olmalı ve eskisinden farklı olmalı.'); return; }
            if (res.status === 429) { say('pwMsg', COK_DENEME); return; }
            if (!res.ok) { say('pwMsg', 'Şifre değiştirilemedi. Biraz sonra tekrar dene.'); return; }
            ['pwOld', 'pwNew', 'pwNew2'].forEach(id => { $(id).value = ''; });
            say('pwMsg', 'Şifren değiştirildi. Diğer cihazlardaki oturumların kapandı.');
        } catch (_) {
            say('pwMsg', 'Bağlantı kurulamadı.');
        } finally {
            btn.disabled = false;
        }
    }

    function syncDeleteButton() {
        $('privacyDeleteBtn').disabled =
            !phraseOk($('privacyDeleteConfirm').value) ||$('privacyDeletePassword').value.length < 6;
    }

    async function deleteMyAccount() {
        const btn = $('privacyDeleteBtn');
        let silindi = false;
        btn.disabled = true;
        say('privacyDeleteMsg', '');
        try {
            const res = await oturumluIstek('/api/account', {
                method: 'DELETE',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ sifre: $('privacyDeletePassword').value, confirmation: API_CONFIRMATION }),
            });
            if (await sifreHatasiMi(res)) { say('privacyDeleteMsg', 'Şifre doğrulanamadı.'); return; }  // sifre_hatali
            if (res.status === 401) { say('privacyDeleteMsg', OTURUM_BITTI); return; }
            if (res.status === 429) { say('privacyDeleteMsg', 'Silme denemesi sınırına ulaştın (saatte 3). Hesabın silinmedi; bir saat sonra tekrar dene.'); return; }
            if (!res.ok) { say('privacyDeleteMsg', 'Hesap silinemedi; hafıza kayıtların silinmiş olabilir. Biraz sonra tekrar dene.'); return; }
            // Görev 62: başarı panelde görünür, sonra yönlendirme (önceden mesajsız çıkış "ne oldu?" bırakıyordu).
            silindi = true;
            $('privacyDeleteMsg').className = 'text-sm text-emerald-700';
            say('privacyDeleteMsg', 'Hesabın ve verilerin silindi. Giriş sayfasına yönlendiriliyorsun…');
            setTimeout(() => window.AuthManager.logout('/giris'), 2500);
        } catch (_) {
            say('privacyDeleteMsg', 'Bağlantı kurulamadı; silme tamamlanmamış olabilir. Biraz sonra tekrar dene.');
        } finally {
            if (!silindi) syncDeleteButton();
        }
    }

    // --- KVKK rıza durumu (Görev 21c): tür, tarih, sürüm; sağlık ve yurt dışı rızası geri alınabilir ---
    const RIZA_SATIRLARI = [
        ['saglik', 'Sağlık verisi (açık rıza)', true],
        ['yurtdisi', 'Yurt dışına aktarım — yapay zekâ özellikleri (açık rıza)', true],
        ['aydinlatma_okundu', 'Aydınlatma Metni okundu', false],
        ['kullanim_kosullari', 'Kullanım Koşulları kabul edildi', false],
    ];

    function rizaMetni(bilgi) {
        if (!bilgi) return 'Verilmedi';
        const tarih = new Date(bilgi.created_at).toLocaleDateString('tr-TR', { day: 'numeric', month: 'long', year: 'numeric' });
        const durum = bilgi.granted ? (bilgi.gecerli ? 'Verildi' : 'Verildi (metin güncellendi, yeniden onay gerekli)') : 'Geri alındı';
        return `${durum} · ${tarih} · ${bilgi.version}`;
    }

    async function rizaListesiniYenile() {
        const liste = $('consentList');
        if (!liste || !window.ConsentGate) return;
        const durum = await window.ConsentGate.durum();
        if (!durum) { say('consentMsg', 'Rıza durumu alınamadı.'); return; }
        say('consentMsg', '');
        const satirlar = RIZA_SATIRLARI.map(([tur, baslik, geriAlinabilir]) => {
            const bilgi = (durum.durumlar || {})[tur];
            const metin = document.createElement('div');
            const b = document.createElement('strong');
            b.textContent = baslik;
            const d = document.createElement('div');
            d.className = 'text-sm text-on-surface-variant';
            d.dataset.consentStatus = tur;
            d.textContent = rizaMetni(bilgi);
            metin.append(b, d);
            const li = document.createElement('li');
            li.className = 'flex flex-wrap items-center justify-between gap-3';
            li.append(metin);
            const dugme = document.createElement('button');
            dugme.type = 'button';
            dugme.className = 'btn-secondary px-4 py-2 font-bold';
            if (bilgi && bilgi.gecerli && geriAlinabilir) {
                dugme.id = `consent-geri-al-${tur}`;
                dugme.textContent = 'Rızayı geri al';
                dugme.addEventListener('click', () => window.ConsentGate.geriAl(tur));
                li.append(dugme);
            } else if (!(bilgi && bilgi.gecerli)) {
                dugme.id = `consent-ver-${tur}`;
                dugme.textContent = 'Rıza ver';
                dugme.addEventListener('click', () => window.ConsentGate.ac({ turler: [tur], engelleyici: false, kaynak: 'ayarlar' }));
                li.append(dugme);
            }
            return li;
        });
        liste.replaceChildren(...satirlar);
    }

    function init() {
        if (!$('privacyPanel')) return;
        rizaListesiniYenile();
        window.addEventListener('cm-consent-changed', rizaListesiniYenile);
        $('privacyExportBtn').addEventListener('click', downloadMyData);
        $('contactSaveBtn').addEventListener('click', saveContact);
        $('pwChangeBtn').addEventListener('click', changePassword);
        $('privacyDeleteBtn').addEventListener('click', deleteMyAccount);
        $('privacyDeletePassword').addEventListener('input', syncDeleteButton);
        const confirm = $('privacyDeleteConfirm');
        confirm.addEventListener('input', syncDeleteButton);
    }

    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
    else init();
})();
