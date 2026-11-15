/**
 * Günlük bütçe ekranları (Görev 23b): özet kartı ve haftalık eğilim; YALNIZ GÖSTERİM.
 * Ürün değişmezi (Görev 29): kullanıcı burada besin değeri girmez; atıştırmalık ve alışkanlık girişi kaldırıldı.
 *
 *   GET  /api/budget/today          GET  /api/budget/week
 *
 * Sayı burada ÜRETİLMEZ: her değer API'den gelir, yalnız biçimlenir. "Bilinmiyor" alanı 0 gösterilmez,
 * "yaklaşık" değerin başına "~" konur. Tüm metin textContent ile yazılır (innerHTML yok). Dil nötrdür:
 * aşım "hedefin X üzerinde" diye söylenir, telafi önerilmez.
 */
(function () {
    const METIN = Object.freeze({
        baslik: 'Günlük bütçem',
        bilinmiyor: 'bilinmiyor',
        veriYok: 'Veri henüz yok',
        taslakNotu: 'Sınırlar diyetisyen onayı bekliyor.',
        kaynakDiyetisyen: 'Diyetisyeninizin belirlediği sınır',
        kaynakTaslak: 'Taslak sınır',
        kaynakKayitli: 'Kaynaklı sınır',
        sinirYok: 'Sınır belirlenmedi',
        potasyumKBH: 'Sınır belirlenmedi — hekiminize danışın',
        altSinir: 'Bazı kalemlerin değeri bilinmediği için gerçek değer en az bu kadardır.',
        tuzBilinmiyor: 'bazı malzemelerin tuzu bilinmiyor',
        sodyumKesin: 'Sodyum bugün üst sınırın üzerinde (bilinen kısım bile sınırı aşıyor).',
        sodyumBilinmiyor: 'Sınırın aşılıp aşılmadığı bilinmiyor.',
        yukleniyor: 'Yükleniyor…',
        profilYok: 'Önce profilini oluştur; bütçe profil bilgilerine göre hesaplanır.',
        hata: 'Bütçe şu an gösterilemiyor. Birazdan tekrar dene.',
        riza: 'Bütçeyi görmek için sağlık verisi rızası gerekli.',
        haftaAsim: 'Bu hafta birkaç gün hedefin üzerine çıkıldı. CureBot ile konuşmak ister misin?',
        curebotAc: 'CureBot ile konuş',
        yurtdisiAciklama: 'CureBot, verilerin yurt dışındaki yapay zekâ hizmetiyle işlenmesi için açık rıza ister. Rıza vermeden de bütçeni kullanmaya devam edebilirsin.',
        rizaAc: 'Rıza ayarlarını aç',
        profilGuncelle: 'Profilimi güncelle',
    });
    // Sabit, nötr cümleler (Görev 23c): yalnız hangi dilimde yoğunlaştığını söyler; telafi/yargı yok.
    const DILIM_NOTU = Object.freeze({
        sabah: 'hedefin üzerine çıkılan günlerde tüketimin çoğu sabah diliminde.',
        ogle: 'hedefin üzerine çıkılan günlerde tüketimin çoğu öğle diliminde.',
        aksam: 'hedefin üzerine çıkılan günlerde tüketimin çoğu akşam diliminde.',
        ara: 'hedefin üzerine çıkılan günlerde tüketimin çoğu ara öğünlerde.',
    });

    const durum = { kimin: 'kendim' };
    const el = (id) => document.getElementById(id);

    function h(etiket, sinif, metin, ozellikler) {
        const n = document.createElement(etiket);
        if (sinif) n.className = sinif;
        if (metin != null) n.textContent = metin;
        Object.entries(ozellikler || {}).forEach(([k, v]) => n.setAttribute(k, v));
        return n;
    }

    function hataMetni(data, varsayilan) {
        const d = data && data.detail;
        if (typeof d === 'string') return d;
        if (d && typeof d.mesaj === 'string') return d.mesaj;
        if (d && typeof d.message === 'string') return d.message;
        return varsayilan;
    }

    async function api(yol, secenek) {
        try {
            const { res, data } = await safeFetchJson(`${API}/api/budget/${yol}`, secenek);
            return { res, data };
        } catch (_e) {
            return { res: null, data: null };
        }
    }


    // ── Biçimleme (değer API'den; null = bilinmiyor, asla 0 değil) ──
    const sayi = (v) => Math.round(Number(v)).toLocaleString('tr-TR');
    function kcal(v, yaklasik) {
        return v == null ? METIN.bilinmiyor : `${yaklasik ? '~' : ''}${sayi(v)} kcal`;
    }
    function mg(v, yaklasik) {
        return v == null ? METIN.bilinmiyor : `${yaklasik ? '~' : ''}${sayi(v)} mg`;
    }

    // Potasyum/fosfor tüketimi (API: {durum, tuketilen_mg, bilinmeyen_kalem, alt_sinir, yaklasik}). Bilinen değer yoksa "Veri henüz yok".
    function mineralMetni(blok, ust) {
        if (!blok || blok.durum === 'bilinmiyor' || blok.tuketilen_mg == null) return METIN.veriYok;
        let metin = `${blok.alt_sinir ? 'en az ' : ''}${mg(blok.tuketilen_mg, blok.yaklasik)}`;
        if (ust != null) metin += ` / ${mg(ust)}`;
        if (blok.bilinmeyen_kalem) metin += ` (${blok.bilinmeyen_kalem} kalemin değeri ${METIN.bilinmiyor})`;
        return metin;
    }

    // ── 1. Günlük özet kartı ──
    function halka(t, hedef, kalan) {
        const R = 52, C = 2 * Math.PI * R;
        const oran = hedef.kcal ? Math.min(1, Math.max(0, t.kalori / hedef.kcal)) : 0; // yalnız çizim; ekranda gösterilmez
        const ns = 'http://www.w3.org/2000/svg';
        const svg = document.createElementNS(ns, 'svg');
        svg.setAttribute('viewBox', '0 0 120 120');
        svg.setAttribute('class', 'h-32 w-32 shrink-0');
        svg.setAttribute('role', 'img');
        svg.setAttribute('aria-label',
            `Kalori: hedef ${kcal(hedef.kcal)}, tüketilen ${t.alt_sinir ? 'en az ' : ''}${kcal(t.kalori, t.yaklasik)}, `
            + (kalan.kalori == null ? 'kalan bilinmiyor' : `kalan ${kcal(kalan.kalori)}`));
        [['#e2ece9', C], ['#00897b', C * (1 - oran)]].forEach(([renk, offset], i) => {
            const c = document.createElementNS(ns, 'circle');
            c.setAttribute('cx', '60'); c.setAttribute('cy', '60'); c.setAttribute('r', String(R));
            c.setAttribute('fill', 'none'); c.setAttribute('stroke', renk); c.setAttribute('stroke-width', '10');
            if (i === 1) {
                c.setAttribute('stroke-dasharray', String(C));
                c.setAttribute('stroke-dashoffset', String(offset));
                c.setAttribute('stroke-linecap', 'round');
                c.setAttribute('transform', 'rotate(-90 60 60)');
            }
            svg.appendChild(c);
        });
        return svg;
    }

    function sodyumCubugu(t, hedef, asimi) {
        const s = hedef.sodyum_mg_ust;
        const kutu = h('div', 'min-w-0 basis-full flex-1 sm:basis-0');
        kutu.appendChild(h('p', 'text-sm font-bold', 'Sodyum'));
        const ust = s.deger;
        if (ust == null) {
            kutu.appendChild(h('p', 'text-sm text-on-surface-variant', METIN.sinirYok));
            return kutu;
        }
        // Bilinmeyen kalem varsa gösterilen sayı ALT SINIRDIR (API: sodyum_asimi.alt_sinir_mg); yoksa kesin toplam.
        const sa = asimi || {};
        const deger = sa.alt_sinir_mg != null ? sa.alt_sinir_mg : t.sodyum_mg;
        const oran = Math.min(100, Math.max(0, (deger / ust) * 100)); // yalnız çizim
        const cubuk = h('div', 'mt-1 h-3 w-full overflow-hidden rounded-full bg-surface-container-high', null, {
            role: 'progressbar', 'aria-label': 'Sodyum tüketimi', 'aria-valuemin': '0',
            'aria-valuemax': String(ust), 'aria-valuenow': String(deger),
            'aria-valuetext': `${sa.alt_sinir_mg != null ? 'en az ' : ''}${mg(deger)} / ${mg(ust)}`,
        });
        const dolgu = h('div', 'h-full rounded-full bg-primary');
        dolgu.style.width = `${oran}%`;
        cubuk.appendChild(dolgu);
        kutu.appendChild(cubuk);
        if (sa.alt_sinir_mg != null) {
            kutu.appendChild(h('p', 'mt-1 text-sm', `en az ${mg(sa.alt_sinir_mg)} / ${mg(ust)}`, { 'data-sodyum-alt-sinir': '' }));
            kutu.appendChild(h('p', 'text-xs text-on-surface-variant', `en az ${mg(sa.alt_sinir_mg)} — ${METIN.tuzBilinmiyor}`));
        } else {
            // Alt sınır alanı yoksa da bilinmeyen kalemli toplam "en az"dır (eski sözleşme korunur).
            kutu.appendChild(h('p', 'mt-1 text-sm', `${t.sodyum_alt_sinir || t.sodyum_bilinmeyen_kalem ? 'en az ' : ''}${mg(t.sodyum_mg)} / ${mg(ust)}`));
        }
        if (t.sodyum_bilinmeyen_kalem) {
            kutu.appendChild(h('p', 'text-xs text-on-surface-variant', `${t.sodyum_bilinmeyen_kalem} kalemin sodyumu ${METIN.bilinmiyor}.`));
        }
        if (sa.durum === 'kesin') {
            kutu.appendChild(h('p', 'text-sm font-bold', METIN.sodyumKesin, { 'data-sodyum-asim': 'kesin', role: 'status' }));
        } else if (sa.durum === 'bilinmiyor') {
            kutu.appendChild(h('p', 'text-xs text-on-surface-variant', METIN.sodyumBilinmiyor, { 'data-sodyum-asim': 'bilinmiyor' }));
        }
        // API etiketi: hangi hastalığın sınırı + durum (taslak/onaylı/diyetisyen). Yoksa eski genel etiket.
        const kaynak = (s.kaynak_etiketi && s.kaynak_etiketi.metin)
            || (s.kaynak_turu === 'diyetisyen' ? METIN.kaynakDiyetisyen : (s.taslak ? METIN.kaynakTaslak : METIN.kaynakKayitli));
        kutu.appendChild(h('p', 'text-xs text-on-surface-variant', kaynak, { 'data-sinir-kaynagi': '' }));
        return kutu;
    }

    function ozetCiz(d) {
        const kok = el('budgetSummary');
        kok.replaceChildren();
        const { hedef, tuketilen: t, kalan, asim } = d;
        const satir = h('div', 'flex flex-wrap items-center gap-6');
        if (hedef.kcal_belirlendi) {
            satir.appendChild(halka(t, hedef, kalan));
            const m = h('div', 'min-w-0');
            m.appendChild(h('p', 'text-sm font-bold', 'Kalori'));
            m.appendChild(h('p', 'font-display text-2xl font-bold', `${t.alt_sinir ? 'en az ' : ''}${kcal(t.kalori, t.yaklasik)}`));
            m.appendChild(h('p', 'text-sm text-on-surface-variant', `Hedef: ${kcal(hedef.kcal)}`));
            const kalanMetin = asim.kalori > 0 ? `Hedefin ${kcal(asim.kalori)} üzerinde` : `Kalan: ${kcal(kalan.kalori)}`;
            m.appendChild(h('p', 'text-sm', kalanMetin));
            satir.appendChild(m);
        } else {
            const m = h('div', 'min-w-0 flex-1 rounded-lg bg-surface-container-low p-4', null, { 'data-kalori-yok': '' });
            m.appendChild(h('p', 'text-sm font-bold', 'Kalori'));
            m.appendChild(h('p', 'text-sm', hedef.kcal_mesaj || ''));
            // Görev 74 (a): yalnız kullanıcının giderebileceği engelde (API `kcal_eylem`) profil düğmesi.
            if (hedef.kcal_eylem === 'profil_guncelle' && typeof window.switchTab === 'function') {
                const dugme = h('button', 'btn-secondary mt-2 px-4 py-2 text-sm font-bold', METIN.profilGuncelle,
                    { type: 'button', 'data-kalori-eylem': 'profil_guncelle' });
                dugme.addEventListener('click', () => window.switchTab('profile'));
                m.appendChild(dugme);
            }
            satir.appendChild(m);
        }
        satir.appendChild(sodyumCubugu(t, hedef, d.sodyum_asimi));
        kok.appendChild(satir);
        if (t.alt_sinir) kok.appendChild(h('p', 'mt-3 text-xs text-on-surface-variant', METIN.altSinir));

        // Görev 74 (b): gösterge yalnız sınırı tanımlıysa, API sınır notu verdiyse ya da tüketim verisi varsa çizilir;
        // sınırsız + verisiz kutu ("Veri henüz yok") anlam taşımaz, gizlenir. Değer yine 0 yazılmaz.
        const ek = h('dl', 'mt-4 grid gap-2 text-sm sm:grid-cols-2');
        const kalem = (anahtar, ad, metin) => {
            const k = h('div', 'quiet-card p-3', null, { 'data-gosterge': anahtar });
            k.appendChild(h('dt', 'font-bold', ad));
            k.appendChild(h('dd', 'text-on-surface-variant', metin));
            ek.appendChild(k);
        };
        const veriVar = (blok) => !!blok && blok.durum !== 'bilinmiyor' && blok.tuketilen_mg != null;
        const pot = hedef.potasyum_mg_ust || {};
        if (pot.deger != null || hedef.potasyum_mesaj || veriVar(d.potasyum)) {
            const potMetni = mineralMetni(d.potasyum, pot.deger);
            kalem('potasyum', 'Potasyum', pot.deger == null && hedef.potasyum_mesaj ? `${potMetni}. ${METIN.potasyumKBH}` : potMetni);
        }
        if (veriVar(d.fosfor)) kalem('fosfor', 'Fosfor', mineralMetni(d.fosfor, null));
        const seker = hedef.eklenmis_seker_g_ust || {};
        // Tüketim tarafı toplam şekerle doldurulmaz (veri yok); yalnız sınır tanımlıysa gösterilir.
        if (seker.deger != null) kalem('seker', 'Eklenmiş şeker', `${METIN.veriYok} · sınır ${sayi(seker.deger)} g`);
        if (ek.children.length) kok.appendChild(ek);

        const taslak = [hedef.sodyum_mg_ust, hedef.potasyum_mg_ust, hedef.eklenmis_seker_g_ust].some((x) => x && x.taslak)
            || String(hedef.tablo_durumu || '').startsWith('taslak');
        if (taslak) kok.appendChild(h('p', 'mt-3 text-xs text-on-surface-variant', METIN.taslakNotu, { 'data-taslak-notu': '' }));
        if ((d.cakisan_takip_kayitlari || []).length) {
            kok.appendChild(h('p', 'mt-3 text-xs text-on-surface-variant',
                `${d.cakisan_takip_kayitlari.length} takip kaydı planda "yedim" işaretli öğünle çakışıyor; plan değeri sayıldı.`));
        }
    }

    async function bugunuYukle() {
        const kok = el('budgetSummary');
        if (!kok) return;
        kok.textContent = METIN.yukleniyor;
        const { res, data } = await api(`today?kimin_icin=${encodeURIComponent(durum.kimin)}`);
        if (!res) { kok.textContent = METIN.hata; return; }
        if (res.status === 403) { kok.textContent = METIN.riza; return; }
        if (res.status === 404) { kok.textContent = METIN.profilYok; return; }
        if (!res.ok || !data?.success || !data.hedef || !data.tuketilen) { kok.textContent = hataMetni(data, METIN.hata); return; }
        ozetCiz(data);
    }

    // ── 3. Haftalık eğilim ──
    let grafik = null;
    let sodyumGrafik = null;

    async function haftayiYukle() {
        const kok = el('budgetWeek');
        if (!kok) return;
        const { res, data } = await api(`week?kimin_icin=${encodeURIComponent(durum.kimin)}`);
        kok.replaceChildren();
        if (!res || !res.ok || !data || !Array.isArray(data.gunler)) return;
        kok.appendChild(h('h4', 'font-display text-lg font-bold', 'Son 7 gün'));
        if (!data.veri_gunu) {
            kok.appendChild(h('p', 'text-sm text-on-surface-variant', 'Henüz kayıtlı gün yok.'));
            return;
        }
        const gunler = data.gunler;
        const etiket = (t) => new Date(`${t}T00:00:00`).toLocaleDateString('tr-TR', { weekday: 'short', day: 'numeric' });
        const tuval = h('canvas', 'mt-2 max-h-56 w-full', null, { role: 'img', 'aria-label': 'Son 7 günün kalori grafiği; ayrıntılar aşağıdaki listede.' });
        kok.appendChild(tuval);
        if (window.Chart) {
            if (grafik) grafik.destroy();
            grafik = new window.Chart(tuval, {
                type: 'bar',
                data: {
                    labels: gunler.map((g) => etiket(g.tarih)),
                    datasets: [
                        { label: 'Kalori', data: gunler.map((g) => (g.veri_var ? g.kalori : null)), backgroundColor: '#00897b' },
                        { type: 'line', label: 'Hedef', data: gunler.map(() => data.hedef_kalori), borderColor: '#9a6b00', pointRadius: 0, borderDash: [6, 4] },
                    ],
                },
                options: { responsive: true, plugins: { legend: { position: 'bottom' } }, scales: { y: { beginAtZero: true } } },
            });
        }
        const liste = h('ul', 'sr-only');
        gunler.forEach((g) => liste.appendChild(h('li', '', `${etiket(g.tarih)}: ${g.veri_var ? kcal(g.kalori) : 'kayıt yok'}`)));
        kok.appendChild(liste);
        sodyumGrafigi(kok, gunler, etiket, data.sodyum_ust_mg);
        dilimNotu(kok, data.sinyal && data.sinyal.dilim);
        kok.appendChild(h('p', 'mt-2 text-sm text-on-surface-variant',
            `Sodyum üst sınırının üzerinde olan gün: ${data.sodyum_asim_gunu} · Kalori hedefinin üzerinde olan gün: ${data.kalori_asim_gunu}`));
        if (data.alt_sinir) kok.appendChild(h('p', 'text-xs text-on-surface-variant', METIN.altSinir));
        if (data.sinyal && data.sinyal.tekrarlayan_asim) await asimKutusu(kok);
    }

    // Günlük sodyum: bilinen toplam koyu çubuk; yalnız alt sınırı bilinen gün açık çubuk ("en az"); bilinmeyen gün BOŞ (0 değil).
    function sodyumGrafigi(kok, gunler, etiket, ust) {
        kok.appendChild(h('h5', 'mt-4 text-sm font-bold', 'Sodyum (son 7 gün)'));
        const tuval = h('canvas', 'mt-2 max-h-56 w-full', null, {
            role: 'img', 'aria-label': 'Son 7 günün sodyum grafiği; ayrıntılar aşağıdaki listede.', 'data-sodyum-grafik': '',
        });
        kok.appendChild(tuval);
        if (window.Chart) {
            if (sodyumGrafik) sodyumGrafik.destroy();
            sodyumGrafik = new window.Chart(tuval, {
                type: 'bar',
                data: {
                    labels: gunler.map((g) => etiket(g.tarih)),
                    datasets: [
                        { label: 'Sodyum', data: gunler.map((g) => (g.sodyum_alt_sinir_mg == null ? g.sodyum_mg : null)), backgroundColor: '#00897b' },
                        { label: 'En az (bazı tuzlar bilinmiyor)', data: gunler.map((g) => g.sodyum_alt_sinir_mg), backgroundColor: '#9fd3cb' },
                        { type: 'line', label: 'Üst sınır', data: gunler.map(() => ust), borderColor: '#9a6b00', pointRadius: 0, borderDash: [6, 4] },
                    ],
                },
                options: { responsive: true, plugins: { legend: { position: 'bottom' } }, scales: { x: { stacked: true }, y: { beginAtZero: true } } },
            });
        }
        const liste = h('ul', 'sr-only', null, { 'data-sodyum-liste': '' });
        gunler.forEach((g) => {
            let metin = 'bilinmiyor';
            if (g.sodyum_alt_sinir_mg != null) metin = `en az ${mg(g.sodyum_alt_sinir_mg)} — ${METIN.tuzBilinmiyor}`;
            else if (g.sodyum_mg != null) metin = mg(g.sodyum_mg);
            liste.appendChild(h('li', '', `${etiket(g.tarih)}: ${metin}`));
        });
        kok.appendChild(liste);
    }

    // Aşımın yoğunlaştığı dilim: API yalnız sayı/anahtar verir; metin sabit ve nötr (telafi önerilmez).
    function dilimNotu(kok, dilim) {
        const k = dilim && dilim.kalori && dilim.kalori.yogun_dilim;
        const s = dilim && dilim.sodyum && dilim.sodyum.yogun_dilim;
        if (k && DILIM_NOTU[k]) kok.appendChild(h('p', 'mt-2 text-sm', `Kalori: ${DILIM_NOTU[k]}`, { 'data-dilim-notu': 'kalori' }));
        if (s && DILIM_NOTU[s]) kok.appendChild(h('p', 'mt-2 text-sm', `Sodyum: ${DILIM_NOTU[s]}`, { 'data-dilim-notu': 'sodyum' }));
    }

    async function asimKutusu(kok) {
        const kutu = h('div', 'mt-3 rounded-lg bg-surface-container-low p-3 text-sm', null, { 'data-asim-bilgi': '' });
        kutu.appendChild(h('p', '', METIN.haftaAsim));
        let izinli = false;
        try { izinli = Boolean((await window.ConsentGate?.durum?.())?.yurtdisi_gecerli); } catch (_e) { izinli = false; }
        if (izinli) {
            const b = h('button', 'btn-secondary mt-2 px-4 py-2 font-bold', METIN.curebotAc, { type: 'button' });
            b.addEventListener('click', () => window.switchTab?.('curebot'));
            kutu.appendChild(b);
        } else {
            kutu.appendChild(h('p', 'mt-2 text-xs text-on-surface-variant', METIN.yurtdisiAciklama));
            const b = h('button', 'btn-secondary mt-2 px-4 py-2 font-bold', METIN.rizaAc, { type: 'button' });
            b.addEventListener('click', () => window.ConsentGate?.ac?.({ turler: ['yurtdisi'], kaynak: 'butce' }));
            kutu.appendChild(b);
        }
        kok.appendChild(kutu);
    }

    function init() {
        const kart = el('budgetCard');
        if (!kart) return;
        bugunuYukle();
        haftayiYukle();
    }

    window.BudgetUI = { init, bugunuYukle, haftayiYukle, METIN };
    document.addEventListener('DOMContentLoaded', () => setTimeout(init, 0));
})();
