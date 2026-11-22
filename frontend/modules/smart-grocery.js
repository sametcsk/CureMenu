(function() {
let smartGroceryEventsBound = false;

async function planFingerprint(text) {
    // Same fingerprint the backend uses (SHA-256 of the plan text, first 16 hex),
    // so a persisted budget report is matched to the exact weekly plan it was
    // built from. Falls back to '' (backend then skips the stale check).
    try {
        const digest = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(text || ''));
        return Array.from(new Uint8Array(digest)).map(b => b.toString(16).padStart(2, '0')).join('').slice(0, 16);
    } catch (e) {
        return '';
    }
}

function renderBudgetResult(container, rapor, targetLabel) {
    if (!container) return;
    const currentYear = new Date().getFullYear();
    const formatted = formatMarkdownSafe(rapor);
    const label = targetLabel || 'Seçili hedef kişi';
    container.innerHTML = `
    <div class="bg-surface-container-low rounded-lg p-6 border border-secondary/20 shadow-inner">
        <div class="mb-5 rounded-lg bg-primary-container/30 p-4 text-on-surface">
            <h3 class="font-display text-2xl font-bold">Plan Alışverişi ve Bütçesi</h3>
            <p class="mt-1 text-sm">${escapeHtml(label)} için bu haftalık planın gerekli ürünleri ve ${currentYear} Türkiye geneli tahmini fiyatlara göre yaklaşık bütçesi.</p>
        </div>
        <div class="mb-5 rounded-lg border border-warning/20 bg-warning-container p-4 text-sm text-on-surface-variant">Fiyatlar canlı market fiyatı değildir; Türkiye geneli tahmini aralık olarak değerlendirilmelidir.</div>
        <div class="prose prose-sm max-w-none font-body-md text-on-surface
                prose-table:w-full prose-table:border-collapse prose-table:border prose-table:border-outline-variant/30
                prose-th:bg-surface-container-high prose-th:p-2 prose-th:text-left prose-th:font-label-md prose-th:border prose-th:border-outline-variant/30
                prose-td:p-2 prose-td:border prose-td:border-outline-variant/30 prose-tr:even:bg-surface-container-lowest prose-tr:odd:bg-surface/50">
            ${formatted}
        </div>
    </div>`;
}

function currentBudgetTargetLabel() {
    const targetSelect = document.getElementById('planTarget');
    return targetSelect?.selectedOptions?.[0]?.textContent?.trim() || 'Seçili hedef kişi';
}

async function calculateBudget() {
    if (!window.currentPlanText) return;
    const user = getUser();
    const resultDiv = document.getElementById('budgetResult');
    const currentYear = new Date().getFullYear();
    const target = document.getElementById('planTarget')?.value || 'kendim';

    resultDiv.innerHTML = `<div class="text-center py-8"><div class="loading-dots flex gap-2 justify-center mb-4"><span class="w-3 h-3 rounded-full bg-secondary inline-block"></span><span class="w-3 h-3 rounded-full bg-secondary inline-block"></span><span class="w-3 h-3 rounded-full bg-secondary inline-block"></span></div><p class="text-on-surface-variant font-body-md" id="budgetLoadingText">${currentYear} Türkiye geneli tahmini hazırlanıyor...<br/>Fiyatlar canlı market verisi değildir.</p></div>`;

    // Yalnız konum: backend izin listesi (harf, rakam, boşluk , . -) dışındaki `;` 400'e düşürüyordu.
    // "Canlı fiyat değildir" uyarısını rapora backend kendisi ekler.
    const locationStr = `Türkiye geneli, ${currentYear}`;

    try {
        const { res, data } = await safeFetchJson(API + '/api/shopping-list', {
            method: 'POST', headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ plan_metni: window.currentPlanText, location_info: locationStr, kimin_icin: target })
        });

        if (data && data.success) {
            window.CureMenuAnalytics?.track?.('grocery_list_created', { feature: 'grocery', metadata: { result: 'success' } });
            renderBudgetResult(resultDiv, data.rapor, currentBudgetTargetLabel());
        } else {
            renderTextState(resultDiv, apiHataMesaji(data, 'Rapor oluşturulamadı.'), 'text-center py-4 text-error');
        }
    } catch (e) {
        renderTextState(resultDiv, baglantiHatasi(e), 'text-center py-4 text-error');
    }
}

