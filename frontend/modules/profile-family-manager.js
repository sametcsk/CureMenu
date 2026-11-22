(function() {
let profileFormMode = 'create';

function parseListInput(value) {
    return value.split(',').map(s => s.trim()).filter(Boolean);
}

function appendChipValue(inputId, value) {
    const input = document.getElementById(inputId);
    if (!input) return;
    const mevcut = parseListInput(input.value);
    if (!mevcut.includes(value)) {
        mevcut.push(value);
        input.value = mevcut.join(', ');
    }
}

function renderIlacChips(containerId, inputId, ilaclar) {
    const chips = document.getElementById(containerId);
    if (!chips) return;
    chips.innerHTML = '';
    ilaclar.forEach(ilac => {
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'px-3 py-1 rounded-full border border-outline-variant text-sm hover:bg-secondary-container/30 hover:border-secondary transition-colors ob-chip';
        btn.textContent = ilac;
        btn.onclick = () => {
            appendChipValue(inputId, ilac);
            btn.classList.add('bg-secondary-container/40', 'border-secondary');
        };
        chips.appendChild(btn);
    });
}

function renderGuvenlikBadge(guvenlik, feragatKisa) {
    if (!guvenlik) return '';
    let badge = '';
    if (guvenlik.onayli === true) {
        badge = `<div class="flex items-center gap-1.5 mt-2 px-2 py-1 bg-primary-container/20 text-primary rounded-lg text-[11px] font-medium">
            <span class="material-symbols-outlined text-[14px]" style="font-variation-settings:'FILL' 1">verified</span>Guardrail onaylı</div>`;
    } else if (guvenlik.onayli === false && guvenlik.tip === 'yemek_reddedildi') {
        badge = `<div class="flex items-center gap-1.5 mt-2 px-2 py-1 bg-error-container text-on-error-container rounded-lg text-[11px] font-medium">
            <span class="material-symbols-outlined text-[14px]">block</span>Güvenlik uyarısı</div>`;
    }
    const aciklama = guvenlik.aciklama
        ? `<p class="mt-2 text-[11px] text-outline leading-snug border-t border-outline-variant/20 pt-2">${escapeHtml(guvenlik.aciklama)}</p>`
        : '';
    const feragat = feragatKisa
        ? `<p class="mt-1 text-[10px] text-outline/80 italic">${escapeHtml(feragatKisa)}</p>`
        : '';
    return badge + aciklama + feragat;
}

let taninmayanIlaclar = {};
let ilacOnerileri = {};  // Görev 74 (T10): kişi kimliği → {girilen ad: [etken madde önerileri]}
let teyitAdaylari = [];  // düğme → (üye, girilen, etken); özniteliğe yalnız sıra numarası yazılır

function ilacTeyitDugmeleri(memberId) {
    return Object.entries(ilacOnerileri[memberId] || {}).map(([girilen, etkenler]) => etkenler.map(etken => {
        teyitAdaylari.push({ uye_id: memberId, girilen_ad: girilen, etken_madde: etken });
        return `<button type="button" class="mt-2 mr-2 px-3 py-1 rounded-full border border-outline-variant text-sm" data-ilac-teyit="${teyitAdaylari.length - 1}">Evet, ${escapeHtml(girilen)} = ${escapeHtml(etken)}</button>`;
    }).join('')).join('');
}

function ilacTaninmadiUyarisi(memberId) {
    const liste = taninmayanIlaclar[memberId] || [];
    return liste.length
        ? `<div class="mt-2 rounded-lg border border-outline-variant bg-surface-container-lowest p-3 text-sm text-on-surface"><p data-ilac-taninmadi>⚠️ Tanınmayan ilaç kaydı: ${liste.map(v => escapeHtml(v)).join(', ')}. İlacın kutusundaki adı yazarsan planını oluşturabilir ve besin–ilaç kontrolünü yapabilirim; o zamana kadar besin kararları "Emin değilim" kalır.</p>${ilacTeyitDugmeleri(memberId)}</div>`
        : '';
}

document.addEventListener('click', async (e) => {
    const btn = e.target.closest?.('[data-ilac-teyit]');
    const aday = btn && teyitAdaylari[Number(btn.dataset.ilacTeyit)];
    if (!aday) return;
    btn.disabled = true;
    try {
        const { res, data } = await safeFetchJson(API + '/api/profile/ilac-teyit', {
            method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(aday)
        });
        if (res.ok && data?.success) loadProfile();
        else { btn.disabled = false; alert(apiHataMesaji(data, 'İlaç adı kaydedilemedi.')); }
    } catch (err) { btn.disabled = false; alert(baglantiHatasi(err)); }
});

async function loadProfile() {
    const user = window.AuthManager.getUser();
    try {
        const { res, data } = await safeFetchJson(API + '/api/profile/me');
        if (!res.ok || !data) { renderEmptyFamily(); return null; }
        window.currentProfile = data.profil;
        window.currentProfileFingerprints = data.profile_fingerprints || {};
        taninmayanIlaclar = data.taninmayan_ilaclar || {};  // Görev 72 K3: kişi kimliği → katalogda tanınmayan ilaçlar
        ilacOnerileri = data.ilac_onerileri || {};
        teyitAdaylari = [];
        renderFamily(data.profil);
        updatePlanDropdown(data.profil);
        renderHealthProfile(data.profil);
        renderMedicationOverview(data.profil);

        const hasMain = !!data.profil.ana_kullanici;
        localStorage.setItem('cm_has_profile', hasMain ? 'true' : 'false');
        return data.profil;
    } catch (e) { console.error(e); renderEmptyFamily(); return null; }
}

async function checkOnboarding() {
    if (localStorage.getItem('cm_onboarding_done') === 'true') return;
    if (localStorage.getItem('cm_has_profile') === 'true') {
        localStorage.setItem('cm_onboarding_done', 'true');
        return;
    }
    await showOnboarding();
}

async function showOnboarding(mode = 'create') {
    profileFormMode = mode;
    const metinler = await loadPublicMetinler();
    const modal = document.getElementById('onboardingModal');
    const user = window.AuthManager.getUser();
    const title = modal?.querySelector('h3');
    if (title) title.textContent = "CureMenu'ye hoş geldin";
    const subtitle = modal?.querySelector('h3 + p');
    if (subtitle) subtitle.textContent = 'Birkaç bilgiyle önerileri daha dikkatli hale getirebiliriz.';
    const submit = modal?.querySelector('[onclick="window.ProfileManager.completeOnboarding()"]');
    if (submit) submit.textContent = 'Profilimi oluştur ve başla';
    document.getElementById('ob_ad').value = user.kullanici_adi || '';
    document.getElementById('ob_feragat').textContent = metinler.tibbi_feragat || metinler.tibbi_feragat_kisa;

    const chips = document.getElementById('ob_hastalik_chips');
    chips.innerHTML = '';
    HASTALIK_SECENEKLERI.forEach(h => {
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'px-3 py-1 rounded-full border border-outline-variant text-sm hover:bg-primary-container/20 hover:border-primary transition-colors ob-chip';
        btn.textContent = h;
        btn.onclick = () => {
            const input = document.getElementById('ob_hastaliklar');
            const mevcut = input.value.split(',').map(s => s.trim()).filter(Boolean);
            if (!mevcut.includes(h)) {
                mevcut.push(h);
                input.value = mevcut.join(', ');
            }
            btn.classList.add('bg-primary-container/30', 'border-primary');
        };
        chips.appendChild(btn);
    });

    const sorular = document.getElementById('ob_ornek_sorular');
    sorular.innerHTML = '';
    (metinler.ornek_sorular || []).forEach(s => {
        const span = document.createElement('span');
        span.className = 'px-3 py-1 bg-surface-container-low rounded-full text-xs text-on-surface-variant border border-outline-variant/30';
        span.textContent = '"' + s + '"';
        sorular.appendChild(span);
    });

    renderIlacChips('ob_ilac_chips', 'ob_ilaclar', metinler.yaygin_ilaclar || ILAC_SECENEKLERI_FALLBACK);
    setGuvenCumlesi();
    await renderIntoleransSecimi('ob_intoleranslar', []);

    modal.classList.remove('hidden');
}

const GUVEN_CUMLESI = 'Girdiğiniz bilgiler, beslenme önerilerinin size özel sunulabilmesi içindir.';

function setGuvenCumlesi() {
    const el = document.getElementById('ob_guven');
    if (el) el.textContent = GUVEN_CUMLESI;
}

const INTOLERANS_NOT_SATIRI = 'Listede olmayan bir intoleransınız varsa Notlar bölümüne yazabilirsiniz; bu bilgi önerilerde dikkate alınır ama otomatik kontrol yapılmaz.';
let intoleransSecenekleri = null;

// Seçim listesi sunucudan gelir (tek kaynak: src/rules/intolerance_options.json). Ana profil ve aile
// üyesi formu aynı iki fonksiyonu kullanır.
async function renderIntoleransSecimi(kapId, secili) {
    const kap = document.getElementById(kapId);
    if (!kap) return;
    // Aynı kapta eşzamanlı iki çağrı olursa son ÇAĞRI kazanır (sıfırlama render'ı seçili render'ı ezmesin).
    const sira = (kap._intoleransSira = (kap._intoleransSira || 0) + 1);
    if (!intoleransSecenekleri) {
        const { res, data } = await safeFetchJson(API + '/api/profile/intolerance-options');
        intoleransSecenekleri = res.ok && data ? data.secenekler || [] : [];
    }
    if (sira !== kap._intoleransSira) return;
    kap.innerHTML = '';
    intoleransSecenekleri.forEach(secenek => {
        const satir = document.createElement('label');
        satir.className = 'flex items-start gap-2';
        const kutu = document.createElement('input');
        kutu.type = 'checkbox';
        kutu.value = secenek.id;
        kutu.checked = (secili || []).includes(secenek.id);
        const metin = document.createElement('span');
        const baslik = document.createElement('span');
        baslik.className = 'font-medium';
        baslik.textContent = secenek.etiket;
        const aciklama = document.createElement('span');
        aciklama.className = 'block text-xs text-on-surface-variant';
        aciklama.textContent = secenek.aciklama;
        metin.append(baslik, aciklama);
        satir.append(kutu, metin);
        kap.appendChild(satir);
    });
    const not = document.createElement('p');
    not.className = 'text-xs text-on-surface-variant';
    not.textContent = INTOLERANS_NOT_SATIRI;
    kap.appendChild(not);
}

function okuIntoleransSecimi(kapId) {
    return Array.from(document.querySelectorAll(`#${kapId} input[type=checkbox]:checked`)).map(k => k.value);
}

// Listede olmayan (eski serbest metin) değer sessizce düşmesin: notlara taşınır.
function listeDisiIntoleransNotu(degerler) {
    const bilinen = new Set((intoleransSecenekleri || []).map(s => s.id));
    return (degerler || []).filter(d => !bilinen.has(d)).map(d => `Önceki intolerans girişi: ${d}`).join(' ');
}

async function openProfileEditor() {
    const profil = window.currentProfile?.ana_kullanici;
    if (!profil) {
        showOnboarding();
        return;
    }
    // Onboarding modalinin mevcut kurulumunu (oneri cipleri, feragat, ornekler)
    // koru; ardindan formu mevcut profille doldur ki guncelleme bos formla
    // baslamasin.
    await showOnboarding('edit');
    const modal = document.getElementById('onboardingModal');
    if (!modal) return;
    const setValue = (id, value) => {
        const el = document.getElementById(id);
        if (el) el.value = value ?? '';
    };
    setValue('ob_ad', profil.ad || window.AuthManager.getUser().kullanici_adi || '');
    setValue('ob_yas', profil.yas ?? '');
    setValue('ob_cinsiyet', profil.cinsiyet ?? '');
    setValue('ob_aktivite', profil.aktivite_duzeyi ?? '');
    // Sürümsüz eski kayıtta "orta" 1.55'ti; yeni ölçekte aynı çarpan "aktif".
    if (profil.aktivite_surumu !== 2) {
        const eski = { orta: 'aktif', aktif: 'cok_aktif', cok_aktif: 'asiri_aktif' }[profil.aktivite_duzeyi];
        if (eski) setValue('ob_aktivite', eski);
    }
    setValue('ob_boy', profil.boy ?? '');
    setValue('ob_kilo', profil.kilo ?? '');
    setValue('ob_kalori_hedefi', profil.kalori_hedefi ?? '');
    setValue('ob_kalori_hizi', profil.kalori_hizi ?? '');
    const goalSelect = document.getElementById('ob_hedef');
    if (window.ProfileGoals && goalSelect) {
        window.ProfileGoals.populateSelect(goalSelect, profil.hedef);
    } else {
        setValue('ob_hedef', profil.hedef || 'Sağlıklı Yaşam');
    }
    setValue('ob_hastaliklar', (profil.hastaliklar || []).join(', '));
    setValue('ob_alerjiler', (profil.alerjiler || []).join(', '));
    setValue('ob_ilaclar', (profil.ilaclar || []).join(', '));
    await renderIntoleransSecimi('ob_intoleranslar', profil.intoleranslar);
    setValue('ob_takviyeler', (profil.takviyeler || []).join(', '));
    setValue('ob_su', profil.su_tuketimi ?? '');
    setValue('ob_ogun', profil.ogun_duzeni ?? '');
    setValue('ob_hazirlama', profil.yemek_hazirlama ?? '');
    setValue('ob_notlar', [profil.notlar, listeDisiIntoleransNotu(profil.intoleranslar)].filter(Boolean).join(' '));
    setGuvenCumlesi();
    const title = modal.querySelector('h3');
    if (title) title.textContent = 'Sağlık bilgilerini güncelle';
    const subtitle = modal.querySelector('h3 + p');
    if (subtitle) subtitle.textContent = 'Yeni hastalık, alerji veya ilaç bilgisi eklediğinde öneriler daha dikkatli değerlendirilir.';
    const submit = modal.querySelector('[onclick="window.ProfileManager.completeOnboarding()"]');
    if (submit) submit.textContent = 'Bilgilerimi kaydet';
    modal.classList.remove('hidden');
}

function numberOrNull(id) {
    const ham = String(document.getElementById(id)?.value ?? '').trim();
    const sayi = Number(ham.replace(',', '.'));
    return ham && Number.isFinite(sayi) && sayi > 0 ? sayi : null;
}

async function completeOnboarding() {
    const isEdit = profileFormMode === 'edit';
    const user = window.AuthManager.getUser();
    const ad = document.getElementById('ob_ad').value.trim();
    const nameRegex = /^[A-Za-z\u00C7\u00E7\u011E\u011F\u0130\u0131\u00D6\u00F6\u015E\u015F\u00DC\u00FC\s]+$/;
    if (!ad || !nameRegex.test(ad) || ad.length > 40) {
        alert('Lütfen geçerli bir ad girin (sadece harfler, maks 40 karakter).');
        return;
    }

    // Yas saglik onerilerinde (or. pediatrik degerlendirme) kullanildigi icin zorunlu;
    // bos birakilirsa uydurma varsayilan yazmak yerine kullaniciyi uyar.
    const yas = parseInt(document.getElementById('ob_yas').value, 10);
    if (!Number.isFinite(yas) || yas < 1 || yas > 100) {
        alert('Lütfen geçerli bir yaş girin (1-100). Öneriler yaşa göre değerlendirildiği için bu alan gereklidir.');
        return;
    }

    const cinsiyet = document.getElementById('ob_cinsiyet').value;
    if (!cinsiyet) {
        alert('Lütfen cinsiyet seçin.');
        return;
    }

    const body = {
        kullanici_adi: user.kullanici_adi,
        ad,
        yas,
        cinsiyet,
        // Bos secim null gonderilir: "" enum dogrulamasindan gecmez ve backend
        // null'i "gonderilmedi" sayip kayitli kademeyi korur.
        aktivite_duzeyi: document.getElementById('ob_aktivite')?.value || null,
        boy: numberOrNull('ob_boy') === null ? null : Math.round(numberOrNull('ob_boy')),
        kilo: numberOrNull('ob_kilo'),
        kalori_hedefi: document.getElementById('ob_kalori_hedefi')?.value || null,
        kalori_hizi: document.getElementById('ob_kalori_hizi')?.value || null,
        hastaliklar: parseListInput(document.getElementById('ob_hastaliklar').value),
        alerjiler: parseListInput(document.getElementById('ob_alerjiler').value),
        ilaclar: parseListInput(document.getElementById('ob_ilaclar').value),
        intoleranslar: okuIntoleransSecimi('ob_intoleranslar'),
        takviyeler: parseListInput(document.getElementById('ob_takviyeler').value),
        su_tuketimi: document.getElementById('ob_su')?.value || null,
        ogun_duzeni: document.getElementById('ob_ogun')?.value || null,
        yemek_hazirlama: document.getElementById('ob_hazirlama')?.value || null,
        hedef: document.getElementById('ob_hedef').value,
        notlar: document.getElementById('ob_notlar').value.trim() || null,
    };

    try {
        const res = await fetch(API + '/api/profile/save', {
            method: 'POST', headers: { 'Content-Type': 'application/json' }, credentials: 'include', body: JSON.stringify(body)
        });
        const data = await res.json();
        if (res.ok && data.success) {
            window.CureMenuAnalytics?.track?.('health_profile_' + (isEdit ? 'updated' : 'completed'), { feature: 'profile' });
            localStorage.setItem('cm_has_profile', 'true');
            localStorage.setItem('cm_onboarding_done', 'true');
            localStorage.setItem('cm_kullanici_adi', ad);
            document.getElementById('onboardingModal').classList.add('hidden');
            await loadProfile();
            if (isEdit) return;
            const metinler = await loadPublicMetinler();
            const ornek = (metinler.ornek_sorular || [])[0];
            openCureBotWidget(ornek || undefined);
        } else {
            alert(apiHataMesaji(data, 'Profil kaydedilemedi.'));
        }
    } catch (e) {
        alert(baglantiHatasi(e));
    }
}

const TARGET_STORAGE_PREFIX = 'cm_target_';
const TARGET_SELECT_IDS = ['planTarget', 'menuTarget', 'fridgeTarget', 'tahlilTarget', 'groceryTarget'];

// Görev 84 A1-5: "kimin için" hedefinin TEK sahibi. Dashboard seçicileri ve CureBot buradan okur/yazar; değişimi
// `cm:target-changed` olayıyla duyurur. Güvenlik kararı DEĞİL: sunucu her istekte kimin_icin'i kendisi çözer.
// Anahtar `cm_target_<hesap>_aktif` (çıkışta auth-manager `cm_target_<hesap>_` önekiyle temizler).
const TargetStore = {
    _key() {
        const accountKey = window.AuthManager?.getUser?.()?.telefon || 'anonymous';
        return `${TARGET_STORAGE_PREFIX}${accountKey}_aktif`;
    },
    get() {
        try { return localStorage.getItem(this._key()) || 'kendim'; } catch (_) { return 'kendim'; }
    },
    set(value, source) {
        const target = String(value || '').trim() || 'kendim';
        try { localStorage.setItem(this._key(), target); } catch (_) { /* yalnız bellek-içi seçiciler kalır */ }
        window.dispatchEvent(new CustomEvent('cm:target-changed', { detail: { target, source: source || '' } }));
        return target;
    },
};
window.TargetStore = TargetStore;

// Hedef değişince tüm seçiciler aynı değeri gösterir ve hedefe bağlı listeler yenilenir (profil yüklemesi hariç:
// onu populateTargetSelect zaten yeniler).
window.addEventListener('cm:target-changed', event => {
    const { target, source } = event.detail || {};
    TARGET_SELECT_IDS.forEach(id => {
        const select = document.getElementById(id);
        if (select && select.value !== target && Array.from(select.options).some(o => o.value === target)) select.value = target;
    });
    if (source === 'profil' || source === 'hedef_sifirlandi') return;
    window.WeeklyPlanManager?.loadExistingPlan?.();
    window.loadLabHistory?.();
    window.loadFridgeHistory?.();
    window.loadMenuHistory?.();
});

function getTargetCacheContext(selectIdOrTarget = 'kendim') {
    const user = window.AuthManager?.getUser?.() || {};
    const select = document.getElementById(selectIdOrTarget);
    const target = select ? select.value : String(selectIdOrTarget || 'kendim');
    const main = window.currentProfile?.ana_kullanici;
    const targetScope = target === 'aile' ? 'family' : (target === 'kendim' || (main && target === main.id) ? 'self' : 'member');
    // Backend history metadata uses stable profile ids, not UI labels.
    const targetId = targetScope === 'self'
        ? String(main?.id || 'kendim')
        : (targetScope === 'family' ? 'family' : target);
    const fingerprints = window.currentProfileFingerprints || {};
    const profileFingerprint = targetScope === 'self'
        ? fingerprints.self
        : (targetScope === 'family' ? fingerprints.family : fingerprints.members?.[targetId]);
    return {
        accountKey: user.telefon || 'anonymous',
        targetKey: target || 'kendim',
        targetId,
        targetScope,
        profileFingerprint: String(profileFingerprint || ''),
    };
}

function historyMatchesTargetContext(metadata, context) {
    if (!context || !metadata?.target_scope) return false;
    if (String(metadata.target_scope) !== String(context.targetScope)) return false;
    
    // History is already isolated by the authenticated account. Main-profile IDs
    // may change after a profile edit, while the self/family scope stays stable.
    if (context.targetScope === 'self' || context.targetScope === 'family') return true;

    return Boolean(metadata.target_id) && String(metadata.target_id) === String(context.targetId);
}

function populateTargetSelect(selectId, familyMembers) {
    const select = document.getElementById(selectId);
    if (!select) return;

    const previousValue = TargetStore.get();
    const addOption = (value, label) => {
        const option = document.createElement('option');
        option.value = value;
        option.textContent = label;
        select.appendChild(option);
    };

    select.replaceChildren();
    addOption('kendim', 'Kendim İçin');
    familyMembers.forEach(member => {
        const name = String(member?.ad || '').trim();
        const memberId = String(member?.id || '').trim();
        if (name && memberId) addOption(memberId, `${name} İçin`);
    });
    if (familyMembers.length > 0) addOption('aile', 'Tüm Aile İçin');

    let resolvedValue = previousValue;
    if (!Array.from(select.options).some(option => option.value === resolvedValue)) {
        const legacyMember = familyMembers.find(member => String(member?.ad || '').trim() === resolvedValue);
        resolvedValue = String(legacyMember?.id || 'kendim');
    }
    select.value = Array.from(select.options).some(option => option.value === resolvedValue)
        ? resolvedValue
        : 'kendim';
    if (selectId === 'planTarget') window.WeeklyPlanManager?.loadExistingPlan?.();
    if (selectId === 'menuTarget') window.loadMenuHistory?.();

    if (select.dataset.targetPersistenceBound !== 'true') {
        select.addEventListener('change', () => {
            const mainProfile = window.currentProfile?.ana_kullanici;
            const targetType = select.value === 'aile'
                ? 'family'
                : (select.value === 'kendim' || (mainProfile && select.value === mainProfile.id) ? 'self' : 'member');
            window.CureMenuAnalytics?.track?.('family_profile_switched', { feature: 'family', metadata: { target_type: targetType } });
            TargetStore.set(select.value, selectId);  // diğer seçiciler + CureBot + listeler olayla güncellenir
            if (selectId === 'groceryTarget') window.openSmartGrocery?.();
        });
        select.dataset.targetPersistenceBound = 'true';
    }
}

function updatePlanDropdown(profil) {
    const familyMembers = Array.isArray(profil?.aile_uyeleri) ? profil.aile_uyeleri : [];
    TARGET_SELECT_IDS
        .forEach(selectId => {
            if (document.getElementById(selectId)) {
                populateTargetSelect(selectId, familyMembers);
            }
        });
    // Seçiciler geçerli değere indi (silinmiş/sahte kimlik `kendim`e düşer); sahibe ve CureBot'a bildir.
    const secici = TARGET_SELECT_IDS.map(id => document.getElementById(id)).find(Boolean);
    TargetStore.set(secici ? secici.value : TargetStore.get(), 'profil');
}

const YAKINLIK_LABELS = { ogul: 'Oğlum', kiz: 'Kızım', es: 'Eşim', anne: 'Annem', baba: 'Babam', kardes: 'Kardeşim', diger: 'Diğer' };

function _resetMemberForm() {
    const editEl = document.getElementById('m_edit_id');
    if (editEl) editEl.value = '';
    const titleEl = document.getElementById('addModalTitle');
    if (titleEl) titleEl.textContent = 'Yeni kişi ekle';
    ['m_ad', 'm_yas', 'm_boy', 'm_kilo', 'm_yakinlik', 'm_cinsiyet', 'm_aktivite', 'm_hastaliklar', 'm_alerjiler', 'm_ilaclar', 'm_tibbi', 'm_notlar', 'm_takviyeler', 'm_su', 'm_ogun', 'm_hazirlama']
        .forEach(id => { const el = document.getElementById(id); if (el) el.value = ''; });
    renderIntoleransSecimi('m_intoleranslar', []);
    const hedef = document.getElementById('m_hedef');
    if (window.ProfileGoals && hedef) window.ProfileGoals.populateSelect(hedef, '');
}

// KVKK aile beyanı (Görev 21c): yeni aile üyesi eklerken zorunlu, önceden işaretsiz; metin sunucudan sürümüyle gelir.
let _aileBeyani = null;

function _beyanEtiketiYaz() {
    const etiket = document.getElementById('m_aile_beyan_etiket');
    const uyari = document.getElementById('m_aile_beyan_uyari');
    if (!etiket || !_aileBeyani) return;
    const yas = parseInt(document.getElementById('m_yas')?.value, 10);
    const kucuk = Number.isFinite(yas) && yas < 18;
    // Yaşa göre ilgili cümle kalın yazılır; metnin kendisi değişmez.
    const vurgu = kucuk
        ? '18 yaşından küçükse velisi/vasisiyim'
        : 'kendisini bu Aydınlatma Metni hakkında bilgilendirdim ve verilerinin bu amaçla işlenmesine açık rızasını aldım';
    const metin = _aileBeyani.metin;
    const i = metin.indexOf(vurgu);
    if (i < 0) { etiket.textContent = metin; } else {
        const kalin = document.createElement('strong');
        kalin.textContent = vurgu;
        etiket.replaceChildren(metin.slice(0, i), kalin, metin.slice(i + vurgu.length));
    }
    uyari.textContent = kucuk ? 'Bu kişi 18 yaşından küçük: yalnızca velisi veya vasisi olarak ekleyebilirsin.' : '';
    uyari.classList.toggle('hidden', !kucuk);
    document.getElementById('m_aile_beyan_surum').textContent = `Metin sürümü: ${_aileBeyani.surum}`;
}

async function _beyanHazirla(goster) {
    const alan = document.getElementById('m_aile_beyan_alani');
    if (!alan) return;
    alan.classList.toggle('hidden', !goster);
    const kutu = document.getElementById('m_aile_beyan');
    if (kutu) kutu.checked = false; // önceden işaretli olamaz
    if (!goster) return;
    if (!_aileBeyani) {
        try {
            const res = await fetch(API + '/api/legal/aile-beyan');
            if (res.ok) _aileBeyani = await res.json();
        } catch (_) { /* metin yüklenemezse kutu işaretlenemez, ekleme yapılamaz */ }
    }
    _beyanEtiketiYaz();
    const yasKutusu = document.getElementById('m_yas');
    if (yasKutusu && !yasKutusu.dataset.beyanDinleyici) {
        yasKutusu.dataset.beyanDinleyici = '1';
        yasKutusu.addEventListener('input', _beyanEtiketiYaz);
    }
}

function openAddMember() {
    _resetMemberForm();
    _beyanHazirla(!!(window.currentProfile && window.currentProfile.ana_kullanici));
    document.getElementById('addModal')?.classList.remove('hidden');
}

async function editMember(uyeId) {
    const member = (window.currentProfile?.aile_uyeleri || []).find(item => item.id === uyeId);
    if (!member) return;
    _resetMemberForm();
    _beyanHazirla(false);
    await renderIntoleransSecimi('m_intoleranslar', member.intoleranslar);
    const setVal = (id, value) => { const el = document.getElementById(id); if (el) el.value = value ?? ''; };
    document.getElementById('m_edit_id').value = uyeId;
    const titleEl = document.getElementById('addModalTitle');
    if (titleEl) titleEl.textContent = 'Aile üyesini düzenle';
    setVal('m_ad', member.ad);
    setVal('m_yas', member.yas);
    setVal('m_cinsiyet', member.cinsiyet);
    setVal('m_yakinlik', member.yakinlik);
    setVal('m_aktivite', member.aktivite_duzeyi);
    setVal('m_boy', member.boy);
    setVal('m_kilo', member.kilo);
    setVal('m_hastaliklar', (member.hastaliklar || []).join(', '));
    setVal('m_alerjiler', (member.alerjiler || []).join(', '));
    setVal('m_ilaclar', (member.ilaclar || []).join(', '));
    setVal('m_tibbi', member.tibbi_gecmis);
    setVal('m_notlar', [member.notlar, listeDisiIntoleransNotu(member.intoleranslar)].filter(Boolean).join(' '));
    setVal('m_takviyeler', (member.takviyeler || []).join(', '));
    setVal('m_su', member.su_tuketimi);
    setVal('m_ogun', member.ogun_duzeni);
    setVal('m_hazirlama', member.yemek_hazirlama);
    const hedef = document.getElementById('m_hedef');
    if (window.ProfileGoals && hedef) window.ProfileGoals.populateSelect(hedef, member.hedef);
    document.getElementById('addModal')?.classList.remove('hidden');
}

async function addMember() {
    const user = window.AuthManager.getUser();
    const editId = (document.getElementById('m_edit_id')?.value || '').trim();
    // Karari kayitli bayraga degil, bu oturumun gercek profiline gore ver;
    // aksi halde bayat localStorage ana profili ezebilir.
    const hasMainProfile = !!(window.currentProfile && window.currentProfile.ana_kullanici);
    const endpoint = editId ? ('/api/family/' + editId) : (hasMainProfile ? '/api/family/add' : '/api/profile/save');
    const method = editId ? 'PUT' : 'POST';

    const ad_val = document.getElementById('m_ad').value.trim();
    const nameRegex = /^[A-Za-z\u00C7\u00E7\u011E\u011F\u0130\u0131\u00D6\u00F6\u015E\u015F\u00DC\u00FC\s]+$/;
    if (!ad_val || !nameRegex.test(ad_val) || ad_val.length > 40) {
        alert('Lütfen geçerli bir ad girin (sadece harfler, maks 40 karakter).');
        return;
    }

    // Saglik baglami: yas/boy/kilo uydurulmus varsayilanla saklanmamali.
    // Cocuk/ileri yas senaryolarinda yanlis default guvenlik degerlendirmesini bozar.
    const yas_val = parseInt(document.getElementById('m_yas').value, 10);
    const boy_val = parseInt(document.getElementById('m_boy').value, 10);
    const kilo_val = parseFloat(document.getElementById('m_kilo').value);
    if (!Number.isFinite(yas_val) || yas_val < 1 || yas_val > 100) {
        alert('Lütfen geçerli bir yaş girin (1-100). Sağlık önerileri yaşa göre değerlendirildiği için bu alan gereklidir.');
        return;
    }
    if (!Number.isFinite(boy_val) || boy_val < 1 || boy_val > 250) {
        alert('Lütfen geçerli bir boy girin (1-250 cm).');
        return;
    }
    if (!Number.isFinite(kilo_val) || kilo_val < 1 || kilo_val > 200) {
        alert('Lütfen geçerli bir kilo girin (1-200 kg).');
        return;
    }
    const cinsiyet_val = document.getElementById('m_cinsiyet').value;
    if (!cinsiyet_val) {
        alert('Lütfen cinsiyet seçin.');
        return;
    }

    const aileEkleniyor = endpoint === '/api/family/add';
    if (aileEkleniyor && (!_aileBeyani || !document.getElementById('m_aile_beyan')?.checked)) {
        alert('Aile üyesi eklemek için aile üyesi ekleme beyanını onaylamalısın.');
        return;
    }

    const body = {
        ...(aileEkleniyor ? { aile_beyan_surumu: _aileBeyani.surum } : {}),
        ad: ad_val,
        yas: yas_val,
        cinsiyet: cinsiyet_val,
        yakinlik: document.getElementById('m_yakinlik')?.value || null,
        aktivite_duzeyi: document.getElementById('m_aktivite')?.value || null,
        boy: boy_val,
        kilo: kilo_val,
        hastaliklar: parseListInput(document.getElementById('m_hastaliklar').value),
        alerjiler: parseListInput(document.getElementById('m_alerjiler').value),
        ilaclar: parseListInput(document.getElementById('m_ilaclar').value),
        intoleranslar: okuIntoleransSecimi('m_intoleranslar'),
        takviyeler: parseListInput(document.getElementById('m_takviyeler').value),
        su_tuketimi: document.getElementById('m_su')?.value || null,
        ogun_duzeni: document.getElementById('m_ogun')?.value || null,
        yemek_hazirlama: document.getElementById('m_hazirlama')?.value || null,
        hedef: document.getElementById('m_hedef').value,
        tibbi_gecmis: document.getElementById('m_tibbi').value.trim() || null,
        notlar: document.getElementById('m_notlar').value.trim() || null,
    };

    try {
        const { res, data } = await safeFetchJson(API + endpoint, {
            method: method,
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(body),
        });
        if (data && data.success) {
            if (!editId) {
                window.CureMenuAnalytics?.track?.(hasMainProfile ? 'family_profile_created' : 'health_profile_completed', { feature: hasMainProfile ? 'family' : 'profile', metadata: { target_type: hasMainProfile ? 'family' : 'self' } });
                if (!hasMainProfile) {
                    localStorage.setItem('cm_has_profile', 'true');
                    localStorage.setItem('cm_onboarding_done', 'true');
                    localStorage.setItem('cm_kullanici_adi', ad_val);
                }
            }
            document.getElementById('addModal').classList.add('hidden');
            _resetMemberForm();
            loadProfile();
        } else { alert(apiHataMesaji(data, 'Hata oluştu')); }
    } catch (e) { alert('Bağlantı kurulamadı. Lütfen birazdan tekrar deneyin.'); }
}

async function deleteMember(uyeId) {
    if (!confirm('Bu üyeyi silmek istediğinize emin misiniz?')) return;
    const user = window.AuthManager.getUser();
    try {
        const { res, data } = await safeFetchJson(API + '/api/family/' + uyeId, { method: 'DELETE' });
        if (res.ok && data?.success) loadProfile();
        else alert(apiHataMesaji(data, 'Üye silinemedi.'));
    } catch (e) { alert(baglantiHatasi(e)); }
}

function renderHealthProfile(profil) {
    const root = document.getElementById('healthProfileSummary');
    if (root) root.remove(); // Remove the summary section as requested
    window.GoalCard?.load?.(); // profil yüklenince/güncellenince hedef kartı yenilenir
}

function renderEmptyFamily() {
    const grid = document.getElementById('familyGrid');
    if (!grid) return;
    grid.innerHTML = emptyState('group_add', 'Henüz profil yok', 'İlk profil oluşturulduğunda veya aile üyesi eklendiğinde burada görünür.');
}

function renderFamily(profil) {
    const grid = document.getElementById('familyGrid');
    if (!grid) return;
    grid.innerHTML = '';
    const members = [];
    if (profil?.ana_kullanici) members.push({ ...profil.ana_kullanici, isMain: true });
    (profil?.aile_uyeleri || []).forEach(u => members.push({ ...u, isMain: false }));
    if (!members.length) {
        renderEmptyFamily();
        return;
    }

    grid.innerHTML = members.map(member => {
        const diseases = member.hastaliklar || [];
        const allergies = member.alerjiler || [];
        const meds = member.ilaclar || [];
        const memberId = escapeHtml(member.id || '');
        const isMain = member.isMain;
        return `
            <article class="rounded-xl border border-outline-variant bg-surface-container-low p-6 transition hover:border-primary">
                <div class="flex items-start justify-between gap-2">
                    <div>
                        <h4 class="font-display text-xl font-bold text-on-surface">${escapeHtml(member.ad || 'İsimsiz')}</h4>
                        ${(!isMain && member.yakinlik) ? `<p class="text-xs text-on-surface-variant">${escapeHtml(YAKINLIK_LABELS[member.yakinlik] || member.yakinlik)}</p>` : ''}
                    </div>
                    <div class="flex items-center gap-2">
                        <span class="rounded-full bg-primary-container px-3 py-1 text-xs font-bold text-primary">${isMain ? 'Ana Profil' : 'Aile Üyesi'}</span>
                        ${!isMain ? `<button type="button" onclick="window.ProfileManager.editMember('${memberId}')" class="btn-icon" title="Düzenle" aria-label="Düzenle"><span class="material-symbols-outlined text-[18px]">edit</span></button>` : ''}
                    </div>
                </div>
                <div class="mt-4 grid gap-4">
                    <div><p class="metric-label font-bold">Hastalıklar</p><div class="mt-2 flex flex-wrap gap-2">${diseases.length ? diseases.map(v => `<span class="status-pill status-warn">${escapeHtml(v)}</span>`).join('') : '<span class="text-sm text-on-surface-variant">Kayıt yok</span>'}</div></div>
                    <div><p class="metric-label font-bold">Alerjiler</p><div class="mt-2 flex flex-wrap gap-2">${allergies.length ? allergies.map(v => `<span class="status-pill status-risk">${escapeHtml(v)}</span>`).join('') : '<span class="text-sm text-on-surface-variant">Kayıt yok</span>'}</div></div>
                    <div><p class="metric-label font-bold">İlaçlar</p><div class="mt-2 flex flex-wrap gap-2">${meds.length ? meds.map(v => `<span class="status-pill status-info">${escapeHtml(v)}</span>`).join('') : '<span class="text-sm text-on-surface-variant">Kayıt yok</span>'}</div>${ilacTaninmadiUyarisi(member.id)}</div>
                    ${member.notlar ? `<div><p class="metric-label font-bold">Ek not</p><p class="mt-2 rounded-lg bg-surface-container-lowest p-3 text-sm leading-6 text-on-surface-variant">${escapeHtml(member.notlar)}</p></div>` : ''}
                </div>
            </article>`;
    }).join('');
}

function renderMedicationOverview(profil) {
    const listRoot = document.getElementById('medicationList');
    const riskRoot = document.getElementById('medicationRiskPanel');
    if (!listRoot && !riskRoot) return;

    const members = [];
    if (profil?.ana_kullanici) members.push({ ...profil.ana_kullanici, scope: 'Ana profil' });
    (profil?.aile_uyeleri || []).forEach(member => members.push({ ...member, scope: 'Aile profili' }));
    const rows = members.flatMap(member => (member.ilaclar || []).map(ilac => ({ ilac, member })));

    if (listRoot) {
        listRoot.innerHTML = rows.length
            ? rows.map(row => `
                <article class="rounded-lg border border-outline-variant bg-surface-container-low p-4">
                    <p class="font-bold text-on-surface">${escapeHtml(row.ilac)}</p>
                    <p class="mt-1 text-sm text-on-surface-variant">${escapeHtml(row.member.ad || row.member.scope)} · ${escapeHtml(row.member.scope)}</p>
                </article>`).join('')
            : emptyState('medication', 'Kayıtlı ilaç yok', 'İlaç eklediğinde yemek önerileri buna göre daha dikkatli kontrol edilir.');
    }

    if (riskRoot) {
        riskRoot.innerHTML = `
            <div class="rounded-lg border border-outline-variant bg-surface-container-low p-4">
                <p class="font-bold text-on-surface">Dikkat edilmesi gereken eşleşmeler</p>
                <p class="mt-1 text-sm leading-6 text-on-surface-variant">İlaçlarınla birlikte sakıncalı olabilecek bir yiyecek fark edilirse burada sade bir uyarı olarak görünür.</p>
            </div>
            <div class="rounded-lg border border-outline-variant bg-surface-container-low p-4">
                <p class="font-bold text-on-surface">Kaynaklı açıklamalar</p>
                <p class="mt-1 text-sm leading-6 text-on-surface-variant">Bir öneri kaynak bilgisiyle desteklenirse detayını karar geçmişinde görebilirsin. Veri yoksa CureMenu bunu varmış gibi göstermez.</p>
            </div>`;
    }
}

    window.ProfileManager = {
        init() {
        },
        parseListInput,
        appendChipValue,
        renderIlacChips,
        renderGuvenlikBadge,
        loadProfile,
        checkOnboarding,
        showOnboarding,
        completeOnboarding,
        openProfileEditor,
        updatePlanDropdown,
        addMember,
        openAddMember,
        editMember,
        deleteMember,
        renderHealthProfile,
        renderEmptyFamily,
        renderFamily,
        renderMedicationOverview,
        getTargetCacheContext,
        historyMatchesTargetContext,
        populateTargetSelect
    };
    window.ProfileFamilyManager = window.ProfileManager;

    window.loadProfile = loadProfile;
    window.checkOnboarding = checkOnboarding;
    window.showOnboarding = showOnboarding;
    window.openProfileEditor = openProfileEditor;
    window.completeOnboarding = completeOnboarding;
    window.updatePlanDropdown = updatePlanDropdown;
    window.populateTargetSelect = populateTargetSelect;
    window.addMember = addMember;
    window.openAddMember = openAddMember;
    window.editMember = editMember;
    window.deleteMember = deleteMember;
    window.renderHealthProfile = renderHealthProfile;
    window.renderEmptyFamily = renderEmptyFamily;
    window.renderFamily = renderFamily;
    window.renderMedicationOverview = renderMedicationOverview;
})();
