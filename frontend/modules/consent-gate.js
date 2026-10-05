/**
 * CureMenu - KVKK rıza ekranı (Görev 21c)
 *
 * Tek bileşen üç yerde kullanılır: kayıttan sonra (profil oluşturmadan ÖNCE), girişte güncel rızası
 * olmayan hesapta ve herhangi bir istek 403 consent_required döndürdüğünde. Kutular ÖNCEDEN İŞARETLİ
 * DEĞİLDİR. Metinler sunucudan sürümüyle gelir ve yalnızca DOMPurify'dan geçmiş olarak gösterilir;
 * etiketler textContent ile yazılır.
 */
(function () {
    const API = window.API || '';
    const ETIKET = {
        aydinlatma_okundu: { zorunlu: true, sayfa: 'aydinlatma', baslik: 'Aydınlatma Metni', link: '/aydinlatma' },
        kullanim_kosullari: { zorunlu: true, sayfa: 'kullanim-kosullari', baslik: 'Kullanım Koşulları', link: '/kullanim-kosullari' },
        saglik: { zorunlu: true, sayfa: 'riza-saglik', baslik: 'Açık Rıza — Sağlık Verileri' },
        yurtdisi: { zorunlu: false, sayfa: 'riza-yurtdisi', baslik: 'Açık Rıza — Yurt Dışına Aktarım' },
    };
    const KUTU_METNI = {
        aydinlatma_okundu: 'Aydınlatma Metni’ni okudum.',
        kullanim_kosullari: 'Kullanım Koşulları’nı kabul ediyorum; hekim veya diyetisyen tavsiyesinin yerini tutmadığını biliyorum.',
        saglik: 'Sağlık verilerimin işlenmesine açık rıza veriyorum.',
        yurtdisi: 'Verilerimin yapay zekâ hizmeti için yurt dışına aktarılmasına açık rıza veriyorum. (İsteğe bağlı)',
    };
    const ACIKLAMA = {
        saglik: 'Hastalık, ilaç, alerji, vücut ölçüsü ve tahlil bilgilerin yalnızca sana kişiselleştirilmiş beslenme bilgisi, plan ve uyarı sunmak için işlenir. Bu rıza olmadan profil oluşturulamaz.',
        yurtdisi: 'CureBot, plan üretimi, fotoğraf ve tahlil okuma Google Gemini hizmetini kullanır; adın ve e-postan gönderilmez.',
    };
    const KAPALI_BILGISI = 'CureBot, plan üretimi, fotoğraf ve tahlil okuma kapalı olacak.';
    const GERI_ALMA_METNI = {
        yurtdisi: 'Yurt dışı aktarım rızasını geri alırsan CureBot, plan üretimi, fotoğraf ve tahlil okuma kapanır. Profilin ve kayıtlı planların silinmez.',
        saglik: 'Sağlık verisi rızasını geri alırsan kişiselleştirilmiş tüm özellikler kapanır: profilin, planların ve önerilerin kullanılamaz. Kayıtlı verilerin sunucuda kalır.',
    };

    let acikDialog = null;
    let kontrolDevam = false; // açılış kontrolü sürerken 403'lerin ikinci ekran açması engellenir
    let acikIstek = false; // dialog kurulana kadar (durum() beklenirken) ikinci bir ekran açılmasın

    function el(etiket, ozellikler, ...cocuklar) {
        const dugum = document.createElement(etiket);
        for (const [anahtar, deger] of Object.entries(ozellikler || {})) {
            if (anahtar === 'class') dugum.className = deger;
            else if (anahtar === 'text') dugum.textContent = deger;
            else dugum.setAttribute(anahtar, deger);
        }
        cocuklar.forEach((c) => c && dugum.append(c));
        return dugum;
    }

    async function json(url, secenekler) {
        const yanit = await fetch(API + url, { credentials: 'include', ...secenekler });
        let veri = null;
        try { veri = await yanit.json(); } catch (_) { veri = null; }
        return { yanit, veri };
    }

    function guvenliMetin(markdown) {
        try {
            if (window.marked && window.DOMPurify) return window.DOMPurify.sanitize(window.marked.parse(String(markdown)));
        } catch (_) { /* düz metne düş */ }
        return null;
    }

    async function durum() {
        const { yanit, veri } = await json('/api/consent');
        return yanit.ok ? veri : null;
    }

    async function riza_gonder(tur, surum, granted, kaynak) {
        const govde = (s) => JSON.stringify({ consent_type: tur, version: s, granted, source: kaynak });
        let { yanit, veri } = await json('/api/consent', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: govde(surum) });
        if (yanit.status === 409 && veri && veri.guncel_surum) { // metin güncellendi: güncel sürümle bir kez daha
            ({ yanit, veri } = await json('/api/consent', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: govde(veri.guncel_surum) }));
        }
        return yanit.ok;
    }

    function metinBolumu(tur) {
        const bilgi = ETIKET[tur];
        const icerik = el('div', { class: 'mt-2 max-h-56 overflow-y-auto rounded border border-slate-200 bg-slate-50 p-3 text-sm leading-6', tabindex: '0' });
        const ozet = el('summary', { class: 'cursor-pointer text-sm font-semibold underline', text: `${bilgi.baslik}: metnin tamamını oku` });
        const bolum = el('details', { class: 'mt-2' }, ozet, icerik);
        let yuklendi = false;
        bolum.addEventListener('toggle', async () => {
            if (!bolum.open || yuklendi) return;
            yuklendi = true;
            icerik.textContent = 'Yükleniyor...';
            const { yanit, veri } = await json(`/api/legal/${bilgi.sayfa}`);
            if (!yanit.ok || !veri) { icerik.textContent = 'Metin yüklenemedi.'; yuklendi = false; return; }
            const html = guvenliMetin(veri.metin);
            const surum = el('p', { class: 'mb-2 text-xs text-slate-600', text: `Sürüm: ${veri.surum} · Yürürlük tarihi: ${veri.yururluk}${veri.durum === 'taslak' ? ' · TASLAK' : ''}` });
            const govde = el('div', {});
            if (html !== null) govde.innerHTML = html; else govde.textContent = veri.metin;
            icerik.replaceChildren(surum, govde);
        });
        return bolum;
    }

    function kapatDialog(dialog) {
        if (dialog.open) dialog.close();
        dialog.remove();
        if (acikDialog === dialog) acikDialog = null;
        acikIstek = false;
    }

    function dialogKur(baslik, engelleyici) {
        const basligi = el('h2', { id: 'cmRizaBaslik', class: 'text-xl font-bold', text: baslik });
        const dialog = el('dialog', {
            class: 'w-[min(40rem,94vw)] rounded-lg bg-white p-6 text-slate-900 shadow-xl',
            'aria-labelledby': 'cmRizaBaslik',
        }, basligi);
        if (engelleyici) dialog.addEventListener('cancel', (olay) => olay.preventDefault()); // Esc ile kapanmaz
        document.body.append(dialog);
        acikDialog = dialog;
        return dialog;
    }

    /**
     * turler: gösterilecek rıza türleri; engelleyici: true ise iptal yoktur.
     * Çözüm: tüm zorunlu türler verildiyse true, kullanıcı vazgeçtiyse false.
     */
    async function ac({ turler, engelleyici = false, kaynak = 'ayarlar', baslik = 'Gizlilik ve rıza' }) {
        if (acikDialog || acikIstek) return false;
        acikIstek = true;
        const guncel = await durum();
        if (!guncel) { acikIstek = false; return false; }
        return new Promise((coz) => {
            const dialog = dialogKur(baslik, engelleyici);
            const kutular = {};
            const hata = el('p', { class: 'mt-3 text-sm font-semibold text-red-700', role: 'alert' });
            const kaydet = el('button', { type: 'button', class: 'rounded-lg bg-teal-800 px-5 py-2 font-bold text-white disabled:opacity-40', id: 'cmRizaKaydet', text: 'Kaydet ve devam et' });
            const form = el('form', { method: 'dialog', class: 'mt-4 space-y-4' });
            turler.forEach((tur) => {
                const bilgi = ETIKET[tur];
                const id = `cmRiza_${tur}`;
                const kutu = el('input', { type: 'checkbox', id, class: 'mt-1 h-5 w-5' }); // önceden işaretli DEĞİL
                kutu.checked = false;
                kutular[tur] = kutu;
                const etiket = el('label', { for: id, class: 'font-semibold', text: KUTU_METNI[tur] });
                const satir = el('div', { class: 'flex items-start gap-3' }, kutu, el('div', {}, etiket));
                const kutuAlani = el('div', { class: 'rounded border border-slate-200 p-3' }, satir);
                if (bilgi.link) {
                    kutuAlani.append(el('a', { href: bilgi.link, target: '_blank', rel: 'noopener', class: 'mt-1 inline-block text-sm underline', text: `${bilgi.baslik}’ni aç` }));
                }
                if (ACIKLAMA[tur]) kutuAlani.append(el('p', { class: 'mt-1 text-sm text-slate-600', text: ACIKLAMA[tur] }));
                if (tur === 'yurtdisi') {
                    const kapali = el('p', { class: 'mt-1 text-sm font-semibold text-amber-800', role: 'status', text: KAPALI_BILGISI });
                    kutu.addEventListener('change', () => { kapali.hidden = kutu.checked; });
                    kutuAlani.append(kapali);
                }
                kutuAlani.append(metinBolumu(tur));
                form.append(kutuAlani);
            });
            const zorunlular = turler.filter((t) => ETIKET[t].zorunlu);
            const senkron = () => { kaydet.disabled = !zorunlular.every((t) => kutular[t].checked); };
            Object.values(kutular).forEach((k) => k.addEventListener('change', senkron));
            senkron();

            const iptal = engelleyici ? null : el('button', { type: 'button', class: 'rounded-lg border border-slate-300 px-5 py-2 font-bold', text: 'Şimdi değil' });
            kaydet.addEventListener('click', async () => {
                kaydet.disabled = true;
                hata.textContent = '';
                try {
                    for (const tur of turler) {
                        if (!kutular[tur].checked) continue;
                        const ok = await riza_gonder(tur, guncel.guncel_surumler[tur], true, kaynak);
                        if (!ok) throw new Error('kayit');
                    }
                } catch (_) {
                    hata.textContent = 'Rızanız kaydedilemedi. Lütfen tekrar deneyin.';
                    senkron();
                    return;
                }
                kapatDialog(dialog);
                window.dispatchEvent(new CustomEvent('cm-consent-changed'));
                coz(true);
            });
            if (iptal) iptal.addEventListener('click', () => { kapatDialog(dialog); coz(false); });
            form.append(hata, el('div', { class: 'flex justify-end gap-3' }, iptal, kaydet));
            dialog.append(form);
            dialog.showModal();
            const ilk = Object.values(kutular)[0];
            if (ilk) ilk.focus();
        });
    }

    // Girişte / sayfa açılışında: zorunlu rızalardan biri güncel sürümde yoksa kapatılamayan ekran açılır.
    async function zorunluKontrol() {
        kontrolDevam = true;
        try {
            const guncel = await durum();
            if (!guncel) return;
            const eksik = guncel.eksik_zorunlu || [];
            if (!eksik.length) return;
            const turler = [...eksik];
            if (!guncel.yurtdisi_gecerli) turler.push('yurtdisi');
            await ac({ turler, engelleyici: true, kaynak: 'ayarlar', baslik: 'Devam etmeden önce' });
        } finally {
            kontrolDevam = false;
        }
    }

    function onay(baslik, metin, onayEtiketi) {
        return new Promise((coz) => {
            if (acikDialog) { coz(false); return; }
            acikIstek = true;
            const dialog = dialogKur(baslik, false);
            const bitir = (sonuc) => { kapatDialog(dialog); coz(sonuc); };
            dialog.addEventListener('cancel', () => coz(false));
            dialog.append(
                el('p', { class: 'mt-3 text-sm leading-6', text: metin }),
                el('div', { class: 'mt-5 flex justify-end gap-3' },
                    Object.assign(el('button', { type: 'button', class: 'rounded-lg border border-slate-300 px-5 py-2 font-bold', text: 'Vazgeç' }), { onclick: () => bitir(false) }),
                    Object.assign(el('button', { type: 'button', class: 'rounded-lg bg-red-700 px-5 py-2 font-bold text-white', text: onayEtiketi }), { onclick: () => bitir(true) }),
                ),
            );
            dialog.showModal();
        });
    }

    async function geriAl(tur) {
        const guncel = await durum();
        if (!guncel) return false;
        const evet = await onay('Rızayı geri al', GERI_ALMA_METNI[tur], 'Rızamı geri al');
        if (!evet) return false;
        const ok = await riza_gonder(tur, guncel.guncel_surumler[tur], false, 'ayarlar');
        if (!ok) return false;
        window.dispatchEvent(new CustomEvent('cm-consent-changed'));
        if (tur === 'saglik') {
            const sil = await onay('Verilerinizi silmek ister misiniz?', 'Sağlık rızanı geri aldın. Verilerin sunucuda duruyor; istersen hesabını ve tüm verilerini şimdi silebilirsin.', 'Hesap silme bölümüne git');
            if (sil) {
                const hedef = document.getElementById('privacyDeleteBtn') || document.getElementById('privacyPanel');
                hedef?.scrollIntoView?.({ block: 'center' });
                document.getElementById('privacyDeletePassword')?.focus();
            }
        }
        return true;
    }

    // api-client: bir istek 403 consent_required döndürdüğünde eksik türler için ekranı açar.
    function istendi(eksik) {
        const turler = (eksik || []).filter((t) => ETIKET[t]);
        if (!turler.length || acikDialog || acikIstek || kontrolDevam) return;
        ac({ turler, engelleyici: false, kaynak: 'ayarlar', baslik: 'Bu özellik için rıza gerekli' });
    }

    // Tek bir rızayı güncel sürümüyle kaydeder (kayıt ekranındaki iki zorunlu onay için).
    async function ver(tur, kaynak) {
        const guncel = await durum();
        return guncel ? riza_gonder(tur, guncel.guncel_surumler[tur], true, kaynak) : false;
    }

    window.ConsentGate = { durum, ac, ver, zorunluKontrol, geriAl, istendi, ETIKET };
})();