async function restoreBudgetResult(target) {
    // Backend source-of-truth restore for the budget/shopping report: survives
    // F5 / logout-login for the same account + target + weekly plan. A report
    // built from a different plan is reported stale and NOT shown.
    const resultDiv = document.getElementById('budgetResult');
    if (!resultDiv || !window.currentPlanText) return;
    const kimin_icin = target || document.getElementById('planTarget')?.value || 'kendim';
    try {
        const planRef = await planFingerprint(window.currentPlanText);
        const url = API + '/api/shopping-list/saved?kimin_icin=' + encodeURIComponent(kimin_icin)
            + (planRef ? '&plan_ref=' + planRef : '');
        const { res, data } = await safeFetchJson(url);
        if (res.ok && data?.saved?.rapor) {
            renderBudgetResult(resultDiv, data.saved.rapor, currentBudgetTargetLabel());
        }
    } catch (e) { /* no persisted report; leave the area empty */ }
}

function ensureSmartGroceryModal() {
    let modal = document.getElementById('smartGroceryModal');
    if (modal) return modal;
    modal = document.createElement('div');
    modal.id = 'smartGroceryModal';
    modal.dataset.modal = 'true';
    modal.className = 'fixed inset-0 z-[180] hidden items-center justify-center p-4';
    modal.innerHTML = `
        <div class="absolute inset-0 bg-on-background/50 backdrop-blur-sm" data-grocery-action="close"></div>
        <div class="card relative flex max-h-[90vh] w-full max-w-5xl flex-col overflow-hidden">
            <div class="flex items-center justify-between border-b border-outline-variant p-5">
                <div>
                    <h3 class="font-display text-2xl font-bold">Plan Alışverişi ve Bütçesi</h3>
                    <p class="mt-1 text-sm text-on-surface-variant">Bu haftalık plan için gerekli ürünler ve Türkiye geneli tahmini bütçe aralığı.</p>
                </div>
                <div class="flex items-center gap-4">
                    <select id="groceryTarget" class="rounded-lg border-outline-variant bg-surface-container-low px-4 py-2 text-sm font-bold"></select>
                    <button type="button" data-grocery-action="close" class="btn-icon"><span class="material-symbols-outlined">close</span></button>
                </div>
            </div>
            <div id="smartGroceryContent" class="chat-scroll overflow-y-auto p-5"></div>
        </div>`;
    document.body.appendChild(modal);
    return modal;
}

function closeSmartGrocery() {
    const modal = document.getElementById('smartGroceryModal');
    if (modal) {
        modal.classList.add('hidden');
        modal.classList.remove('flex');
    }
}

function bindSmartGroceryEvents() {
    if (smartGroceryEventsBound) return;
    smartGroceryEventsBound = true;
    document.addEventListener('click', async (event) => {
        const trigger = event.target.closest('[data-grocery-action]');
        if (!trigger) return;
        const action = trigger.dataset.groceryAction;
        if (!action) return;
        event.preventDefault();

        if (action === 'open') {
            await openSmartGrocery();
        } else if (action === 'close') {
            closeSmartGrocery();
        } else if (action === 'calculate-budget') {
            await calculateBudget();
        } else if (action === 'feedback') {
            await sendFeedback(trigger.dataset.meal || trigger.dataset.itemName || '');
        }
    });
}

