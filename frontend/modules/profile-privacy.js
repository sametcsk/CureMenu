(function() {
    const CONFIRM_PHRASE = 'hesabımı sil';
    // API sözleşmesi değişmedi: istekte hâlâ confirmation: "DELETE" gider.
    const API_CONFIRMATION = 'DELETE';
    const phraseOk = (v) => v.trim().toLocaleLowerCase('tr-TR') === CONFIRM_PHRASE;

    const $ = (id) => document.getElementById(id);
    const say = (id, text) => { const el = $(id); if (el) el.textContent = text; };

    async function downloadMyData() {
        const btn = $('privacyExportBtn');
        btn.disabled = true;
        say('privacyExportMsg', 'Hazırlanıyor...');
        try {
            const res = await fetch((window.API || '') + '/api/account/export', { credentials: 'include' });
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
            const res = await fetch((window.API || '') + '/api/account/contact', {
                method: 'PUT', credentials: 'include',
                headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
            });
            if (res.status === 401) { say('contactMsg', 'Şifre doğrulanamadı.'); return; }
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

    function syncDeleteButton() {
        $('privacyDeleteBtn').disabled =
            !phraseOk($('privacyDeleteConfirm').value) ||$('privacyDeletePassword').value.length < 6;
    }

    async function deleteMyAccount() {
        const btn = $('privacyDeleteBtn');
        btn.disabled = true;
        say('privacyDeleteMsg', '');
        try {
            const res = await fetch((window.API || '') + '/api/account', {
                method: 'DELETE',
                credentials: 'include',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ sifre: $('privacyDeletePassword').value, confirmation: API_CONFIRMATION }),
            });
            if (res.status === 401) { say('privacyDeleteMsg', 'Şifre doğrulanamadı.'); return; }
            if (!res.ok) { say('privacyDeleteMsg', 'Hesap silinemedi. Hiçbir veri silinmedi, biraz sonra tekrar dene.'); return; }
            await window.AuthManager.logout('/giris');
        } catch (_) {
            say('privacyDeleteMsg', 'Bağlantı kurulamadı. Hiçbir veri silinmedi.');
        } finally {
            syncDeleteButton();
        }
    }

    function init() {
        if (!$('privacyPanel')) return;
        $('privacyExportBtn').addEventListener('click', downloadMyData);
        $('contactSaveBtn').addEventListener('click', saveContact);
        $('privacyDeleteBtn').addEventListener('click', deleteMyAccount);
        $('privacyDeletePassword').addEventListener('input', syncDeleteButton);
        const confirm = $('privacyDeleteConfirm');
        confirm.addEventListener('input', syncDeleteButton);
    }

    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
    else init();
})();
