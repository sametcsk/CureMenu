/**
 * Profilim > "Hedefim" kartı: bazal metabolizma, günlük harcama, hedef kalori,
 * hedef + hız ve diyetisyen onay durumu.
 *
 *   GET /api/profile/goals  -> determinist hedef (LLM yok)
 *
 * Sayı burada hesaplanmaz, yalnız gösterilir. `hesaplanabilir` false ise (18 yaş altı,
 * gebelik/emzirme, böbrek yetmezliği vb.) hiçbir sayı basılmaz; yalnız sunucunun
 * yönlendirme metni görünür. Renk nötr: uyarı/kırmızı ton yok.
 */
(function () {
    const HEDEF_ADLARI = Object.freeze({
        kilo_ver: 'Kilo ver', koru: 'Kilonu koru', kilo_al: 'Kilo al', kas_kazan: 'Kas kazan',
    });
    const HIZ_ADLARI = Object.freeze({ hafif: 'Yavaş', normal: 'Orta', hizli: 'Hızlı' });
    const ONAY_METNI = Object.freeze({
        aktif: 'Hesaplanan öneri',
        oneri: 'Diyetisyen onayı bekleniyor',
        onaylandi: 'Diyetisyen onayladı',
    });

    const durum = { hedefler: [], targetKey: 'self', yukleniyor: false };
    const el = (id) => document.getElementById(id);
    const kcal = (v) => `${Math.round(Number(v) || 0).toLocaleString('tr-TR')} kcal`;

    function satir(ebeveyn, metin, sinif) {
        const p = document.createElement('p');
        p.className = sinif;
        p.textContent = metin;
        ebeveyn.appendChild(p);
        return p;
    }

    function deger(ebeveyn, etiket, metin) {
        const kutu = document.createElement('div');
        kutu.className = 'quiet-card p-3';
        satir(kutu, etiket, 'text-xs text-on-surface-variant');
        satir(kutu, metin, 'font-display text-xl font-bold');
        ebeveyn.appendChild(kutu);
    }

    function kisiSecimiCiz() {
        const select = el('goalCardTarget');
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

    function ciz() {
        const govde = el('goalCardBody');
        if (!govde) return;
        govde.replaceChildren();
        const hedef = durum.hedefler.find((h) => h.target_key === durum.targetKey) || null;

        // Sayı yok: yalnız yönlendirme. Bu dalda `kcal(` çağrısı bilerek yoktur.
        if (!hedef?.hesaplanabilir) {
            satir(govde, hedef?.mesaj || 'Hedefini görmek için profilindeki boy, kilo ve hareket düzeyini güncelle.', 'text-sm text-on-surface');
            return;
        }

        const sayilar = document.createElement('div');
        sayilar.className = 'grid gap-3 sm:grid-cols-3';
        deger(sayilar, 'Bazal metabolizma', kcal(hedef.bmr_kcal));
        deger(sayilar, 'Günlük harcama', kcal(hedef.tdee_kcal));
        deger(sayilar, 'Hedef kalori', kcal(hedef.hedef_kcal));
        govde.appendChild(sayilar);

        const hizAdi = HIZ_ADLARI[hedef.hiz_kodu];
        satir(
            govde,
            `Hedefin: ${HEDEF_ADLARI[hedef.hedef_kodu] || 'Belirtilmedi'}${hizAdi ? ` · Hız: ${hizAdi}` : ''}`,
            'mt-4 text-sm font-bold',
        );

        const onay = document.createElement('p');
        onay.className = 'mt-2';
        const pill = document.createElement('span');
        pill.className = 'status-pill text-xs';
        pill.textContent = ONAY_METNI[hedef.onay_durumu] || ONAY_METNI.aktif;
        onay.appendChild(pill);
        govde.appendChild(onay);
        if (hedef.onay_dustu) {
            satir(govde, 'Hedefin değiştiği için önceki diyetisyen onayı geçersiz oldu; diyetisyenin yeni sayıyı yeniden onaylaması bekleniyor.', 'mt-2 text-sm text-on-surface');
        }

        satir(
            govde,
            hedef.alt_sinir_uygulandi
                ? 'Hesaplanan hedef güvenli kabul edilen günlük alt sınırın altına düştüğü için hedef bu sınırda tutuldu.'
                : 'Günlük hedef, güvenlik için konan bir alt sınırın altına indirilmez.',
            'mt-3 text-xs text-on-surface-variant',
        );
        if (hedef.hiz_siniri_uygulandi) satir(govde, 'Seçtiğin hız haftalık güvenli sınıra göre yavaşlatıldı.', 'mt-1 text-xs text-on-surface-variant');
        if (hedef.aktivite_kontrol_notu) satir(govde, 'Hareket seviyeleri güncellendi; profilinden seviyeni bir kez kontrol et.', 'mt-1 text-xs text-on-surface-variant');
    }

    async function load() {
        if (!el('goalCard') || durum.yukleniyor) return;
        durum.yukleniyor = true;
        try {
            const { res, data } = await window.safeFetchJson(`${window.API}/api/profile/goals`);
            if (!res.ok || !data?.success) {
                el('goalCardBody')?.replaceChildren();
                satir(el('goalCardBody'), 'Hedefin şu an yüklenemedi. Sayfayı yenilemeyi deneyebilirsin.', 'text-sm text-on-surface-variant');
                return;
            }
            durum.hedefler = Array.isArray(data.hedefler) ? data.hedefler : [];
            if (!durum.hedefler.some((h) => h.target_key === durum.targetKey)) {
                durum.targetKey = durum.hedefler[0]?.target_key || 'self';
            }
            kisiSecimiCiz();
            ciz();
        } catch (_error) {
            el('goalCardBody')?.replaceChildren();
            satir(el('goalCardBody'), window.baglantiHatasi?.(_error) || 'Hedefin şu an yüklenemedi.', 'text-sm text-on-surface-variant');
        } finally {
            durum.yukleniyor = false;
        }
    }

    function init() {
        el('goalCardTarget')?.addEventListener('change', (event) => {
            durum.targetKey = event.target.value;
            ciz();
        });
    }

    window.GoalCard = Object.freeze({ init, load });

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }
})();