async function openSmartGrocery() {
    const modal = ensureSmartGroceryModal();
    const groceryTarget = document.getElementById('groceryTarget');
    if (groceryTarget && window.currentProfile) {
        const familyMembers = Array.isArray(window.currentProfile.aile_uyeleri) ? window.currentProfile.aile_uyeleri : [];
        if (window.populateTargetSelect) {
            window.populateTargetSelect('groceryTarget', familyMembers);
        }
    }
    const content = document.getElementById('smartGroceryContent');
    const target = groceryTarget?.value || 'kendim';
    modal.classList.remove('hidden');
    modal.classList.add('flex');
    window.CureMenuAnalytics?.track?.('grocery_opened', { feature: 'grocery' });
    if (!window.currentPlanText) {
        content.innerHTML = emptyState('shopping_cart', 'Plan bulunamadı', 'Akıllı sepet için önce haftalık plan oluşturman gerekiyor.');
        return;
    }
    // Backend source-of-truth first: survives F5 / route change / cleared cache /
    // new device, regardless of the volatile fingerprint. localStorage below is
    // only a fast display cache.
    try {
        let planRef = '';
        try {
            const digest = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(window.currentPlanText || ''));
            planRef = Array.from(new Uint8Array(digest)).map(b => b.toString(16).padStart(2, '0')).join('').slice(0, 16);
        } catch (e) { /* plan_ref optional */ }
        const savedUrl = API + '/api/smart-grocery/saved?kimin_icin=' + encodeURIComponent(target)
            + (planRef ? '&plan_ref=' + planRef : '');
        const { res: savedRes, data: savedData } = await safeFetchJson(savedUrl);
        if (savedRes.ok && savedData?.saved) {
            renderSmartGrocery(savedData.saved);
            return;
        }
    } catch (e) { /* fall through to cache/generate */ }

    const context = window.ProfileManager?.getTargetCacheContext?.(target);
    const cacheKey = context
        ? `cm_grocery_${context.accountKey}_${context.targetScope}_${context.targetId}_${context.profileFingerprint}`
        : `cm_grocery_${target}`;

    const cachedStr = localStorage.getItem(cacheKey);
    if (cachedStr) {
        try {
            const cached = JSON.parse(cachedStr);
            if (cached.planText === window.currentPlanText) {
                renderSmartGrocery(cached.data);
                return;
            }
        } catch(e) {}
    }

    content.innerHTML = `<div class="py-16 text-center text-on-surface-variant"><div class="loading-dots flex gap-2 justify-center mb-4"><span class="w-3 h-3 rounded-full bg-primary inline-block"></span><span class="w-3 h-3 rounded-full bg-primary inline-block"></span><span class="w-3 h-3 rounded-full bg-primary inline-block"></span></div><p>Sepet sağlık profiline göre hazırlanıyor...</p></div>`;

    try {
        const { res, data } = await safeFetchJson(API + '/api/smart-grocery', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                weekly_plan: window.currentPlanText,
                kimin_icin: target,
                location_context: 'Türkiye'
            })
        });
        if (!res.ok || !data?.success) {
            renderTextState(content, apiHataMesaji(data, 'Akıllı sepet hazırlanamadı.'), 'rounded-lg border border-error/20 bg-error-container p-5 text-on-error-container');
            return;
        }
        localStorage.setItem(cacheKey, JSON.stringify({ planText: window.currentPlanText, data }));
        window.CureMenuAnalytics?.track?.('grocery_list_created', { feature: 'grocery', metadata: { result: 'success' } });
        renderSmartGrocery(data);
    } catch (e) {
        renderTextState(content, baglantiHatasi(e), 'rounded-lg border border-error/20 bg-error-container p-5 text-on-error-container');
    }
}

function groceryStatusClass(status) {
    const map = {
        safe: 'status-ok',
        caution: 'status-warn',
        avoid: 'status-risk',
        unknown: 'status-info',
    };
    return map[status] || 'status-info';
}

function groceryStatusLabel(status) {
    const map = {
        safe: 'Uygun',
        caution: 'Dikkat',
        avoid: 'Kaçın',
        unknown: 'Belirsiz',
    };
    return map[status] || 'Belirsiz';
}

function groceryPriceRange(item) {
    if (item.estimated_min_price == null || item.estimated_max_price == null) {
        return 'Fiyatlandırmaya alınmadı';
    }
    return `${Number(item.estimated_min_price || 0).toLocaleString('tr-TR')} TL - ${Number(item.estimated_max_price || 0).toLocaleString('tr-TR')} TL`;
}

