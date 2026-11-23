/**
 * CureMenu - Weekly Plan Manager Module
 * Handles UI interactions, API calls and rendering for Weekly Plans
 */

window.WeeklyPlanManager = {
    parseHistoryMetadata(value) {
        if (!value) return {};
        if (typeof value === 'object') return value;
        try {
            return JSON.parse(value);
        } catch (_error) {
            return {};
        }
    },

    historyMatchesCurrentTarget(log, context) {
        const metadata = this.parseHistoryMetadata(log?.metadata);
        return window.ProfileManager?.historyMatchesTargetContext?.(metadata, context) ?? false;
    },

    parsePlanHistoryRecord(log, context) {
        if (!String(log?.eylem || '').toLocaleLowerCase('tr-TR').includes('plan')) return null;
        if (!this.historyMatchesCurrentTarget(log, context)) return null;
        try {
            const plan = JSON.parse(log.asistan_ciktisi || '');
            if (!plan || !Array.isArray(plan.days) || plan.days.length === 0) return null;

            const metadata = this.parseHistoryMetadata(log.metadata);
            if (metadata.profile_fingerprint
                && context.profileFingerprint
                && metadata.profile_fingerprint !== context.profileFingerprint) {
                plan.compatibility = {
                    status: 'caution',
                    tone: 'yellow',
                    label: 'Önceki profil bilgileriyle hazırlanmış plan',
                    message: 'Plan kaydınız korundu. Güncel sağlık profilinize göre kullanmadan önce planı yeniden oluşturmanız önerilir.'
                };
            }
            return plan;
        } catch (_error) {
            return null;
        }
    },

    async loadPlanFromHistory(context, loadVersion) {
        for (let page = 1; page <= 20; page += 1) {
            const { res, data } = await safeFetchJson(`${API}/api/history?page=${page}&limit=50`);
            if (loadVersion !== this.planLoadVersion) return null;
            if (!res?.ok || !data?.success) return null;

            const plan = (data.loglar || [])
                .map(log => this.parsePlanHistoryRecord(log, context))
                .find(Boolean);
            if (plan) return plan;
            if (!data.has_more) return null;
        }
        return null;
    },

    getPlanCacheKey(user, target = null) {
        const resolvedTarget = target || document.getElementById('planTarget')?.value || 'kendim';
        const context = window.ProfileManager?.getTargetCacheContext?.(resolvedTarget);
        if (context) {
            return `cm_saved_plan_json_${context.accountKey}_${context.targetScope}_${context.targetId}_${context.profileFingerprint}`;
        }
        return `cm_saved_plan_json_${user.telefon}_${resolvedTarget}`;
    },

    init() {
        const generateBtn = document.getElementById('generatePlanBtn');
        if (generateBtn) {
            generateBtn.addEventListener('click', () => this.generatePlan());
            generateBtn.disabled = false; // Görev 62: HTML'de kapalı doğar; dinleyici bağlanınca açılır (ölü tıklama yok)
        }

        // The regenerate button is created dynamically inside renderPlan

        this.loadExistingPlan();
    },

    async generatePlan() {
        if (!window.AuthManager) return;
        if (this.planRequestInFlight) return;

        try {
            this.planRequestInFlight = true;
            const generateBtn = document.getElementById('generatePlanBtn');
            if (generateBtn) generateBtn.disabled = true;
            const user = window.AuthManager.requireAuth();
            if (!user) return; // Will redirect to login

            const kimin_icin = document.getElementById('planTarget')?.value || 'kendim';
            window.CureMenuAnalytics?.track?.('weekly_plan_started', { feature: 'weekly_plan' });
            this.showLoading();

            const cacheKey = this.getPlanCacheKey(user, kimin_icin);
            const isRegeneration = localStorage.getItem(cacheKey) !== null;

            const { res, data } = await safeFetchJson(API + '/api/weekly-plan', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ kimin_icin, is_regeneration: isRegeneration })
            });

            if (data && (data.ok || data.success) && data.plan) {
                const planToRender = { ...data.plan, compatibility: data.compatibility || data.plan.compatibility || null };
                localStorage.setItem(cacheKey, JSON.stringify(planToRender));
                this.renderPlan(planToRender);
                window.CureMenuAnalytics?.track?.('weekly_plan_generated', { feature: 'weekly_plan', metadata: { result: 'success' } });
            } else {
                // 429 kota gövdesi {detail: "..."} biçimindedir; gerçek sebep gösterilsin.
                const detail = typeof data?.detail === 'string' ? data.detail : null;
                if (res?.status === 429 && detail) {
                    await this.showQuotaNotice(detail, user, kimin_icin);
                    return;
                }
                this.showError(data?.error?.message || detail || "Plan oluşturulamadı. Lütfen daha sonra tekrar deneyin.");
            }
        } catch (e) {
            console.error("WeeklyPlanManager error:", e);
            this.showError("Bağlantı kurulamadı. Lütfen internet bağlantınızı kontrol edip tekrar deneyin.");
        } finally {
            this.planRequestInFlight = false;
            const generateBtn = document.getElementById('generatePlanBtn');
            if (generateBtn) generateBtn.disabled = false;
        }
    },

    async loadExistingPlan() {
        if (!window.AuthManager) return;
        const user = window.AuthManager.getUser();
        if (!user) return;

        const target = document.getElementById('planTarget')?.value || 'kendim';
        const context = window.ProfileManager?.getTargetCacheContext?.(target);
        const loadVersion = (this.planLoadVersion || 0) + 1;
        this.planLoadVersion = loadVersion;

        // Backend source-of-truth first: a safety-passed plan survives logout/login
        // (client caches are intentionally cleared on logout), F5, and route change,
        // independent of localStorage. Never shows another account's/profile's plan.
        try {
            const { res: savedRes, data: savedData } = await safeFetchJson(
                API + '/api/weekly-plan/saved?kimin_icin=' + encodeURIComponent(target)
            );
            if (savedRes.ok && savedData?.saved?.plan && loadVersion === this.planLoadVersion) {
                const cacheKey0 = this.getPlanCacheKey(user, target);
                localStorage.setItem(cacheKey0, JSON.stringify(savedData.saved.plan));
                // Görev 72 K5: sunucu kayıtlı planı bugünkü kurallarla yeniden denetler; rozetler önbelleğe yazılmaz.
                this.renderPlan(savedData.saved.plan, savedData.hucre_uyarilari, savedData.denetlenemedi === true);
                return;
            }
        } catch (e) { /* fall through to cache/history */ }
        // Bu yükleme beklerken daha yeni bir yükleme ya da çizim olduysa, geç dönen sonuç
        // ekranı (çizilmiş planı) boş durumla ezmesin.
        if (loadVersion !== this.planLoadVersion) return;

        const cacheKey = this.getPlanCacheKey(user, target);
        const savedPlanStr = localStorage.getItem(cacheKey);
        if (savedPlanStr) {
            try {
                const plan = JSON.parse(savedPlanStr);
                this.renderPlan(plan, [], true);  // Görev 72: önbellek planı bugünkü kurallarla denetlenmedi → bant
                return;
            } catch (e) {
                localStorage.removeItem(cacheKey);
            }
        }

        this.renderEmptyState();
        if (!context) return;

        try {
            const plan = await this.loadPlanFromHistory(context, loadVersion);
            if (!plan || loadVersion !== this.planLoadVersion) return;
            localStorage.setItem(cacheKey, JSON.stringify(plan));
            this.renderPlan(plan, [], true);  // geçmiş kaydı da denetlenmedi
        } catch (_error) {
            // The empty state is already visible; history errors must not break plan creation.
        }
    },

    planHucreRozeti(rowIndex, mealType) {
        const h = (this.hucreUyarilari || []).find(x => x.gun === rowIndex && x.ogun === mealType);
        if (!h) return '';
        const neden = escapeHtml((h.gerekce || []).join(' '));
        return `<p class="text-[11px] text-error font-medium mt-1" title="${neden}">⚠️ ${escapeHtml(h.karar || '')}: güncel profiline göre değişti</p>`;
    },

    MEAL_COLUMNS: Object.freeze([
        ['breakfast', 'Kahvaltı'],
        ['lunch', 'Öğle'],
        ['dinner', 'Akşam'],
    ]),

    renderMealCellHtml(rowIndex, mealType, rawText) {
        const mealText = escapeHtml(rawText || '');
        if (!mealText) return '';
        return `${this.mealSlotButton(rowIndex, mealType, mealText)}
            ${this.planHucreRozeti(rowIndex, mealType)}
            <div class="flex flex-wrap items-center gap-x-3 gap-y-1 mt-2">
                <button type="button" class="text-primary text-[11px] underline flex items-center gap-1 hover:text-primary-container" data-weekly-action="recipe" data-meal="${mealText}">
                    <span class="material-symbols-outlined text-[12px]">restaurant</span> Tarifi Al
                </button>
                <button type="button" class="text-error text-[11px] underline flex items-center gap-1 hover:text-error/80" data-weekly-action="alternative" data-meal="${mealText}" data-gun="${rowIndex}" data-ogun="${mealType}">
                    <span class="material-symbols-outlined text-[12px]">swap_horiz</span> Alternatif öner
                </button>
            </div>`;
    },

    renderSnacksHtml(rowIndex, snacks) {
        const list = Array.isArray(snacks) ? snacks : [];
        return list.map((snack, i) => (
            this.mealSlotButton(rowIndex, `snack_${i}`, escapeHtml(snack || ''))
            + this.planHucreRozeti(rowIndex, `snack_${i}`)
        )).join('');
    },

    // Tek veri kaynağından masaüstü tablosu (>=768px) ve mobil gün kartları (<768px) üretilir; mantık kopyalanmaz.
    renderPlanViews(days) {
        let tableRows = '';
        let mobileCards = '';
        (days || []).forEach((dayData, rowIndex) => {
            const dayName = escapeHtml(dayData.day || '');
            const snacks = Array.isArray(dayData.snacks) ? dayData.snacks : [];
            const snacksHtml = this.renderSnacksHtml(rowIndex, snacks);

            let desktopCells = '';
            let mobileMeals = '';
            this.MEAL_COLUMNS.forEach(([mealType, mealLabel]) => {
                const cellHtml = this.renderMealCellHtml(rowIndex, mealType, dayData[mealType]);
                desktopCells += `<td class="p-3 text-on-surface-variant min-w-[155px] align-top">${cellHtml}</td>`;
                if (cellHtml) {
                    mobileMeals += `<div class="rounded-lg bg-surface-container-low/70 p-2.5" data-plan-meal-type="${mealType}">
                        <p class="mb-1 text-[11px] font-bold uppercase tracking-wide text-on-surface-variant">${mealLabel}</p>
                        ${cellHtml}
                    </div>`;
                }
            });
            if (snacks.length > 0) {
                mobileMeals += `<div class="rounded-lg bg-surface-container-low/70 p-2.5" data-plan-meal-type="snacks">
                    <p class="mb-1 text-[11px] font-bold uppercase tracking-wide text-on-surface-variant">Ara öğün</p>
                    <div class="flex flex-col gap-2">${snacksHtml}</div>
                </div>`;
            }

            tableRows += `<tr class="border-b border-outline-variant/30 hover:bg-surface-container/50 transition-colors">
                <td class="sticky left-0 z-10 bg-white p-3 font-medium text-on-surface whitespace-nowrap shadow-[2px_0_4px_-2px_rgba(16,32,51,0.08)]">${dayName}</td>
                ${desktopCells}
                <td class="p-3 text-on-surface-variant min-w-[135px] align-top"><div class="flex flex-col gap-2">${snacksHtml}</div></td>
            </tr>`;

            mobileCards += `<article data-plan-day-card="${rowIndex}" class="rounded-xl border border-outline-variant bg-white p-4 shadow-sm">
                <div class="mb-3 flex items-center justify-between gap-2 border-b border-outline-variant/60 pb-2.5">
                    <h3 class="font-display text-lg font-bold text-on-surface">${dayName}</h3>
                    <span data-plan-day-progress="${rowIndex}" class="day-progress rounded bg-outline-variant/20 px-2 py-0.5 text-[11px] font-bold text-on-surface-variant"></span>
                </div>
                <div class="space-y-3">${mobileMeals}</div>
            </article>`;
        });

        const desktopHtml = `<div class="hidden md:block w-full max-w-full overflow-x-auto"><table class="w-full text-left text-sm border-collapse">
            <thead>
                <tr class="bg-surface-container-high border-b border-outline-variant">
                    <th class="sticky left-0 z-10 bg-surface-container-high p-3 font-medium text-on-surface whitespace-nowrap">Gün</th>
                    ${this.MEAL_COLUMNS.map(([, label]) => `<th class="p-3 font-medium text-on-surface">${label}</th>`).join('')}
                    <th class="p-3 font-medium text-on-surface">Ara öğün</th>
                </tr>
            </thead>
            <tbody>${tableRows}</tbody>
        </table></div>`;

        const mobileHtml = `<div class="md:hidden space-y-4" data-plan-mobile-cards>${mobileCards}</div>`;
        return desktopHtml + mobileHtml;
    },

    renderPlan(plan, hucreUyarilari = [], denetlenemedi = false) {
        const resultContainer = document.getElementById('planResult');
        if (!resultContainer || !plan.days) return;
        this.hucreUyarilari = Array.isArray(hucreUyarilari) ? hucreUyarilari : [];
        // Çizilen plan, çizimden önce başlamış tüm yüklemelerden yenidir: onları geçersiz kıl.
        this.planLoadVersion = (this.planLoadVersion || 0) + 1;

        let html = `
            <div class="mb-4">
                <p id="mealComplianceLine" class="text-sm font-bold text-on-surface mb-2" aria-live="polite"></p>
                <p class="text-sm text-on-surface-variant mb-2">${window.escapeHtml ? escapeHtml(plan.summary) : plan.summary}</p>
        `;

        html += this.renderCompatibility(plan.compatibility);
        if (this.hucreUyarilari.length > 0 || denetlenemedi) {
            html += `<div class="bg-error-container text-on-error-container p-3 rounded-lg mb-4 text-xs font-medium">
                <p>⚠️ ${denetlenemedi ? 'Kayıtlı planın güncel profiline göre denetlenemedi.' : `Kayıtlı planındaki ${this.hucreUyarilari.length} öğün güncel profiline göre artık uygun olmayabilir.`} Plan kendiliğinden değiştirilmedi.</p>
                <button type="button" data-plan-yeniden class="mt-2 underline font-bold">Planı yeniden oluştur</button>
            </div>`;
        }

        if (plan.warnings && plan.warnings.length > 0) {
            html += `<div class="bg-error-container text-on-error-container p-3 rounded-lg mb-4 text-xs font-medium">`;
            plan.warnings.forEach(w => {
                html += `<p>⚠️ ${window.escapeHtml ? escapeHtml(w) : w}</p>`;
            });
            html += `</div>`;
        }

        html += `${this.renderPlanViews(plan.days)}</div>
        <div class="mt-6 flex flex-wrap justify-center gap-3">
            <button type="button" data-grocery-action="calculate-budget" class="bg-secondary text-on-secondary px-6 py-3 rounded-full font-label-md text-label-md inline-flex items-center gap-2 hover:bg-secondary/90 shadow-sm transition-all active:scale-95">
                <span class="material-symbols-outlined">shopping_cart</span>
                Alışveriş ve Bütçeyi Hesapla
            </button>
        </div>
        <div id="budgetResult" class="mt-6 w-full"></div>
        <div class="mt-4 text-right">
            <button id="regeneratePlanBtn" class="btn-primary text-sm px-4 py-2 inline-flex items-center gap-2">
                <span class="material-symbols-outlined text-[18px]">refresh</span>Yeniden Oluştur
            </button>
        </div>`;
        resultContainer.innerHTML = html;
        const groceryBudgetButton = resultContainer.querySelector('[data-grocery-action="calculate-budget"]');
        if (groceryBudgetButton) groceryBudgetButton.lastChild.textContent = 'Alışveriş ve Bütçeyi Hesapla';
        this.hideLoading();
        window.currentPlanText = JSON.stringify(plan);

        // Restore a previously computed budget/shopping report for this exact plan
        // from the backend source-of-truth (survives F5 / logout-login). Guarded and
        // non-blocking; only fills the empty #budgetResult when a matching report
        // exists for this account + target + plan.
        try {
            const budgetTarget = document.getElementById('planTarget')?.value || 'kendim';
            window.SmartGrocery?.restoreBudgetResult?.(budgetTarget);
        } catch (_e) { /* budget restore is best-effort */ }

        // Bind the regenerate button that was just created dynamically!
        const regenBtn = document.getElementById('regeneratePlanBtn');
        if (regenBtn) {
            regenBtn.addEventListener('click', () => this.generatePlan(true));
        }
        resultContainer.querySelector('[data-plan-yeniden]')?.addEventListener('click', () => this.generatePlan(true));

        resultContainer.querySelectorAll('[data-meal-slot]').forEach((btn) => {
            btn.addEventListener('click', () => this.openMealDetail(Number(btn.dataset.gun), btn.dataset.ogun));
        });
        this.loadMealStatuses();

        const generateBtn = document.getElementById('generatePlanBtn');
        if (generateBtn) {
            generateBtn.innerHTML = '<span class="material-symbols-outlined">refresh</span>Yeniden Oluştur';
        }

        if (window.recalculateGamification) {
            window.recalculateGamification();
        }
    },

    getCompatibilityToneClass(tone) {
        const tones = {
            green: 'bg-green-50 text-green-800 border-green-200',
            yellow: 'bg-yellow-50 text-yellow-800 border-yellow-200',
            red: 'bg-red-50 text-red-800 border-red-200',
            gray: 'bg-surface-container text-on-surface-variant border-outline-variant'
        };
        return tones[tone] || tones.gray;
    },

    renderCompatibility(compatibility) {
        const resolved = compatibility || {
            status: 'fit',
            tone: 'green',
            label: 'Yeterli bilgiyle değerlendirilemedi',
            message: 'Bu eski planda ayrıntılı malzeme bilgisi bulunmadığı için uyum değerlendirmesi tamamlanamadı.'
        };
        if (!compatibility) {
            resolved.status = 'fit';
            resolved.tone = 'green';
            resolved.label = 'Profilinize göre hazırlandı';
            resolved.message = 'Plan profil bilgilerinize göre hazırlanmıştır; ilaç ve özel sağlık durumları için uzmanınıza danışın.';
        }
        const icons = {
            fit: 'check_circle',
            caution: 'warning',
            conflict: 'block',
            unknown: 'help'
        };
        const label = escapeHtml(resolved.label || 'Yeterli bilgiyle değerlendirilemedi');
        const message = escapeHtml(resolved.message || 'Malzeme bilgisi yeterince ayrıntılı olmadığı için uyum değerlendirmesi tamamlanamadı.');
        const toneClass = this.getCompatibilityToneClass(resolved.tone);
        const icon = icons[resolved.status] || icons.unknown;
        return `
            <div class="${toneClass} border rounded-lg p-3 mb-4 text-xs">
                <div class="flex items-center gap-2 font-bold">
                    <span class="material-symbols-outlined text-[18px]">${icon}</span>
                    <span>${label}</span>
                </div>
                <p class="mt-1">${message}</p>
            </div>
        `;
    },

    // Öğün durumu sunucuda kalıcıdır; "girilmedi" = durum yok, asla "yemedim" değil.
    DURUM_ETIKETLERI: Object.freeze({
        yedim: { metin: 'Yedim', sinif: 'bg-success/20 text-success' },
        farkli: { metin: 'Farklı yedim', sinif: 'bg-warning/20 text-on-surface' },
        yemedim: { metin: 'Yemedim', sinif: 'bg-error/15 text-error' },
    }),

    selectedTarget() {
        return document.getElementById('planTarget')?.value || 'kendim';
    },

    mealSlotButton(gun, ogun, mealText) {
        return `<button type="button" data-meal-slot data-gun="${gun}" data-ogun="${escapeHtml(ogun)}" data-durum=""
            class="w-full text-left rounded-lg p-2 hover:bg-surface-container-high transition-colors">
            <span class="block">${mealText}</span>
            <span class="meal-status-chip mt-1 inline-block rounded px-2 py-0.5 text-[11px] font-bold bg-outline-variant/20 text-on-surface-variant">Girilmedi</span>
        </button>`;
    },

    // Uyum = yedim / (yedim + farklı + yemedim); girilmeyenler hesaba girmez. Nötr dil, renk yok.
    mealComplianceText(ozet) {
        if (!ozet) return '';
        const sonuc = ozet.uyum === null || ozet.uyum === undefined
            ? 'Henüz işaretleme yok'
            : `uyum %${Math.round(ozet.uyum * 100)}`;
        return `Bu hafta: ${ozet.yedim} yedim · ${ozet.farkli} farklı · ${ozet.yemedim} yemedim · ${ozet.girilmedi} girilmedi — ${sonuc}`;
    },

    applyMealStatuses(ogunler, ozet) {
        const satir = document.getElementById('mealComplianceLine');
        if (satir && ozet) satir.textContent = this.mealComplianceText(ozet);
        (ogunler || []).forEach((o) => {
            const btns = document.querySelectorAll(`#planResult [data-meal-slot][data-gun="${o.gun}"][data-ogun="${CSS.escape(o.ogun)}"]`);
            const etiket = this.DURUM_ETIKETLERI[o.durum];
            btns.forEach((btn) => {
                btn.dataset.durum = o.durum || '';
                const chip = btn.querySelector('.meal-status-chip');
                if (chip) {
                    chip.textContent = etiket ? etiket.metin : 'Girilmedi';
                    chip.className = `meal-status-chip mt-1 inline-block rounded px-2 py-0.5 text-[11px] font-bold ${etiket ? etiket.sinif : 'bg-outline-variant/20 text-on-surface-variant'}`;
                }
            });
        });
        window.recalculateGamification?.();
    },

    async loadMealStatuses() {
        try {
            const url = `${API}/api/weekly-plan/meal-status?kimin_icin=${encodeURIComponent(this.selectedTarget())}`;
            const { res, data } = await safeFetchJson(url);
            if (res?.ok && data?.success) this.applyMealStatuses(data.ogunler, data.ozet);
        } catch (_e) { /* durumlar yüklenemezse hücreler "Girilmedi" kalır */ }
    },

    async setMealStatus(gun, ogun, durum, ek = false) {
        const { res, data } = await safeFetchJson(`${API}/api/weekly-plan/meal-status`, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ kimin_icin: this.selectedTarget(), gun, ogun, durum, ek }),
        });
        if (res?.status === 409 && data?.detail?.code === 'ogun_zaten_kayitli') {
            const hata = new Error(data.detail.message);
            hata.cakisma = data.detail; // çift sayım: ön yüz iki seçenek sunar (sil + işaretle / ek olarak say)
            throw hata;
        }
        if (!res?.ok || !data?.success) {
            throw new Error(window.apiHataMesaji?.(data, 'Öğün durumu kaydedilemedi.') || 'Öğün durumu kaydedilemedi.');
        }
        this.applyMealStatuses(data.ogunler, data.ozet);
        window.BudgetUI?.bugunuYukle?.();  // bütçe kartı yalnız gösterim: "yedim" sonrası plandaki tariften yeniden okunur
        window.BudgetUI?.haftayiYukle?.();
        return data;
    },

    mealDetailHtml(detay) {
        const t = detay.dogrulanmis_tarif;
        const liste = (items) => `<ul class="list-disc pl-5 space-y-1">${(items || []).map((m) => `<li>${escapeHtml(m)}</li>`).join('')}</ul>`;
        let html = '';
        // Metinler openMealDetail'de textContent ile doldurulur; burada yalnız boş kutu çizilir.
        if (detay.uyari) {
            html += '<div id="mealWarning" role="alert" class="mb-4 p-3 rounded-lg text-sm border border-amber-300 bg-amber-50 text-amber-900"><span aria-hidden="true">⚠ </span><span id="mealWarningText"></span></div>';
        }
        if (t) {
            // Hesaplanmamış (null) alan ekranda hiç görünmez; ham "hesaplanamadı" metni yazılmaz.
            const yaklasik = t.yaklasik ? '~' : '';
            const alan = (ad, v, birim) => (v === null || v === undefined ? '' : `<strong>${ad}:</strong> ${yaklasik}${Math.round(v)} ${birim}`);
            const makrolar = [alan('Kalori', t.kalori, 'kcal'), alan('Protein', t.protein_g, 'g'), alan('Karb.', t.karbonhidrat_g, 'g'), alan('Yağ', t.yag_g, 'g')].filter(Boolean).join(' · ');
            html += `<div class="quiet-card p-4 mb-4 text-sm">
                <p class="font-bold mb-2">Hazır tarif</p>
                <p><strong>Porsiyon:</strong> ${escapeHtml(t.porsiyon || '—')}</p>
                ${makrolar ? `<p>${makrolar}</p>` : ''}
            </div>
            <h4 class="font-bold mb-2">Malzemeler</h4>${liste(t.malzemeler)}
            <h4 class="font-bold mt-4 mb-2">Hazırlanışı</h4><p class="whitespace-pre-line">${escapeHtml(t.hazirlanis || '—')}</p>`;
            if (t.uyarilar?.length) {
                html += `<div class="mt-4 text-xs">${t.uyarilar.map((u) => `<p>⚠️ ${escapeHtml(u)}</p>`).join('')}</div>`;
            }
        } else {
            html += '<div id="mealMessage" class="quiet-card p-4 mb-4 text-sm"></div>';
            if (detay.plan_malzemeleri?.length) html += `<h4 class="font-bold mb-2">Plandaki malzemeler</h4>${liste(detay.plan_malzemeleri)}`;
        }
        html += `<div id="mealStatusActions" class="mt-6 border-t border-outline-variant pt-4">
            <p class="font-bold mb-3">Bu öğünü yedin mi?</p>
            <div class="flex flex-wrap gap-2">
                <button type="button" data-yedim-foto class="btn-primary px-5 py-2.5 font-bold">📸 Fotoğrafla işaretle</button>
                <button type="button" data-set-durum="yedim" class="btn-secondary px-5 py-2.5 font-bold">Fotoğrafsız işaretle</button>
                <button type="button" data-set-durum="farkli" class="btn-secondary px-5 py-2.5 font-bold">Farklı yedim</button>
                <button type="button" data-set-durum="yemedim" class="btn-secondary px-5 py-2.5 font-bold">Yemedim</button>
                <button type="button" data-set-durum="" class="text-sm underline px-3">Girilmedi olarak bırak</button>
            </div>
            <input type="file" accept="image/jpeg,image/png,image/webp" capture="environment" id="mealPhotoInput" class="hidden">
            <div id="mealStatusMessage" class="mt-3 text-sm" role="status" aria-live="polite"></div>
        </div>`;
        return html;
    },

    async openMealDetail(gun, ogun) {
        const refs = window.WeeklyActions?.openModal?.(
            '<span class="material-symbols-outlined align-middle mr-2">restaurant_menu</span> Öğün detayı',
            'Yükleniyor...',
            '<div class="py-12 text-center text-on-surface-variant">Tarif bilgisi getiriliyor...</div>'
        );
        if (!refs) return;
        try {
            const url = `${API}/api/weekly-plan/meal-detail?kimin_icin=${encodeURIComponent(this.selectedTarget())}&gun=${gun}&ogun=${encodeURIComponent(ogun)}`;
            const { res, data } = await safeFetchJson(url);
            if (!res?.ok || !data?.success) {
                refs.content.innerHTML = `<div class="p-6 text-center text-error font-bold">${escapeHtml(window.apiHataMesaji?.(data, 'Öğün detayı alınamadı.') || 'Öğün detayı alınamadı.')}</div>`;
                return;
            }
            refs.title.textContent = data.ad || 'Öğün detayı';
            refs.subtitle.textContent = data.dogrulanmis_tarif ? 'Hazır tariften' : 'Doğrulanmış tarif eşleşmedi';
            refs.content.innerHTML = this.mealDetailHtml(data);
            const uyariEl = refs.content.querySelector('#mealWarningText');
            if (uyariEl) uyariEl.textContent = data.uyari;
            const mesajEl = refs.content.querySelector('#mealMessage');
            if (mesajEl) mesajEl.textContent = data.mesaj || '';
            refs.content.querySelectorAll('[data-set-durum]').forEach((btn) => {
                btn.addEventListener('click', () => this.onStatusClick(refs, gun, ogun, btn.dataset.setDurum || null));
            });
            const fotoGirdi = refs.content.querySelector('#mealPhotoInput');
            refs.content.querySelector('[data-yedim-foto]')?.addEventListener('click', () => fotoGirdi?.click());
            fotoGirdi?.addEventListener('change', () => {
                const dosya = fotoGirdi.files?.[0];
                if (dosya) this.fotografliYedim(refs, gun, ogun, dosya);
            });
        } catch (_e) {
            refs.content.innerHTML = '<div class="p-6 text-center text-error font-bold">Bağlantı hatası oluştu.</div>';
        }
    },

    async onStatusClick(refs, gun, ogun, durum) {
        const mesaj = refs.content.querySelector('#mealStatusMessage');
        try {
            await this.setMealStatus(gun, ogun, durum);
            window.CureMenuAnalytics?.track?.('meal_feedback_submitted', { feature: 'meal_feedback', metadata: { action_id: durum ? `meal_${durum}` : 'meal_cleared' } });
            if (durum === 'yedim') {
                this.yedimTamam(refs);
                return;
            }
            if (mesaj) mesaj.textContent = durum ? 'Kaydedildi.' : 'Öğün "girilmedi" olarak bırakıldı.';
        } catch (e) {
            if (mesaj) mesaj.textContent = e.message;
            if (e.cakisma && mesaj) this.cakismaSecenekleri(refs, gun, ogun, e.cakisma, mesaj);
        }
    },

    cakismaSecenekleri(refs, gun, ogun, cakisma, mesaj) {
        const kutu = document.createElement('div');
        kutu.className = 'mt-3 flex flex-col gap-2';
        kutu.dataset.cakismaSecenekleri = '';
        const dugme = (metin, tur, calis) => {
            const b = document.createElement('button');
            b.type = 'button';
            b.className = `${tur} px-4 py-2 font-bold text-left`;
            b.textContent = metin;
            b.addEventListener('click', calis);
            kutu.appendChild(b);
        };
        dugme('Takip kaydını sil ve planı işaretle', 'btn-primary', async () => {
            for (const id of cakisma.kayit_idleri || []) {
                await safeFetchJson(`${API}/api/macros/entry/${encodeURIComponent(id)}`, { method: 'DELETE' });
            }
            kutu.remove();
            await this.onStatusClick(refs, gun, ogun, 'yedim');
        });
        dugme('İkisi de ayrı, ek olarak say', 'btn-secondary', async () => {
            kutu.remove();
            try {
                await this.setMealStatus(gun, ogun, 'yedim', true);
                this.yedimTamam(refs);
            } catch (err) { mesaj.textContent = err.message; }
        });
        mesaj.after(kutu);
    },

    // Fotoğraf yalnız kanıttır: sayı çıkarılmaz, besin değeri plandaki doğrulanmış tariften gelir.
    async fotografliYedim(refs, gun, ogun, dosya) {
        const mesaj = refs.content.querySelector('#mealStatusMessage');
        try {
            await this.setMealStatus(gun, ogun, 'yedim');
        } catch (e) {
            if (mesaj) mesaj.textContent = e.message;
            if (e.cakisma && mesaj) this.cakismaSecenekleri(refs, gun, ogun, e.cakisma, mesaj);
            return;
        }
        window.CureMenuAnalytics?.track?.('meal_feedback_submitted', { feature: 'meal_feedback', metadata: { action_id: 'meal_yedim' } });
        let eklendi = false;
        try {
            const image_base64 = await this.shrinkImage(dosya);
            const { res } = await safeFetchJson(`${API}/api/media`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ media_type: `og_${gun}_${ogun}`, kimin_icin: this.selectedTarget(), image_base64 }),
            });
            eklendi = Boolean(res?.ok);
        } catch (_e) { eklendi = false; }
        this.yedimTamam(refs, eklendi ? 'Fotoğraf eklendi.' : 'Fotoğraf kaydedilemedi; öğün yine de işaretlendi.');
    },

    yedimTamam(refs, ekMesaj = '') {
        const alan = refs.content.querySelector('#mealStatusActions');
        if (!alan) return;
        alan.innerHTML = `<p class="font-bold mb-2">Afiyet olsun, kaydedildi.</p>
            <p class="text-sm text-on-surface-variant mb-3" id="mealStatusMessage" role="status" aria-live="polite"></p>
            <button type="button" data-weekly-action="close" class="btn-secondary px-5 py-2.5 font-bold">Kapat</button>`;
        alan.querySelector('#mealStatusMessage').textContent = ekMesaj;
    },

    // Önizleme sınırı sunucuda 700 KB; tarayıcıda küçültülüp JPEG'e çevrilir.
    shrinkImage(file) {
        return new Promise((resolve, reject) => {
            const img = new Image();
            const url = URL.createObjectURL(file);
            img.onload = () => {
                const olcek = Math.min(1, 800 / Math.max(img.width, img.height));
                const canvas = document.createElement('canvas');
                canvas.width = Math.round(img.width * olcek);
                canvas.height = Math.round(img.height * olcek);
                canvas.getContext('2d').drawImage(img, 0, 0, canvas.width, canvas.height);
                URL.revokeObjectURL(url);
                resolve(canvas.toDataURL('image/jpeg', 0.8));
            };
            img.onerror = () => { URL.revokeObjectURL(url); reject(new Error('image')); };
            img.src = url;
        });
    },

    renderEmptyState() {
        const resultContainer = document.getElementById('planResult');
        if (!resultContainer) return;
        resultContainer.innerHTML = `<div class="text-center py-12">
            <span class="material-symbols-outlined text-4xl text-outline mb-2">calendar_month</span>
            <p class="text-on-surface-variant">Henüz bir haftalık planınız yok. Yukarıdaki butona tıklayarak profilinize özel bir plan oluşturabilirsiniz.</p>
        </div>`;
    },

    showLoading() {
        const resultContainer = document.getElementById('planResult');
        if (!resultContainer) return;
        resultContainer.innerHTML = `
            <div class="text-center py-12">
                <div class="loading-dots flex gap-2 justify-center mb-4">
                    <span class="w-3 h-3 rounded-full bg-primary inline-block"></span>
                    <span class="w-3 h-3 rounded-full bg-primary inline-block"></span>
                    <span class="w-3 h-3 rounded-full bg-primary inline-block"></span>
                </div>
                <p class="text-on-surface-variant font-body-md">Planın hazırlanıyor, 1 dakikayı bulabilir.</p>
            </div>
        `;
    },

    hideLoading() {
        // Handled directly by renderPlan
    },

    // Kota dolunca mevcut plan ekrandan silinmez: plan yeniden çizilir, mesaj planın üstünde durur.
    async showQuotaNotice(message, user, target) {
        const cached = localStorage.getItem(this.getPlanCacheKey(user, target));
        let plan = null;
        try { plan = cached ? JSON.parse(cached) : null; } catch (_e) { plan = null; }
        if (plan) this.renderPlan(plan);
        else await this.loadExistingPlan();
        const resultContainer = document.getElementById('planResult');
        if (!resultContainer) return;
        resultContainer.insertAdjacentHTML('afterbegin', `
            <div id="planQuotaNotice" role="alert" class="quiet-card p-4 mb-4 text-sm text-error">
                <span class="material-symbols-outlined align-middle mr-1">info</span>${escapeHtml(message)}
            </div>`);
    },

    showError(message) {
        const resultContainer = document.getElementById('planResult');
        if (!resultContainer) return;
        resultContainer.innerHTML = `
            <div class="text-center py-8 text-error">
                <span class="material-symbols-outlined text-4xl mb-2">warning</span>
                <p>${escapeHtml(message)}</p>
            </div>
        `;
    },

    resetState() {
        const user = window.AuthManager.getUser();
        if (user) {
            localStorage.removeItem(this.getPlanCacheKey(user));
        }
        this.renderEmptyState();
    }
};
