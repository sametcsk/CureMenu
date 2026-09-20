/**
 * Günlük makro/kalori takip kartı.
 *
 * Ürünün sohbet akışına bağımlılığını kıran yüzey: kullanıcı hedefini görmek ve
 * öğününü kaydetmek için CureBot'a cümle kurmak zorunda değil.
 *
 * İki kaynak, tek kart:
 *   GET /api/profile/goals   -> determinist metabolik hedef (ne olmalı)
 *   GET /api/macros/summary  -> o günün kayıtları (ne oldu)
 * Hedef burada yeniden hesaplanmaz; ekranda görünen sayı her zaman sunucudaki
 * motorun verdiği sayıdır.
 *
 * Klinik kural: `hesaplanabilir` false ise hiçbir sayısal hedef gösterilmez --
 * pediatrik profil veya eksik biyometri için sunucunun yönlendirme metni basılır.
 * Kullanıcının kendi yediği ise veridir, tavsiye değildir; o toplanmaya devam eder.
 */
(function () {
    const OGUN_ADLARI = Object.freeze({
        kahvalti: 'Kahvaltı',
        ogle: 'Öğle',
        aksam: 'Akşam',
        ara_ogun: 'Ara öğün',
    });

    const METRIKLER = Object.freeze([
        { anahtar: 'kalori', etiket: 'Kalori', birim: 'kcal', hedefAlani: 'hedef_kcal', toplamAlani: 'toplam_kalori' },
        { anahtar: 'protein', etiket: 'Protein', birim: 'g', hedefAlani: 'protein_g', toplamAlani: 'toplam_protein_g' },
        { anahtar: 'karbonhidrat', etiket: 'Karbonhidrat', birim: 'g', hedefAlani: 'karbonhidrat_g', toplamAlani: 'toplam_karbonhidrat_g' },
        { anahtar: 'yag', etiket: 'Yağ', birim: 'g', hedefAlani: 'yag_g', toplamAlani: 'toplam_yag_g' },
    ]);

    const durum = {
        hedefler: [],
        targetKey: 'self',
        yukleniyor: false,
    };

    const el = (id) => document.getElementById(id);

    function sayiyaCevir(input) {
        const ham = String(input?.value ?? '').trim();
        if (!ham) return null;
        const deger = Number(ham);
        return Number.isFinite(deger) && deger >= 0 ? deger : null;
    }

    function biciml(deger) {
        return Math.round(Number(deger) || 0).toLocaleString('tr-TR');
    }

    function durumBildir(mesaj, olumlu = true) {
        const kutu = el('trackerStatus');
        if (!kutu) return;
        window.renderTextState?.(
            kutu,
            mesaj,
            olumlu ? 'status-pill status-ok' : 'status-pill status-risk',
        );
    }

    function seciliHedef() {
        return durum.hedefler.find((h) => h.target_key === durum.targetKey) || null;
    }

    function kisiSecimiCiz() {
        const select = el('trackerTargetSelect');
        if (!select) return;
        select.replaceChildren();
        durum.hedefler.forEach((hedef) => {
            const option = document.createElement('option');
            option.value = hedef.target_key;
            option.textContent = hedef.ad || 'Profil';
            select.appendChild(option);
        });
        select.value = durum.targetKey;
        // Tek profilli hesapta seçim kutusu bir karar değil, gürültüdür.
        select.classList.toggle('hidden', durum.hedefler.length < 2);
    }

    function barCiz(metrik, tuketilen, hedefDegeri) {
        const kutu = document.createElement('div');
        kutu.className = 'quiet-card p-4';

        const etiket = document.createElement('p');
        etiket.className = 'metric-label mb-2';
        etiket.textContent = metrik.etiket;
        kutu.appendChild(etiket);

        const deger = document.createElement('p');
        deger.className = 'font-display text-xl font-bold';
        deger.textContent = hedefDegeri
            ? `${biciml(tuketilen)} / ${biciml(hedefDegeri)} ${metrik.birim}`
            : `${biciml(tuketilen)} ${metrik.birim}`;
        kutu.appendChild(deger);

        if (hedefDegeri) {
            const oran = Math.min(100, (Number(tuketilen) / Number(hedefDegeri)) * 100);
            const bar = document.createElement('div');
            bar.className = 'tracker-bar mt-3';
            bar.classList.toggle('is-over', Number(tuketilen) > Number(hedefDegeri));
            const dolu = document.createElement('span');
            dolu.style.width = `${Math.max(0, oran)}%`;
            bar.appendChild(dolu);
            kutu.appendChild(bar);

            const kalan = document.createElement('p');
            kalan.className = 'mt-2 text-xs text-on-surface-variant';
            const fark = Number(hedefDegeri) - Number(tuketilen);
            kalan.textContent = fark >= 0
                ? `${biciml(fark)} ${metrik.birim} kaldı`
                : `${biciml(Math.abs(fark))} ${metrik.birim} aşıldı`;
            kutu.appendChild(kalan);
        }

        return kutu;
    }

    function ozetiCiz(ozet) {
        const hedef = seciliHedef();
        const bars = el('trackerBars');
        const notice = el('trackerNotice');
        if (!bars || !notice) return;

        // Hedef hesaplanamıyorsa sunucunun klinik yönlendirmesi basılır; sayı üretilmez.
        const hesaplanabilir = hedef?.hesaplanabilir === true;
        if (!hesaplanabilir && hedef?.mesaj) {
            notice.classList.remove('hidden');
            notice.textContent = hedef.mesaj;
        } else {
            notice.classList.add('hidden');
            notice.textContent = '';
        }

        bars.replaceChildren();
        METRIKLER.forEach((metrik) => {
            const hedefDegeri = hesaplanabilir ? hedef?.[metrik.hedefAlani] : null;
            bars.appendChild(barCiz(metrik, ozet?.[metrik.toplamAlani] ?? 0, hedefDegeri));
        });

        kayitlariCiz(ozet);
    }

    function kayitlariCiz(ozet) {
        const liste = el('trackerEntries');
        if (!liste) return;
        liste.replaceChildren();

        const ogunler = Array.isArray(ozet?.ogunler) ? ozet.ogunler : [];
        if (!ogunler.length) {
            window.renderTextState?.(liste, 'Bugün için henüz öğün eklemedin.', 'text-sm text-on-surface-variant');
            return;
        }

        ogunler.forEach((kayit) => {
            const satir = document.createElement('div');
            satir.className = 'quiet-card flex items-center justify-between gap-3 p-3';

            const sol = document.createElement('div');
            const ad = document.createElement('p');
            ad.className = 'font-body-md font-bold';
            ad.textContent = OGUN_ADLARI[kayit.ogun] || kayit.ogun;
            sol.appendChild(ad);
            if (kayit.aciklama) {
                const not = document.createElement('p');
                not.className = 'text-sm text-on-surface-variant';
                not.textContent = kayit.aciklama;
                sol.appendChild(not);
            }
            satir.appendChild(sol);

            const sag = document.createElement('p');
            sag.className = 'font-body-md font-bold';
            sag.textContent = `${biciml(kayit.kalori)} kcal`;
            satir.appendChild(sag);

            liste.appendChild(satir);
        });
    }

    async function hedefleriYukle() {
        const { res, data } = await window.safeFetchJson(`${window.API}/api/profile/goals`);
        if (!res.ok || !data?.success) return false;
        durum.hedefler = Array.isArray(data.hedefler) ? data.hedefler : [];
        if (!durum.hedefler.some((h) => h.target_key === durum.targetKey)) {
            durum.targetKey = durum.hedefler[0]?.target_key || 'self';
        }
        kisiSecimiCiz();
        return true;
    }

    async function ozetiYukle() {
        const url = `${window.API}/api/macros/summary?target_key=${encodeURIComponent(durum.targetKey)}`;
        const { res, data } = await window.safeFetchJson(url);
        if (!res.ok || !data?.success) return null;
        return data.ozet;
    }

    async function load() {
        if (!el('dailyTrackerCard') || durum.yukleniyor) return;
        durum.yukleniyor = true;
        try {
            const hedefTamam = await hedefleriYukle();
            const ozet = await ozetiYukle();
            if (!hedefTamam || !ozet) {
                durumBildir('Günlük takip şu an yüklenemedi. Yenilemeyi deneyebilirsin.', false);
                return;
            }
            ozetiCiz(ozet);
        } catch (_error) {
            durumBildir(window.baglantiHatasi?.(_error) || 'Bağlantı hatası.', false);
        } finally {
            durum.yukleniyor = false;
        }
    }

    async function ogunEkle(event) {
        event.preventDefault();
        const kalori = sayiyaCevir(el('trackerKalori'));
        if (kalori === null) {
            durumBildir('Kalori alanına 0 veya daha büyük bir sayı gir.', false);
            el('trackerKalori')?.focus();
            return;
        }

        const gonder = el('trackerSubmit');
        if (gonder) gonder.disabled = true;
        try {
            const { res, data } = await window.safeFetchJson(`${window.API}/api/macros/entry`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    target_key: durum.targetKey,
                    ogun: el('trackerOgun')?.value || 'ara_ogun',
                    aciklama: el('trackerAciklama')?.value || '',
                    kalori,
                    protein_g: sayiyaCevir(el('trackerProtein')) ?? 0,
                    karbonhidrat_g: sayiyaCevir(el('trackerKarbonhidrat')) ?? 0,
                    yag_g: sayiyaCevir(el('trackerYag')) ?? 0,
                }),
            });

            if (!res.ok || !data?.success) {
                durumBildir(window.apiHataMesaji?.(data, 'Öğün eklenemedi.') || 'Öğün eklenemedi.', false);
                return;
            }

            ['trackerAciklama', 'trackerKalori', 'trackerProtein', 'trackerKarbonhidrat', 'trackerYag']
                .forEach((id) => { const alan = el(id); if (alan) alan.value = ''; });

            // Sunucu güncel özeti aynı yanıtta döner; ikinci bir GET yarış yaratırdı.
            ozetiCiz(data.ozet);
            durumBildir(data.message || 'Öğün günlüğünüze eklendi.');
        } catch (_error) {
            durumBildir(window.baglantiHatasi?.(_error) || 'Bağlantı hatası.', false);
        } finally {
            if (gonder) gonder.disabled = false;
        }
    }

    function init() {
        el('trackerForm')?.addEventListener('submit', ogunEkle);
        el('trackerRefreshBtn')?.addEventListener('click', () => load());
        el('trackerTargetSelect')?.addEventListener('change', (event) => {
            durum.targetKey = event.target.value;
            load();
        });
    }

    window.DailyTracker = Object.freeze({ init, load });

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }
})();