function renderSmartGrocery(data) {
    const content = document.getElementById('smartGroceryContent');
    if (!content) return;
    const categoryLabels = {
        protein: 'Protein',
        sebze_meyve: 'Sebze & meyve',
        sut_urunleri: 'Süt ürünleri',
        bakliyat: 'Bakliyat',
        tahil: 'Tahıl',
        yag: 'Yağ',
        temel_gida: 'Temel gıda',
    };
    const categoryHtml = Object.entries(data.categories || {})
        .filter(([, items]) => Array.isArray(items) && items.length)
        .map(([category, items]) => `
            <section class="rounded-lg border border-outline-variant bg-surface p-4">
                <h4 class="mb-3 font-display text-xl font-bold text-on-surface">${escapeHtml(categoryLabels[category] || category)}</h4>
                <div class="grid gap-3">
                    ${items.map(item => `
                        <article class="rounded-lg bg-surface-container-low p-4">
                            <div class="flex flex-col gap-3 md:flex-row md:items-start md:justify-between">
                                <div class="min-w-0">
                                    <p class="font-bold text-on-surface">${escapeHtml(item.name)}</p>
                                    <p class="mt-1 text-sm text-on-surface-variant">${escapeHtml(item.estimated_quantity || 'Tahmini miktar')}</p>
                                    <p class="mt-2 text-sm text-on-surface-variant">${escapeHtml(item.reason || '')}</p>
                                </div>
                                <div class="flex flex-col items-start gap-2 md:items-end">
                                    <span class="status-pill ${groceryStatusClass(item.health_status)}">${groceryStatusLabel(item.health_status)}</span>
                                    <span class="text-sm font-bold text-primary">${groceryPriceRange(item)}</span>
                                </div>
                            </div>
                        </article>`).join('')}
                </div>
            </section>`)
        .join('');
    const excludedHtml = (data.excluded_items || [])
        .map(item => `
            <article class="rounded-lg border border-error/20 bg-error-container/30 p-4">
                <div class="flex flex-col gap-3 md:flex-row md:items-start md:justify-between">
                    <div class="min-w-0">
                        <p class="font-bold text-on-surface">${escapeHtml(item.name)}</p>
                        <p class="mt-1 text-sm text-on-surface-variant">${escapeHtml(item.estimated_quantity || 'Belirtilmedi')}</p>
                        <p class="mt-2 text-sm text-on-surface-variant">${escapeHtml(item.reason || '')}</p>
                    </div>
                    <div class="flex flex-col items-start gap-2 md:items-end">
                        <span class="status-pill status-risk">${groceryStatusLabel(item.health_status)}</span>
                        <span class="text-sm font-bold text-error">${groceryPriceRange(item)}</span>
                    </div>
                </div>
            </article>`)
        .join('');
    const decisionHtml = data.decision_id
        ? '<div class="mb-5 rounded-lg border border-outline-variant bg-surface p-4 text-sm text-on-surface-variant">Sepet önerileri, profiliniz ve güvenlik kontrolleri dikkate alınarak değerlendirildi.</div>'
        : '';

    content.innerHTML = `
        <div class="mb-5 grid gap-3 md:grid-cols-4">
            <div class="quiet-card p-4"><p class="metric-label">Toplam aralık</p><p class="mt-1 font-display text-2xl font-bold">${Number(data.estimated_min_total || 0).toLocaleString('tr-TR')} TL - ${Number(data.estimated_max_total || 0).toLocaleString('tr-TR')} TL</p></div>
            <div class="quiet-card p-4"><p class="metric-label">Uygun</p><p class="mt-1 font-display text-2xl font-bold">${data.health_safe_total_items || 0}</p></div>
            <div class="quiet-card p-4"><p class="metric-label">Dikkat</p><p class="mt-1 font-display text-2xl font-bold">${data.caution_items || 0}</p></div>
            <div class="quiet-card p-4"><p class="metric-label">Kaçın</p><p class="mt-1 font-display text-2xl font-bold">${data.avoid_items || 0}</p></div>
        </div>
        <div class="mb-5 rounded-lg border border-warning/20 bg-warning-container p-4 text-sm text-on-surface-variant">${escapeHtml(data.disclaimer || 'Stok ve fiyat bilgisi doğrulanmadı; markete göre değişebilir.')}</div>
        <p class="mb-5 text-on-surface-variant">${escapeHtml(data.recommendation_summary || '')}</p>
        <div class="grid gap-4 xl:grid-cols-2">${categoryHtml || emptyState('shopping_cart', 'Sepet kalemi bulunamadı', 'Haftalık plan oluşturulduğunda alışveriş listesi burada görünür.')}</div>
        <div class="mt-6 rounded-lg border border-outline-variant bg-surface p-4">
            <h4 class="mb-3 font-display text-xl font-bold">Haritada manuel kontrol</h4>
            <div class="flex flex-wrap gap-2">
                ${(data.market_search_links || []).map(link => `<a class="btn-secondary px-4 py-2 text-sm font-bold" href="${escapeHtml(link.url)}" target="_blank" rel="noopener">${escapeHtml(link.market || 'Market')}</a>`).join('')}
            </div>
        </div>`;
    if (decisionHtml) {
        content.querySelector('.mb-5.grid')?.insertAdjacentHTML('afterend', decisionHtml);
    }
    if (excludedHtml) {
        content.querySelector('.mt-6.rounded-lg')?.insertAdjacentHTML('beforebegin', `
        <section class="mt-6 rounded-lg border border-error/20 bg-surface p-4">
            <h4 class="mb-3 font-display text-xl font-bold">Sağlık nedeniyle dışlandı</h4>
            <div class="grid gap-3">${excludedHtml}</div>
        </section>`);
    }
}

