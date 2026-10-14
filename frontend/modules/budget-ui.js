/**
 * Günlük bütçe ekranları (Görev 23b): özet kartı, atıştırmalık akışı, haftalık eğilim, alışkanlıklar.
 *
 *   GET  /api/budget/today          POST /api/budget/snack-preview     POST /api/budget/apply-suggestion
 *   GET  /api/budget/week           GET/POST/DELETE /api/budget/habits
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
        snackAc: 'Bir şey yedim / yiyeceğim',
        snackBeyan: 'Girdiğin değerler kullanıcı beyanı olarak işaretlenir (~). Boş bıraktığın değer "bilinmiyor" sayılır.',
        aramaYok: 'Eşleşen kayıt yok; adı ve isteğe bağlı değerleri kendin girebilirsin (girmediğin değer "bilinmiyor" sayılır).',
        aramaEslenemedi: 'Bu yemek için kaynaklı veri yok; değerleri kendin girebilirsin',
        uygula: 'Uygula', kaydet: 'Kaydet', simdiDegil: 'Şimdilik değil',
        suresiDoldu: 'Önerinin süresi doldu ya da plan değişti. Güncel durumla yeniden hesaplıyorum.',
        hipoglisemi: 'İlaçlarınız nedeniyle porsiyon küçültme önerilmiyor; diyetisyeninize danışın.',
        asimBilgi: 'Bu kalemle gün sonu tahmini hedefin üzerine çıkıyor. Bu yalnız bilgidir; yarının hedefi değişmez.',
        icindeBilgi: 'Bu kalem günün hedefinin içinde kalıyor.',
        kaloriBilinmiyor: 'Kalem kalorisi girilmediği için etki hesaplanamadı. Kaydedersen "bilinmiyor" olarak sayılır.',
        hedefYokBilgi: 'Kalori hedefi belirlenmediği için porsiyon önerisi yapılmıyor.',
        guvenlik: 'Bu kalem profilindeki bir güvenlik kuralına takılıyor; kaydedilmedi.',
        haftaAsim: 'Bu hafta birkaç gün hedefin üzerine çıkıldı. CureBot ile konuşmak ister misin?',
        curebotAc: 'CureBot ile konuş',
        yurtdisiAciklama: 'CureBot, verilerin yurt dışındaki yapay zekâ hizmetiyle işlenmesi için açık rıza ister. Rıza vermeden de bütçeni kullanmaya devam edebilirsin.',
        rizaAc: 'Rıza ayarlarını aç',
        habitBaslik: 'Vazgeçemediklerim',
        habitAciklama: 'Gün içinde vazgeçmek istemediğin şeyleri ekle (ör. sabah kahvesi). Her biri kaydedilmeden önce güvenlik kontrolünden geçer.',
        habitOnayMetni: 'Bu alışkanlığı güvenlik kontrolünden sonra kaydetmeyi onaylıyorum.',
        habitBos: 'Henüz alışkanlık eklemedin.',
        habitOnayla: 'Onaylıyorum, kaydet',
        habitKaydedildi: 'Kaydedildi.',
        habitReddedildi: 'Kaydedilmedi: bu alışkanlık güvenlik kuralına takıldı.',
    });
    const SAAT = Object.freeze({ sabah: 'Sabah', ogle: 'Öğle', aksam: 'Akşam', gece: 'Gece' });
    const SIKLIK = Object.freeze({ her_gun: 'Her gün', hafta_ici: 'Hafta içi', hafta_sonu: 'Hafta sonu' });
    // Sabit, nötr cümleler (Görev 23c): yalnız hangi dilimde yoğunlaştığını söyler; telafi/yargı yok.
    const DILIM_NOTU = Object.freeze({
        sabah: 'hedefin üzerine çıkılan günlerde tüketimin çoğu sabah diliminde.',
        ogle: 'hedefin üzerine çıkılan günlerde tüketimin çoğu öğle diliminde.',
        aksam: 'hedefin üzerine çıkılan günlerde tüketimin çoğu akşam diliminde.',
        ara: 'hedefin üzerine çıkılan günlerde tüketimin çoğu ara öğünlerde.',
    });
    const NEDEN = Object.freeze({
        hipoglisemi_riskli_ilac: METIN.hipoglisemi,
        asim_olacak: METIN.asimBilgi,
        butce_icinde: METIN.icindeBilgi,
        butce_icinde_alt_sinir: METIN.icindeBilgi,
        kalem_kalorisi_bilinmiyor: METIN.kaloriBilinmiyor,
        kalori_hedefi_yok: METIN.hedefYokBilgi,
        kalem_guvenlik_kurali: METIN.guvenlik,
    });

    const durum = { kimin: 'kendim', onizleme: null, sonKalem: null };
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

    const json = (govde) => ({ method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(govde) });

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
        const kutu = h('div', 'min-w-0 flex-1');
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
            satir.appendChild(m);
        }
        satir.appendChild(sodyumCubugu(t, hedef, d.sodyum_asimi));
        kok.appendChild(satir);
        if (t.alt_sinir) kok.appendChild(h('p', 'mt-3 text-xs text-on-surface-variant', METIN.altSinir));

        const ek = h('dl', 'mt-4 grid gap-2 text-sm sm:grid-cols-2');
        const kalem = (ad, metin) => {
            const k = h('div', 'quiet-card p-3');
            k.appendChild(h('dt', 'font-bold', ad));
            k.appendChild(h('dd', 'text-on-surface-variant', metin));
            ek.appendChild(k);
        };
        const pot = hedef.potasyum_mg_ust || {};
        const potMetni = mineralMetni(d.potasyum, pot.deger);
        kalem('Potasyum', pot.deger == null && hedef.potasyum_mesaj ? `${potMetni}. ${METIN.potasyumKBH}` : potMetni);
        kalem('Fosfor', mineralMetni(d.fosfor, null));
        kalem('Eklenmiş şeker', METIN.veriYok);  // toplam şekerle doldurulmaz: veri yok
        kok.appendChild(ek);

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

    // ── 2. Atıştırmalık akışı ──
    function alanEtiket(ebeveyn, etiket, input) {
        const k = h('label', 'block text-sm font-bold');
        k.appendChild(document.createTextNode(etiket));
        input.classList.add('mt-1', 'w-full', 'rounded-lg', 'border-outline-variant', 'p-3', 'font-normal');
        k.appendChild(input);
        ebeveyn.appendChild(k);
        return input;
    }

    function snackFormu() {
        const kok = el('budgetSnack');
        kok.replaceChildren();
        kok.classList.remove('hidden');
        const f = h('form', 'quiet-card space-y-3 p-4', null, { 'aria-label': 'Atıştırmalık ekle' });
        f.appendChild(h('p', 'text-xs text-on-surface-variant', METIN.snackBeyan));
        const ad = alanEtiket(f, 'Ne yedin / yiyeceksin?', h('input', '', null, { type: 'text', maxlength: '120', required: '', id: 'snackAd', autocomplete: 'off' }));
        const oneriKutu = h('ul', 'space-y-1', null, { id: 'snackOneri', 'aria-label': 'Öneriler' });
        const secilenKutu = h('div', 'text-xs text-on-surface-variant', null, { id: 'snackSecilen', 'aria-live': 'polite' });
        f.append(oneriKutu, secilenKutu);
        const k = alanEtiket(f, 'Kalori (kcal, isteğe bağlı)', h('input', '', null, { type: 'number', min: '0', max: '5000', step: '1', id: 'snackKalori' }));
        const s = alanEtiket(f, 'Sodyum (mg, isteğe bağlı)', h('input', '', null, { type: 'number', min: '0', max: '20000', step: '1', id: 'snackSodyum' }));
        durum.secilen = null;
        let zamanlayici = null;
        // Öneri seçilirse değerler aramadan (kaynaklı) gelir; alanlar kilitlenir. Ad değişirse seçim düşer, serbest giriş geri döner.
        const sec = (oneri) => {
            durum.secilen = oneri;
            ad.value = oneri.ad;
            k.value = oneri.kalori == null ? '' : String(oneri.kalori);
            s.value = oneri.sodyum_mg == null ? '' : String(oneri.sodyum_mg);
            k.readOnly = s.readOnly = true;
            oneriKutu.replaceChildren();
            secilenKutu.replaceChildren(h('p', '', `Kaynak: ${kaynakEtiketi(oneri)} · ${oneri.porsiyon ? oneri.porsiyon.metin : ''}`),
                h('p', '', `Potasyum: ${mg(oneri.potasyum_mg, oneri.yaklasik)} · Fosfor: ${mg(oneri.fosfor_mg, oneri.yaklasik)}`));
            if (oneri.uyari) secilenKutu.appendChild(h('p', '', oneri.uyari, { role: 'status' }));
        };
        ad.addEventListener('input', () => {
            if (durum.secilen) { durum.secilen = null; k.readOnly = s.readOnly = false; k.value = s.value = ''; secilenKutu.replaceChildren(); }
            clearTimeout(zamanlayici);
            const q = ad.value.trim();
            if (q.length < 2) { oneriKutu.replaceChildren(); return; }
            zamanlayici = setTimeout(() => oneriAra(q, oneriKutu, sec), 250);
        });
        const alt = h('div', 'flex gap-2');
        alt.appendChild(h('button', 'btn-primary px-5 py-2 font-bold', 'Etkisini göster', { type: 'submit' }));
        const iptal = h('button', 'btn-secondary px-5 py-2 font-bold', 'Vazgeç', { type: 'button' });
        iptal.addEventListener('click', () => { kok.classList.add('hidden'); kok.replaceChildren(); });
        alt.appendChild(iptal);
        f.appendChild(alt);
        f.appendChild(h('div', '', null, { id: 'snackSonuc', 'aria-live': 'polite' }));
        f.addEventListener('submit', (e) => {
            e.preventDefault();
            const sayiOrNull = (i) => (i.value.trim() === '' ? null : Number(i.value));
            durum.sonKalem = durum.secilen
                ? { ad: durum.secilen.ad, arama_ref: durum.secilen.ref, secilen: durum.secilen }
                : { ad: ad.value.trim(), kalori: sayiOrNull(k), sodyum_mg: sayiOrNull(s) };
            onizle();
        });
        kok.appendChild(f);
        ad.focus();
    }

    function kaynakEtiketi(o) {
        if (o.kaynak === 'usda_sr_legacy_v1') return o.food_id ? `USDA (${o.food_id})` : 'USDA';
        return o.tur === 'tarif' ? 'tarif kaydı (tahmin içerebilir)' : String(o.kaynak || METIN.bilinmiyor);
    }

    // Yemek adı arama (deterministik, LLM yok): sonuç listesi; eşlenemeyen yemekte nedeni gösterir, değer UYDURMAZ.
    async function oneriAra(q, kutu, sec) {
        let data = null;
        try { ({ data } = await safeFetchJson(`${API}/api/foods/search?q=${encodeURIComponent(q)}`)); } catch (_e) { data = null; }
        kutu.replaceChildren();
        if (!data || !data.success) return;
        (data.sonuclar || []).forEach((o) => {
            const li = h('li');
            const b = h('button', 'btn-secondary w-full px-3 py-2 text-left text-sm', null, { type: 'button' });
            b.appendChild(h('span', 'font-bold', o.ad));
            b.appendChild(document.createTextNode(` · ${o.porsiyon ? o.porsiyon.metin : ''} · ${kcal(o.kalori, o.yaklasik)}`
                + (o.cozulen_ad ? ` · ${o.sorgu_adi} → ${o.cozulen_ad} olarak hesaplandı` : '')));
            b.addEventListener('click', () => sec(o));
            li.appendChild(b);
            kutu.appendChild(li);
        });
        if (data.taslak) {  // tanımlı ama diyetisyen onayı bekliyor: sayı YOK, yalnız bilgi
            kutu.appendChild(h('li', 'text-xs text-on-surface-variant', data.taslak.mesaj, { 'data-taslak-yemek': '' }));
        } else if (data.engellenen) {
            kutu.appendChild(h('li', 'text-xs text-on-surface-variant', data.engellenen.neden, { 'data-engellenen-yemek': '' }));
        } else if (data.eslenemeyen) {
            kutu.appendChild(h('li', 'text-xs text-on-surface-variant', `${METIN.aramaEslenemedi} (${data.eslenemeyen.neden})`));
        } else if (!(data.sonuclar || []).length) {
            kutu.appendChild(h('li', 'text-xs text-on-surface-variant', METIN.aramaYok));
        }
    }

    async function onizle() {
        const sonuc = el('snackSonuc');
        sonuc.textContent = METIN.yukleniyor;
        const { secilen: _secilen, ...gonderilecek } = durum.sonKalem;  // seçilen kaydın değerleri GÖNDERİLMEZ; sunucu ref'ten çözer
        const govde = { kimin_icin: durum.kimin, ...gonderilecek };
        Object.keys(govde).forEach((x) => { if (govde[x] === null) delete govde[x]; });
        const { res, data } = await api('snack-preview', json(govde));
        if (!res || !res.ok || !data) { sonuc.textContent = hataMetni(data, METIN.hata); return; }
        durum.onizleme = data;
        onizlemeCiz(sonuc, data);
    }

    function etkiSatiri(ebeveyn, etiket, metin) {
        const p = h('p', 'text-sm');
        p.appendChild(h('span', 'font-bold', `${etiket}: `));
        p.appendChild(document.createTextNode(metin));
        ebeveyn.appendChild(p);
    }

    function oneriMetni(o) {
        const d = (o.degisiklikler || [])[0];
        if (o.tur === 'porsiyon_kucult') {
            return o.degisiklikler.map((x) => `${x.ad} porsiyonunun %${Math.round(x.yeni_oran * 100)}'i`).join(' · ');
        }
        if (o.tur === 'yemek_degistir' && d) return `${d.eski_ad} yerine: ${d.yeni_ad} (${kcal(d.yeni_kalori, d.yeni_yaklasik)})`;
        return NEDEN[o.neden] || '';
    }

    function onizlemeCiz(kok, o) {
        kok.replaceChildren();
        if (!o.oneri_id) {
            kok.appendChild(h('p', 'mt-3 text-sm', METIN.guvenlik, { role: 'alert' }));
            return;
        }
        const kalem = durum.sonKalem;
        const etki = h('div', 'mt-3 space-y-1');
        etki.appendChild(h('p', 'text-sm font-bold', 'Etkisi'));
        if (kalem.secilen) {  // arama sonucu: kaynaklı değer; "~" yalnız yaklaşık bayraklıysa
            const sc = kalem.secilen;
            etkiSatiri(etki, `${sc.ad} (kaynak: ${kaynakEtiketi(sc)})`, `${kcal(sc.kalori, sc.yaklasik)} · ${mg(sc.sodyum_mg, sc.yaklasik)}`);
            etkiSatiri(etki, 'Potasyum · Fosfor', `${mg(sc.potasyum_mg, sc.yaklasik)} · ${mg(sc.fosfor_mg, sc.yaklasik)}`);
        } else {
            etkiSatiri(etki, `${kalem.ad} (kullanıcı beyanı)`, `${kcal(kalem.kalori, true)} · ${mg(kalem.sodyum_mg, true)}`);
            etkiSatiri(etki, 'Potasyum · Fosfor', `${METIN.bilinmiyor} · ${METIN.bilinmiyor}`);
        }
        const s = o.durum_sonrasi || {};
        etkiSatiri(etki, 'Gün sonu tahmini kalori', `${s.kalori_alt_sinir ? 'en az ' : ''}${kcal(s.kalori)}`);
        etkiSatiri(etki, 'Gün sonu tahmini sodyum', `${s.sodyum_alt_sinir ? 'en az ' : ''}${mg(s.sodyum_mg)}`);
        if (s.asim_kalori > 0) etkiSatiri(etki, 'Kalori', `Hedefin ${kcal(s.asim_kalori)} üzerinde`);
        if (s.asim_sodyum_mg > 0) etkiSatiri(etki, 'Sodyum', `Üst sınırın ${mg(s.asim_sodyum_mg)} üzerinde`);
        kok.appendChild(etki);

        const kart = h('div', 'mt-3 rounded-lg border border-outline-variant p-3', null, { 'data-oneri-tur': o.tur });
        kart.appendChild(h('p', 'text-sm font-bold', o.tur === 'bilgi' ? 'Bilgi' : 'Öneri'));
        kart.appendChild(h('p', 'text-sm', oneriMetni(o) || NEDEN[o.neden] || ''));
        if (o.tur !== 'bilgi') kart.appendChild(h('p', 'text-xs text-on-surface-variant', 'Uygulamazsan plan değişmez.'));
        const dugmeler = h('div', 'mt-3 flex gap-2');
        const uygula = h('button', 'btn-primary px-4 py-2 font-bold', o.tur === 'bilgi' ? METIN.kaydet : METIN.uygula, { type: 'button' });
        uygula.addEventListener('click', () => uygulaOneri(o.oneri_id));
        const degil = h('button', 'btn-secondary px-4 py-2 font-bold', METIN.simdiDegil, { type: 'button' });
        degil.addEventListener('click', () => { el('budgetSnack').classList.add('hidden'); el('budgetSnack').replaceChildren(); });
        dugmeler.append(uygula, degil);
        kart.appendChild(dugmeler);
        kok.appendChild(kart);
    }

    async function uygulaOneri(id) {
        const sonuc = el('snackSonuc');
        const { res, data } = await api('apply-suggestion', json({ kimin_icin: durum.kimin, oneri_id: id }));
        if (res && res.ok) {
            el('budgetSnack').classList.add('hidden');
            el('budgetSnack').replaceChildren();
            await Promise.all([bugunuYukle(), haftayiYukle()]);
            window.WeeklyPlanManager?.loadMealStatuses?.();
            return;
        }
        if (res && [409, 410].includes(res.status)) {
            sonuc.replaceChildren(h('p', 'mt-3 text-sm', METIN.suresiDoldu, { role: 'alert' }));
            await onizle();
            return;
        }
        sonuc.replaceChildren(h('p', 'mt-3 text-sm', hataMetni(data, METIN.hata), { role: 'alert' }));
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

    // ── 4. Alışkanlıklar ──
    function habitMesaj(metin, nedenler, teknik) {
        const kok = el('habitMesaj');
        if (!kok) return;
        kok.replaceChildren(h('p', 'text-sm', metin, { role: 'alert' }));
        (nedenler || []).forEach((n) => kok.appendChild(h('p', 'text-sm text-on-surface-variant', String(n))));
        (teknik || []).forEach((k) => kok.appendChild(h('p', 'text-xs text-on-surface-variant', `Kural: ${k}`)));
    }

    async function alisklariYukle() {
        const kok = el('habitList');
        if (!kok) return;
        const { res, data } = await api(`habits?kimin_icin=${encodeURIComponent(durum.kimin)}`);
        kok.replaceChildren();
        if (!res || !res.ok || !data || !Array.isArray(data.aliskanliklar)) return;
        if (!data.aliskanliklar.length) { kok.appendChild(h('p', 'text-sm text-on-surface-variant', METIN.habitBos)); return; }
        data.aliskanliklar.forEach((a) => {
            const satir = h('div', 'flex items-center justify-between gap-3 rounded-lg border border-outline-variant p-3', null, { 'data-habit-id': a.id || a.habit_id || '' });
            const m = h('div', 'min-w-0');
            m.appendChild(h('p', 'font-bold', a.ad));
            m.appendChild(h('p', 'text-xs text-on-surface-variant',
                `${SAAT[a.saat_dilimi] || a.saat_dilimi} · ${SIKLIK[a.siklik] || a.siklik} · ${kcal(a.kalori, true)} · ${mg(a.sodyum_mg, true)}`));
            const sil = h('button', 'btn-secondary px-3 py-1 text-sm font-bold', 'Sil', { type: 'button', 'aria-label': `${a.ad} alışkanlığını sil` });
            sil.addEventListener('click', async () => {
                await api(`habits/${encodeURIComponent(a.id || a.habit_id)}?kimin_icin=${encodeURIComponent(durum.kimin)}`, { method: 'DELETE' });
                alisklariYukle();
                bugunuYukle();
            });
            satir.append(m, sil);
            kok.appendChild(satir);
        });
    }

    // Sebep: kural motorunun okunur açıklaması (aciklamalar → nedenler); kural kimliği yalnız küçük teknik ayrıntı.
    function nedenListesi(d) {
        if (!d) return [];
        if (Array.isArray(d.aciklamalar) && d.aciklamalar.length) return d.aciklamalar;
        return Array.isArray(d.nedenler) ? d.nedenler : [];
    }

    async function alisklikGonder(govde) {
        const { res, data } = await api('habits', json({ kimin_icin: durum.kimin, onay: true, ...govde }));
        if (res && res.ok) return { ok: true };
        const d = data && data.detail;
        return { ok: false, mesaj: res && res.status === 422 && d && (d.aciklamalar || d.nedenler || d.kural_idleri) ? METIN.habitReddedildi : hataMetni(data, METIN.hata),
                 nedenler: nedenListesi(d), teknik: d && Array.isArray(d.kural_idleri) ? d.kural_idleri : [] };
    }

    function habitFormuKur() {
        const kok = el('habitForm');
        if (!kok || kok.dataset.hazir) return;
        kok.dataset.hazir = '1';
        const f = h('form', 'mt-4 grid gap-3 md:grid-cols-2', null, { 'aria-label': 'Alışkanlık ekle' });
        const ad = alanEtiket(f, 'Ne? (ör. sabah kahvesi)', h('input', '', null, { type: 'text', maxlength: '120', required: '' }));
        const sec = (secenekler) => { const s = h('select'); Object.entries(secenekler).forEach(([v, t]) => s.appendChild(h('option', '', t, { value: v }))); return s; };
        const saat = alanEtiket(f, 'Saat dilimi', sec(SAAT));
        const sik = alanEtiket(f, 'Sıklık', sec(SIKLIK));
        const kal = alanEtiket(f, 'Kalori (kcal, isteğe bağlı)', h('input', '', null, { type: 'number', min: '0', max: '5000' }));
        const sod = alanEtiket(f, 'Sodyum (mg, isteğe bağlı)', h('input', '', null, { type: 'number', min: '0', max: '20000' }));
        const alt = h('div', 'md:col-span-2');
        alt.appendChild(h('button', 'btn-primary px-5 py-2 font-bold', 'Ekle', { type: 'submit' }));
        f.appendChild(alt);
        f.appendChild(h('div', 'md:col-span-2', null, { id: 'habitOnayAlani' }));
        const veri = () => ({ ad: ad.value.trim(), saat_dilimi: saat.value, siklik: sik.value,
            kalori: kal.value === '' ? null : Number(kal.value), sodyum_mg: sod.value === '' ? null : Number(sod.value) });
        f.addEventListener('submit', (e) => {
            e.preventDefault();
            const alan = el('habitOnayAlani');
            const v = veri();
            const onay = h('div', 'quiet-card p-3');
            onay.appendChild(h('p', 'text-sm', `${v.ad} · ${SAAT[v.saat_dilimi]} · ${SIKLIK[v.siklik]}`));
            onay.appendChild(h('p', 'mt-1 text-xs text-on-surface-variant', METIN.habitOnayMetni));
            const evet = h('button', 'btn-primary mt-2 px-4 py-2 font-bold', METIN.habitOnayla, { type: 'button' });
            const vazgec = h('button', 'btn-secondary ml-2 mt-2 px-4 py-2 font-bold', 'Vazgeç', { type: 'button' });
            vazgec.addEventListener('click', () => alan.replaceChildren());
            evet.addEventListener('click', async () => {
                const sonuc = await alisklikGonder(v);
                alan.replaceChildren();
                if (sonuc.ok) { f.reset(); habitMesaj(METIN.habitKaydedildi); alisklariYukle(); bugunuYukle(); } else { habitMesaj(sonuc.mesaj, sonuc.nedenler, sonuc.teknik); }
            });
            onay.append(evet, vazgec);
            alan.replaceChildren(onay);
        });
        kok.appendChild(f);
    }

    // Onboarding: profil kaydedildikten SONRA çağrılır; alan boşsa ya da "Atla" ise hiçbir şey yapılmaz.
    async function onboardingAliskanligiKaydet() {
        const ad = (el('ob_aliskanlik_ad')?.value || '').trim();
        if (!ad || !el('ob_aliskanlik_onay')?.checked) return;
        const sonuc = await alisklikGonder({ ad, saat_dilimi: el('ob_aliskanlik_saat').value, siklik: el('ob_aliskanlik_siklik').value });
        if (!sonuc.ok) alert([sonuc.mesaj, ...sonuc.nedenler].join('\n'));
    }

    function init() {
        const kart = el('budgetCard');
        if (!kart) return;
        el('budgetSnackOpen')?.addEventListener('click', snackFormu);
        bugunuYukle();
        haftayiYukle();
        habitFormuKur();
        alisklariYukle();
    }

    window.BudgetUI = { init, bugunuYukle, haftayiYukle, alisklariYukle, onboardingAliskanligiKaydet, METIN };
    document.addEventListener('DOMContentLoaded', () => setTimeout(init, 0));
})();
