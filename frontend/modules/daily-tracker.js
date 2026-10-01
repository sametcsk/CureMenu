/**
 * "Bugün" kartı: günlük kalori hedefi + haftalık plandaki bugünün öğünleri.
 *
 *   GET /api/profile/goals               -> determinist hedef ve hesap zinciri
 *   GET /api/weekly-plan/meal-status     -> planın öğünleri ve durumları
 *
 * Ayrı öğün girme formu yok: öğün kaydı haftalık plandan yapılır. Hedef burada
 * yeniden hesaplanmaz. `hesaplanabilir` false ise hiçbir sayı gösterilmez.
 * "Girilmedi" (durum yok) asla "yemedim" olarak gösterilmez.
 */
(function () {
    const HEDEF_ADLARI = Object.freeze({
        kilo_ver: 'Kilo ver', koru: 'Kilonu koru', kilo_al: 'Kilo al', kas_kazan: 'Kas kazan',
    });
    const DURUM_METNI = Object.freeze({ yedim: 'Yedim', farkli: 'Farklı yedim', yemedim: 'Yemedim' });
    const OGUN_ADLARI = Object.freeze({ breakfast: 'Kahvaltı', lunch: 'Öğle', dinner: 'Akşam' });

    const durum = { hedefler: [], targetKey: 'self', yukleniyor: false };
    const el = (id) => document.getElementById(id);
    const kcal = (v) => `${Math.round(Number(v) || 0).toLocaleString('tr-TR')} kcal`;

    function durumBildir(mesaj, olumlu = true) {
        const kutu = el('trackerStatus');
        if (!kutu) return;
        window.renderTextState?.(kutu, mesaj, olumlu ? 'status-pill status-ok' : 'status-pill status-risk');
    }

    function seciliHedef() {
        return durum.hedefler.find((h) => h.target_key === durum.targetKey) || null;
    }

    // Hedef anahtarı "self", plan anahtarı "kendim"; aile üyelerinde ikisi aynı id.
    function planHedefi() {
        return durum.targetKey === 'self' ? 'kendim' : durum.targetKey;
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
        select.classList.toggle('hidden', durum.hedefler.length < 2);
    }

    function satir(ebeveyn, metin, sinif) {
        const p = document.createElement('p');
        p.className = sinif;
        p.textContent = metin;
        ebeveyn.appendChild(p);
        return p;
    }

    function hedefCiz() {
        const hedef = seciliHedef();
        const kutu = el('trackerGoal');
        const notice = el('trackerNotice');
        if (!kutu || !notice) return;
        kutu.replaceChildren();

        if (!hedef?.hesaplanabilir) {
            notice.classList.remove('hidden');
            notice.textContent = hedef?.mesaj || 'Günlük hedefini görmek için profilindeki boy, kilo ve hareket düzeyini güncelle.';
            return;
        }
        notice.classList.add('hidden');

        const kart = document.createElement('div');
        kart.className = 'quiet-card p-4';
        const baslik = document.createElement('div');
        baslik.className = 'flex flex-wrap items-center gap-2';
        satir(baslik, `Günlük hedef: ${kcal(hedef.hedef_kcal)}`, 'font-display text-xl font-bold');
        if (hedef.onay_durumu === 'oneri') {
            satir(baslik, 'Öneri — diyetisyen onayı bekleniyor', 'status-pill status-risk text-xs');
        } else if (hedef.onay_durumu === 'onaylandi') {
            satir(baslik, 'Diyetisyen onaylı', 'status-pill status-ok text-xs');
        }
        kart.appendChild(baslik);

        const zincir = hedef.hesap_zinciri || [];
        const adim = (ad) => zincir.find((z) => z.adim === ad) || {};
        const fark = Number(adim('hedef_farki').kcal) || 0;
        const farkMetni = fark === 0 ? '±0 kcal' : `${fark > 0 ? '+' : '−'}${kcal(Math.abs(fark))}`;
        satir(
            kart,
            `Bazal enerji ${kcal(adim('bazal_enerji').kcal)} → hareket ×${String(adim('hareket').carpan).replace('.', ',')} = ${kcal(adim('hareket').kcal)} → ${HEDEF_ADLARI[hedef.hedef_kodu] || 'Hedef'} ${farkMetni} → ${kcal(adim('gunluk_hedef').kcal)}`,
            'mt-2 text-sm text-on-surface-variant',
        );
        satir(
            kart,
            `Protein ${Math.round(hedef.protein_g)} g · Karbonhidrat ${Math.round(hedef.karbonhidrat_g)} g · Yağ ${Math.round(hedef.yag_g)} g`,
            'mt-1 text-sm',
        );
        if (hedef.alt_sinir_uygulandi) satir(kart, 'Güvenlik için günlük hedef alt sınırın altına indirilmedi.', 'mt-2 text-xs text-on-surface-variant');
        if (hedef.hiz_siniri_uygulandi) satir(kart, 'Seçtiğin hız haftalık güvenli sınıra göre yavaşlatıldı.', 'mt-2 text-xs text-on-surface-variant');
        if (hedef.aktivite_kontrol_notu) satir(kart, 'Hareket seviyeleri güncellendi; profilinden seviyeni bir kez kontrol et.', 'mt-2 text-xs font-bold');
        kutu.appendChild(kart);
    }

    function bugunCiz(ogunler) {
        const liste = el('trackerToday');
        if (!liste) return;
        liste.replaceChildren();
        const bugun = (new Date().getDay() + 6) % 7; // plan Pazartesi'den başlar
        const bugunkiler = (ogunler || []).filter((o) => o.gun === bugun);
        if (!bugunkiler.length) {
            window.renderTextState?.(liste, 'Planında bugün için öğün yok.', 'text-sm text-on-surface-variant');
            return;
        }
        bugunkiler.forEach((o) => {
            const btn = document.createElement('button');
            btn.type = 'button';
            btn.className = 'quiet-card flex w-full items-center justify-between gap-3 p-3 text-left';
            const sol = document.createElement('div');
            satir(sol, OGUN_ADLARI[o.ogun] || 'Ara öğün', 'text-xs text-on-surface-variant');
            satir(sol, o.ad || '', 'font-body-md font-bold');
            btn.appendChild(sol);
            satir(btn, DURUM_METNI[o.durum] || 'Girilmedi', 'text-sm font-bold');
            btn.addEventListener('click', () => {
                const planSelect = el('planTarget');
                if (planSelect) planSelect.value = planHedefi();
                window.WeeklyPlanManager?.openMealDetail?.(o.gun, o.ogun);
            });
            liste.appendChild(btn);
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

    async function bugunuYukle() {
        const url = `${window.API}/api/weekly-plan/meal-status?kimin_icin=${encodeURIComponent(planHedefi())}`;
        const { res, data } = await window.safeFetchJson(url);
        if (res.status === 404) {
            window.renderTextState?.(el('trackerToday'), 'Henüz haftalık planın yok. "Haftalık plan" sekmesinden oluşturabilirsin.', 'text-sm text-on-surface-variant');
            return;
        }
        if (!res.ok || !data?.success) throw new Error('meal-status');
        bugunCiz(data.ogunler);
    }

    async function load() {
        if (!el('dailyTrackerCard') || durum.yukleniyor) return;
        durum.yukleniyor = true;
        try {
            if (!(await hedefleriYukle())) {
                durumBildir('Günlük hedef şu an yüklenemedi. Yenilemeyi deneyebilirsin.', false);
                return;
            }
            hedefCiz();
            await bugunuYukle();
        } catch (_error) {
            durumBildir(window.baglantiHatasi?.(_error) || 'Bugünün öğünleri yüklenemedi.', false);
        } finally {
            durum.yukleniyor = false;
        }
    }

    function init() {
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