// Global olarak çağrılabilmesi için window objesine ekliyoruz
// Weekly recipe modal behavior lives in frontend/modules/weekly-actions.js.

async function sendFeedback(yemekAdi) {
    if (!yemekAdi) return;
    const user = getUser();
    const kimin_icin = document.getElementById('groceryTarget')?.value || 'kendim';
    try {
        const { res, data } = await safeFetchJson(API + '/api/feedback', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                yemek_adi: yemekAdi,
                kimin_icin,
            }),
        });
        if (res.ok && data?.success) { window.CureMenuAnalytics?.track?.('meal_feedback_submitted', { feature: 'meal_feedback', metadata: { action_id: 'meal_feedback' } }); alert(data.message || 'Geri bildiriminiz kaydedildi.'); }
        else alert(apiHataMesaji(data, 'Geri bildirim kaydedilemedi.'));
    } catch (e) {
        alert(baglantiHatasi(e));
    }
}

    window.SmartGrocery = {
        init() {
            bindSmartGroceryEvents();
        },
        bindSmartGroceryEvents,
        calculateBudget,
        ensureSmartGroceryModal,
        closeSmartGrocery,
        openSmartGrocery,
        groceryStatusClass,
        groceryStatusLabel,
        groceryPriceRange,
        renderSmartGrocery,
        renderBudgetResult,
        restoreBudgetResult,
        sendFeedback
    };

    // Maintain global references for dynamic HTML/markdown buttons
    window.sendFeedback = window.SmartGrocery.sendFeedback;
    window.calculateBudget = window.SmartGrocery.calculateBudget;
    window.openSmartGrocery = window.SmartGrocery.openSmartGrocery;
    window.closeSmartGrocery = window.SmartGrocery.closeSmartGrocery;
    window.ensureSmartGroceryModal = window.SmartGrocery.ensureSmartGroceryModal;
    window.groceryStatusClass = window.SmartGrocery.groceryStatusClass;
    window.groceryStatusLabel = window.SmartGrocery.groceryStatusLabel;
    window.groceryPriceRange = window.SmartGrocery.groceryPriceRange;
    window.renderSmartGrocery = window.SmartGrocery.renderSmartGrocery;
    window.openSmartGrocery = openSmartGrocery;
    window.bindSmartGroceryEvents = bindSmartGroceryEvents;
    bindSmartGroceryEvents();
})();
