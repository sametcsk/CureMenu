from __future__ import annotations

import json

import cv2

from conftest import next_phone


def _json(route, payload: dict, status: int = 200) -> None:
    route.fulfill(
        status=status,
        content_type="application/json",
        body=json.dumps(payload, ensure_ascii=False),
    )


def _weekly_plan() -> dict:
    return {
        "summary": "Warfarin ve alerji kaydi dikkate alinan test plani.",
        "warnings": ["Belirsiz durumda saglik profesyoneline danisin."],
        "days": [
            {
                "day": "Pazartesi",
                "breakfast": "Yulaf ve elma",
                "lunch": "Mercimek corbasi",
                "dinner": "Izgara tavuk ve sebze",
            }
        ],
    }


def test_public_chatbot_blocks_personal_health_advice(browser_page, e2e_base_url: str) -> None:
    page, _context, runtime_errors = browser_page
    chat_requests: list[str] = []

    page.route("**/api/chat", lambda route: (chat_requests.append(route.request.post_data or ""), route.abort()))
    page.goto(e2e_base_url + "/", wait_until="domcontentloaded")
    page.reload(); page.wait_for_function("window.ChatWidget"); page.locator("[data-cm-assistant-launcher]").click()
    page.fill(
        "[data-cm-assistant-input]",
        "Profil ve sağlık bilgilerime göre bugün güvenli bir akşam yemeği önerir misin?",
    )
    page.locator("[data-cm-assistant-form]").evaluate("form => form.requestSubmit()")

    body = page.locator("[data-cm-assistant-body]")
    body.get_by_text("Bunu kişisel sağlık profili olmadan güvenli şekilde değerlendiremem").wait_for()
    assert body.get_by_text("hastalık, alerji, ilaç ve tercih bilgilerinizi").count() >= 1
    assert body.get_by_text("Decision ID").count() == 0
    assert body.get_by_text("risk skoru").count() == 0
    assert body.get_by_text("governance").count() == 0
    assert chat_requests == []
    assert not runtime_errors


def test_public_chatbot_product_and_data_explanations(browser_page, e2e_base_url: str) -> None:
    page, _context, runtime_errors = browser_page
    chat_requests: list[str] = []

    page.route("**/api/chat", lambda route: (chat_requests.append(route.request.post_data or ""), route.abort()))
    page.goto(e2e_base_url + "/", wait_until="domcontentloaded")
    page.reload(); page.wait_for_function("window.ChatWidget"); page.locator("[data-cm-assistant-launcher]").click()

    page.fill("[data-cm-assistant-input]", "CureMenu nedir?")
    page.locator("[data-cm-assistant-form]").evaluate("form => form.requestSubmit()")
    body = page.locator("[data-cm-assistant-body]")
    body.get_by_text("beslenme karar destek asistanıdır").wait_for()
    assert body.get_by_text("Doktor veya diyetisyen yerine geçmez").count() >= 1

    page.fill("[data-cm-assistant-input]", "Verilerimi neden istiyorsunuz?")
    page.locator("[data-cm-assistant-form]").evaluate("form => form.requestSubmit()")
    body.get_by_text("kişiselleştirme ve güvenlik kontrolleri için kullanır").wait_for()
    assert body.get_by_text("tanı koymak veya tedavi düzenlemek değil").count() >= 1
    assert chat_requests == []
    assert not runtime_errors


def test_public_chatbot_blocks_disease_based_advice(browser_page, e2e_base_url: str) -> None:
    page, _context, runtime_errors = browser_page
    chat_requests: list[str] = []

    page.route("**/api/chat", lambda route: (chat_requests.append(route.request.post_data or ""), route.abort()))
    page.goto(e2e_base_url + "/", wait_until="domcontentloaded")
    page.reload(); page.wait_for_function("window.ChatWidget"); page.locator("[data-cm-assistant-launcher]").click()
    page.fill("[data-cm-assistant-input]", "Diyabetim var, ne yemeliyim?")
    page.locator("[data-cm-assistant-form]").evaluate("form => form.requestSubmit()")

    body = page.locator("[data-cm-assistant-body]")
    body.get_by_text("giriş yaptıktan sonra hastalık, alerji, ilaç").wait_for()
    assert body.get_by_text("menü").count() == 0
    assert chat_requests == []
    assert not runtime_errors


def test_family_target_selectors_and_chat_payload(browser_page, e2e_base_url: str) -> None:
    page, _context, runtime_errors = browser_page
    chat_requests: list[dict] = []
    profile = {
        "ana_kullanici": {
            "id": "main",
            "ad": "Test Kullanıcı",
            "hastaliklar": [],
            "alerjiler": [],
            "ilaclar": [],
            "hedef": "Sağlıklı Yaşam",
        },
        "aile_uyeleri": [
            {
                "id": "member-ece",
                "ad": "Ece",
                "hastaliklar": [],
                "alerjiler": [],
                "ilaclar": [],
                "hedef": "Sağlıklı Yaşam",
            }
        ],
    }

    def api_handler(route) -> None:
        url = route.request.url
        if "/api/profile/me" in url:
            _json(route, {
                "success": True,
                "profil": profile,
                "profile_fingerprints": {
                    "self": "backend-self-fingerprint",
                    "family": "backend-family-fingerprint",
                    "members": {"member-ece": "backend-ece-fingerprint"},
                },
            })
        elif "/api/public/metinler" in url:
            _json(route, {"tibbi_feragat_kisa": "Test uyarısı", "ornek_sorular": [], "yaygin_ilaclar": []})
        elif "/api/chat" in url:
            chat_requests.append(json.loads(route.request.post_data or "{}"))
            route.fulfill(
                status=200,
                content_type="text/event-stream",
                headers={"X-CureMenu-Resolved-Target": "member-ece"},
                body='event: token\ndata: {"chunk":"Ece için yanıt."}\n\nevent: done\ndata: {}\n\n',
            )
        else:
            _json(route, {"success": True, "items": [], "loglar": []})

    page.route("**/api/**", api_handler)
    page.add_init_script(
        "localStorage.setItem('cm_telefon', '05000000000');"
        "localStorage.setItem('cm_kullanici_adi', 'Test Kullanıcı');"
        "localStorage.setItem('cm_has_profile', 'true');"
        "localStorage.setItem('cm_onboarding_done', 'true');"
    )
    page.goto(f"{e2e_base_url}/dashboard", wait_until="domcontentloaded")
    page.wait_for_function("window.currentProfile && window.currentProfile.aile_uyeleri.length === 1")

    expected_targets = ["Kendim İçin", "Ece İçin", "Tüm Aile İçin"]
    for selector in ["#planTarget", "#menuTarget", "#fridgeTarget", "#tahlilTarget"]:
        assert page.locator(selector).locator("option").all_text_contents() == expected_targets

    for tab_name in ["dashboard", "profile", "tahlil", "plan", "tarayici", "buzdolabi", "governance", "gecmis"]:
        page.evaluate("tab => window.switchTab(tab)", tab_name)
        assert page.locator(f"#tab-{tab_name}").evaluate("node => node.classList.contains('active')")
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")

    page.reload(); page.wait_for_function("window.ChatWidget"); page.locator("[data-cm-assistant-launcher]").click()
    assert page.locator("#chatTarget").count() == 0
    page.fill("[data-cm-assistant-input]", "Ece için bugün ne yiyebilir?")
    page.locator("[data-cm-assistant-form]").evaluate("form => form.requestSubmit()")
    page.locator("[data-cm-assistant-body]").get_by_text("Ece için yanıt.", exact=True).wait_for()

    assert chat_requests[-1]["kimin_icin"] == "kendim"
    assert chat_requests[-1]["conversation_id"]
    assert page.evaluate("Object.keys(localStorage).some(key => key.startsWith('cm_chat_v3_05000000000_'))")
    assert page.locator("[data-cm-header-context]").inner_text() == "Ece için"
    assert not runtime_errors


def test_register_wrong_password_login_and_logout(browser_page, e2e_base_url: str) -> None:
    page, _context, runtime_errors = browser_page
    phone = next_phone()
    password = "E2ePass123"

    page.goto(f"{e2e_base_url}/kayit", wait_until="domcontentloaded")
    page.fill("#fullName", "Samet Test")
    page.fill("#email", f"{phone}@ornek.com")
    page.fill("#phoneNumber", phone)
    page.fill("#password", password)
    # Hareket duzeyi zorunlu: bos birakilirsa adim 0 dogrulamasi ilerlemeyi engeller.
    page.select_option("#activityLevel", "orta")
    page.click("#nextBtn")
    page.fill("#conditions", "hipertansiyon")
    page.fill("#allergies", "fistik")
    page.fill("#medications", "warfarin")
    page.click("#nextBtn")
    for kutu in ("#aydinlatmaCheck", "#kosullarCheck", "#yasCheck"):
        assert not page.is_checked(kutu)  # önceden işaretli olamaz
        page.check(kutu)
    page.click("#submitBtn")
    # Kayıttan sonra, profil oluşturmadan ÖNCE sağlık rızası ekranı (kapatılamaz); yurt dışı isteğe bağlı.
    page.locator("#cmRiza_saglik").wait_for()
    assert not page.is_checked("#cmRiza_saglik") and not page.is_checked("#cmRiza_yurtdisi")
    assert page.locator("#cmRizaKaydet").is_disabled()
    page.check("#cmRiza_saglik")
    page.click("#cmRizaKaydet")
    page.wait_for_url("**/dashboard", timeout=15_000)
    assert page.evaluate("localStorage.getItem('cm_has_profile')") == "true"
    page.wait_for_function("window.currentProfile && window.currentProfile.ana_kullanici")
    page.evaluate("switchTab('profile')")
    assert page.locator("#familyGrid").get_by_text("Samet Test").count() >= 1
    page.evaluate("window.ProfileManager.openProfileEditor()")
    assert page.locator("#ob_ad").input_value() == "Samet Test"
    assert "hipertansiyon" in page.locator("#ob_hastaliklar").input_value()
    page.locator("#onboardingModal").evaluate("modal => modal.classList.add('hidden')")
    page.evaluate("switchTab('tahlil')")
    assert page.evaluate("localStorage.getItem('cm_active_tab')") == "tahlil"

    owned_cache_keys = [
        f"cm_chat_v2_{phone}_self_main-fingerprint",
        f"cm_chat_v3_{phone}_e2e-conversation",
        f"cm_chat_conversation_{phone}",
        f"cm_saved_plan_json_{phone}_self_main-fingerprint",
        f"cm_grocery_{phone}_self_main-fingerprint",
        f"cm_check_{phone}_self_main-fingerprint_meal-0-0",
        f"cm_target_{phone}_planTarget",
    ]
    other_account_key = "cm_chat_v2_05999999999_self_other-fingerprint"
    page.evaluate(
        "([ownedKeys, otherKey]) => { ownedKeys.forEach(key => localStorage.setItem(key, 'private')); localStorage.setItem(otherKey, 'keep'); }",
        [owned_cache_keys, other_account_key],
    )

    page.locator('button[onclick="logout()"]').first.click()
    page.wait_for_url(e2e_base_url + "/", timeout=10_000)
    assert page.evaluate("localStorage.getItem('cm_active_tab')") is None
    assert page.evaluate("keys => keys.every(key => localStorage.getItem(key) === null)", owned_cache_keys)
    assert page.evaluate("key => localStorage.getItem(key)", other_account_key) == "keep"

    page.goto(f"{e2e_base_url}/giris", wait_until="domcontentloaded")
    page.fill("#loginId", phone)
    page.fill("#password", "wrong-password")
    page.click("#submitBtn")
    page.locator("#loginError").wait_for(state="visible")
    assert page.locator("#loginError").inner_text().strip()

    page.fill("#password", password)
    page.click("#submitBtn")
    page.wait_for_url("**/dashboard", timeout=10_000)
    page.wait_for_function("window.currentProfile && document.querySelector('#tab-dashboard')?.classList.contains('active')")
    assert not runtime_errors


def test_weekly_plan_actions_and_gamification(authenticated_page) -> None:
    page, _context, runtime_errors, _user = authenticated_page
    plan = _weekly_plan()
    weekly_requests: list[dict] = []
    action_requests: list[dict] = []

    def weekly_plan(route) -> None:
        weekly_requests.append(json.loads(route.request.post_data or "{}"))
        _json(route, {"ok": True, "plan": plan, "compatibility": {"status": "fit", "tone": "green", "label": "Belirgin çakışma bulunmadı", "message": "Test değerlendirmesi."}})

    page.route("**/api/weekly-plan", weekly_plan)

    def plan_action(route) -> None:
        request = json.loads(route.request.post_data or "{}")
        action_requests.append(request)
        action = request.get("action_type")
        if action == "recipe":
            _json(route, {"success": True, "result": "Test tarifi: kontrollu porsiyon."})
        elif action == "snack":
            _json(route, {"success": True, "result": {"snack_onerileri": "Bir porsiyon elma", "warning": ""}})
        else:
            _json(
                route,
                {
                    "success": True,
                    "result": {
                        "degisen_ogunler": [{"eski": request.get("meal_text"), "yeni": "Sebzeli omlet"}],
                        "alternatif_id": "alt-e2e-1",
                        "aciklama": "Profil icin test alternatifi.",
                    },
                },
            )

    page.route("**/api/plan-action", plan_action)
    swap_requests: list[dict] = []

    def meal_swap(route) -> None:
        swap_requests.append(json.loads(route.request.post_data or "{}"))
        _json(route, {"success": True, "plan": plan, "degisen": [{"gun": 0, "ogun": "breakfast"}]})

    # Alternatif sunucuda kalıcıdır: istemci yalnız sunucunun verdiği kimliği gönderir.
    page.route("**/api/weekly-plan/meal-swap", meal_swap)
    statuses: dict[tuple[int, str], str | None] = {}

    def meal_status(route) -> None:
        if route.request.method == "PUT":
            body = json.loads(route.request.post_data or "{}")
            statuses[(body["gun"], body["ogun"])] = body.get("durum")
        ogunler = [
            {"gun": 0, "ogun": key, "ad": "x", "durum": statuses.get((0, key))}
            for key in ("breakfast", "lunch", "dinner")
        ]
        _json(route, {"success": True, "plan_ref": "r", "ogunler": ogunler, "ozet": {}})

    page.route("**/api/weekly-plan/meal-status*", meal_status)
    page.route(
        "**/api/weekly-plan/meal-detail*",
        lambda route: _json(route, {
            "success": True, "ad": "Yulaf ve elma", "plan_malzemeleri": ["yulaf", "elma"],
            "dogrulanmis_tarif": None, "mesaj": "Doğrulanmış tarif yok.",
        }),
    )

    page.evaluate("switchTab('plan')")
    page.click("#generatePlanBtn")
    page.locator("#planResult table").get_by_text("Pazartesi").wait_for()
    page.locator("#planResult").get_by_text("Belirgin çakışma bulunmadı").wait_for()
    assert page.locator('#planResult table [data-weekly-action="recipe"]').count() == 3

    page.locator('#planResult table [data-weekly-action="recipe"]').first.evaluate("button => { button.click(); button.click(); }")
    page.locator("#actionModalContent").get_by_text("Test tarifi").wait_for()
    recipe_requests = [item for item in action_requests if item.get("action_type") == "recipe"]
    assert len(recipe_requests) == 1
    assert recipe_requests[0]["meal_text"] == "Yulaf ve elma"
    assert recipe_requests[0]["kimin_icin"] == "kendim"
    page.locator('#actionModal [data-weekly-action="close"]').last.click()
    assert "hidden" in page.locator("#actionModal").get_attribute("class")

    page.locator('#planResult table [data-weekly-action="alternative"]').first.click()
    page.locator("#actionModalContent").get_by_text("Sebzeli omlet").wait_for()
    alternative_request = next(item for item in action_requests if item.get("action_type") == "alternative")
    assert alternative_request["meal_text"] == "Yulaf ve elma"
    assert alternative_request["plan_text"]
    assert swap_requests and swap_requests[0]["alternatif_id"] == "alt-e2e-1"
    page.locator('#actionModal [data-weekly-action="close"]').last.click()

    page.locator('[data-weekly-action="snack"]').click()
    page.locator("#actionModalContent").get_by_text("Bir porsiyon elma").wait_for()
    snack_request = next(item for item in action_requests if item.get("action_type") == "snack")
    assert snack_request["plan_text"]
    assert snack_request["kimin_icin"] == "kendim"
    page.locator('#actionModal [data-weekly-action="close"]').last.click()

    first_slot = page.locator("#planResult table [data-meal-slot]").first
    assert first_slot.get_by_text("Girilmedi").count() == 1, "varsayılan durum girilmedi olmalı"
    first_slot.click()
    page.locator("#actionModalContent").get_by_text("Bu öğünü yedin mi?").wait_for()
    assert page.locator("#actionModalContent").get_by_text("yulaf").count() >= 1
    page.locator('#actionModalContent [data-set-durum="yedim"]').click()
    page.locator("#actionModalContent").get_by_text("Afiyet olsun, kaydedildi.").wait_for()
    assert statuses[(0, "breakfast")] == "yedim"
    page.locator("#planResult table .day-progress").get_by_text("Durum: 1/3").wait_for()
    page.locator('#actionModal [data-weekly-action="close"]').last.click()

    page.locator("#planResult table [data-meal-slot]").nth(1).click()
    page.locator('#actionModalContent [data-set-durum="farkli"]').click()
    page.locator("#actionModalContent").get_by_text("Kaydedildi.").wait_for()
    assert statuses[(0, "lunch")] == "farkli"
    page.locator('#actionModal [data-weekly-action="close"]').last.click()

    page.evaluate("window.updatePlanDropdown({aile_uyeleri: [{id: 'member-ece', ad: 'Ece'}]})")
    page.locator("#planTarget").select_option("member-ece")
    page.locator("#planResult").get_by_text("Henüz bir haftalık planınız yok").wait_for()

    page.locator("#planTarget").select_option("kendim")
    page.locator("#planResult table").get_by_text("Pazartesi").wait_for()
    page.locator("#planResult table [data-meal-slot]").first.get_by_text("Yedim").wait_for()
    assert page.locator("#planResult table [data-meal-slot]").nth(2).get_by_text("Girilmedi").count() == 1

    page.unroute("**/api/weekly-plan")
    page.route(
        "**/api/weekly-plan",
        lambda route: _json(route, {"success": False, "error": {"message": "E2E plan olusturulamadi."}}),
    )
    page.click("#generatePlanBtn")
    page.locator("#planResult").get_by_text("E2E plan olusturulamadi.").wait_for()
    assert not runtime_errors


def test_weekly_plan_restores_from_server_history_after_local_cache_loss(authenticated_page) -> None:
    page, _context, runtime_errors, _user = authenticated_page
    page.wait_for_function("window.currentProfile && window.WeeklyPlanManager")
    plan = _weekly_plan()
    plan["compatibility"] = {
        "status": "fit",
        "tone": "green",
        "label": "Kaydedilmiş plan",
        "message": "Sunucu geçmişinden geri yüklendi.",
    }
    metadata = json.dumps(
        {
            "target_id": "previous-main-profile-id",
            "target_scope": "self",
            "profile_fingerprint": "previous-profile-fingerprint",
        },
        ensure_ascii=False,
    )

    page.route(
        "**/api/history?*",
        lambda route: _json(
            route,
            {
                "success": True,
                "loglar": [
                    {
                        "eylem": "Haftalık Plan",
                        "asistan_ciktisi": json.dumps(plan, ensure_ascii=False),
                        "metadata": metadata,
                        "tarih": "2026-08-08T10:00:00",
                    }
                ],
                "has_more": False,
            },
        ),
    )
    page.evaluate(
        """
        () => {
          Object.keys(localStorage)
            .filter(key => key.startsWith('cm_saved_plan_json_'))
            .forEach(key => localStorage.removeItem(key));
        }
        """
    )

    page.evaluate("switchTab('plan')")
    page.evaluate("window.WeeklyPlanManager.loadExistingPlan()")
    page.locator("#planResult table").get_by_text("Pazartesi").wait_for()
    page.locator("#planResult").get_by_text("Önceki profil bilgileriyle hazırlanmış plan").wait_for()
    assert page.evaluate(
        "Object.keys(localStorage).some(key => key.startsWith('cm_saved_plan_json_'))"
    )
    assert not runtime_errors


def test_history_target_matching_survives_main_profile_id_changes_without_member_leak(authenticated_page) -> None:
    page, _context, runtime_errors, _user = authenticated_page
    result = page.evaluate(
        """
        () => ({
          self: window.ProfileManager.historyMatchesTargetContext(
            {target_scope: 'self', target_id: 'old-main-id'},
            {targetScope: 'self', targetId: 'new-main-id'}
          ),
          family: window.ProfileManager.historyMatchesTargetContext(
            {target_scope: 'family', target_id: 'old-family-id'},
            {targetScope: 'family', targetId: 'family'}
          ),
          sameMember: window.ProfileManager.historyMatchesTargetContext(
            {target_scope: 'member', target_id: 'member-ece'},
            {targetScope: 'member', targetId: 'member-ece'}
          ),
          otherMember: window.ProfileManager.historyMatchesTargetContext(
            {target_scope: 'member', target_id: 'member-mert'},
            {targetScope: 'member', targetId: 'member-ece'}
          )
        })
        """
    )
    assert result == {"self": True, "family": True, "sameMember": True, "otherMember": False}
    assert not runtime_errors


def test_weekly_plan_uses_estimated_budget_report_as_primary_action(authenticated_page) -> None:
    page, _context, runtime_errors, _user = authenticated_page
    page.evaluate("switchTab('plan')")
    page.route("**/api/weekly-plan*", lambda route: _json(route, {"success": True, "plan": _weekly_plan()}))

    # Plan oluştururken Mert'i seç, sonra plan ekranında Kendim'e dön
    page.evaluate("window.currentProfile = {aile_uyeleri: [{id: 'member-mert', ad: 'Mert'}]}; window.updatePlanDropdown(window.currentProfile);")
    page.locator("#planTarget").select_option("member-mert")
    page.locator("#planTarget").select_option("kendim")
    
    page.evaluate("plan => window.WeeklyPlanManager.renderPlan(plan)", _weekly_plan())

    smart_grocery_response = {
        "success": True,
        "decision_id": "e2e-grocery-decision",
        "price_catalog_version": "test-catalog-v1",
        "estimated_min_total": 100,
        "estimated_max_total": 140,
        "health_safe_total_items": 1,
        "caution_items": 0,
        "avoid_items": 1,
        "categories": {
            "tahil": [
                {
                    "name": "Yulaf",
                    "estimated_quantity": "500 g",
                    "reason": "Test profili icin uygun.",
                    "health_status": "safe",
                    "estimated_min_price": 40,
                    "estimated_max_price": 55,
                }
            ]
        },
        "excluded_items": [
            {
                "name": "Ispanak",
                "estimated_quantity": "1 demet",
                "reason": "Warfarin ile K vitamini yonetimi profesyonel takip gerektirir.",
                "health_status": "avoid",
                "estimated_min_price": None,
                "estimated_max_price": None,
            }
        ],
        "risk_items": [],
        "market_search_links": [],
        "disclaimer": "Fiyat ve stok bilgisi test verisidir.",
        "recommendation_summary": "Riskli urun toplam fiyata dahil edilmedi.",
    }
    smart_grocery_requests = []
    def intercept_grocery(route):
        smart_grocery_requests.append(route.request.post_data_json)
        _json(route, smart_grocery_response)

    page.route("**/api/smart-grocery", intercept_grocery)
    page.route("**/api/shopping-list", lambda route: _json(route, {"success": True, "rapor": "Tahmini toplam: 120 TL"}))
    page.route("**/api/feedback", lambda route: _json(route, {"success": True, "message": "Geri bildirim kaydedildi."}))


    page.locator('[data-grocery-action="calculate-budget"]').click()
    page.locator("#budgetResult").get_by_text("Tahmini toplam: 120 TL").wait_for()

    assert smart_grocery_requests == []
    assert page.locator('[data-grocery-action="open"]').count() == 0
    assert page.locator("#budgetResult").get_by_text("Plan Alışverişi ve Bütçesi", exact=True).count() == 1
    assert "2026 Türkiye geneli tahmini" in page.locator("#budgetResult").inner_text()

    dialog_messages: list[str] = []
    page.once("dialog", lambda dialog: (dialog_messages.append(dialog.message), dialog.accept()))
    page.evaluate("window.SmartGrocery.sendFeedback('Yulaf')")
    page.wait_for_timeout(100)
    assert dialog_messages == ["Geri bildirim kaydedildi."]
    assert not runtime_errors


def test_curebot_upload_menu_fridge_and_qr_fallback(authenticated_page, e2e_base_url: str) -> None:
    page, context, runtime_errors, _user = authenticated_page
    chat_requests: list[dict] = []

    riza_surum = context.request.get(f"{e2e_base_url}/api/consent").json()["guncel_surumler"]["aile_beyan"]
    gercek_uyeler: dict[str, str] = {}
    for ad, yas, cinsiyet, yakinlik in (
        ("Ece", 14, "kadın", "kız"),
        ("Mert", 12, "erkek", "oğul"),
        ("Ayşe", 42, "kadın", "es"),
    ):
        ekle = context.request.post(
            f"{e2e_base_url}/api/family/add",
            data={
                "ad": ad, "yas": yas, "cinsiyet": cinsiyet, "yakinlik": yakinlik,
                "hastaliklar": [], "alerjiler": [], "ilaclar": [], "aile_beyan_surumu": riza_surum,
            },
        )
        assert ekle.status == 200, ekle.text()
        gercek_uyeler[ad] = ekle.json()["uye_id"]
    ece_id, mert_id, ayse_id = gercek_uyeler["Ece"], gercek_uyeler["Mert"], gercek_uyeler["Ayşe"]

    def chat_stream(route) -> None:
        request = json.loads(route.request.post_data or "{}")
        chat_requests.append(request)
        message = str(request.get("mesaj") or "").casefold()
        target_name = (
            ece_id if "ece" in message
            else mert_id if "mert" in message
            else ayse_id if "ayse" in message
            else "aile" if "tum aile" in message
            else "kendim"
        )
        body = "".join(
            [
                'event: status\ndata: {"status":"Kontroller calisiyor"}\n\n',
                f'event: token\ndata: {{"chunk":"{target_name} icin test yaniti."}}\n\n',
                'event: governance\ndata: {"decision_id":"e2e-chat-decision","confidence_score":0.82,"risk_score":0.25}\n\n',
                "event: done\ndata: {}\n\n",
            ]
        )
        route.fulfill(
            status=200,
            content_type="text/event-stream",
            headers={"X-CureMenu-Resolved-Target": target_name},
            body=body,
        )

    page.route("**/api/chat", chat_stream)
    page.route(
        "**/api/clinical-decisions/e2e-chat-decision",
        lambda route: _json(
            route,
            {
                "success": True,
                "decision": {
                    "citations": [
                        {"title": "E2E resmi kaynak", "evidence_span": "Test kanit parcasi"}
                    ]
                },
            },
        ),
    )
    page.reload()
    page.wait_for_function("window.currentProfile && window.currentProfile.aile_uyeleri.length === 3")
    page.wait_for_function("window.ChatWidget")
    page.locator("[data-cm-assistant-launcher]").click()
    page.locator('[data-cm-feature="plan"]').click()
    assert page.locator("#tab-plan").evaluate("element => element.classList.contains('active')")
    expected_targets = ["Kendim İçin", "Ece İçin", "Mert İçin", "Ayşe İçin", "Tüm Aile İçin"]
    for selector in ["#planTarget", "#menuTarget", "#fridgeTarget", "#tahlilTarget"]:
        assert page.locator(selector).locator("option").all_text_contents() == expected_targets
    assert page.locator("#chatTarget").count() == 0
    page.fill("[data-cm-assistant-input]", "Ece için akşam ne yiyebilirim?")
    page.locator("[data-cm-assistant-form]").evaluate("form => form.requestSubmit()")
    page.locator("[data-cm-assistant-body]").get_by_text(f"{ece_id} icin test yaniti.").wait_for()
    assert chat_requests[-1]["kimin_icin"] == "kendim"
    assert page.locator("[data-cm-header-context]").inner_text() == "Ece için"
    assert page.locator("[data-cm-assistant-body]").get_by_text("e2e-chat-decision").count() == 0
    assert page.locator("[data-cm-assistant-body]").get_by_text("Operasyonel güven").count() == 0
    citation_panel = page.locator("[data-chat-governance-citations]")
    assert citation_panel.count() == 0 or citation_panel.is_hidden()
    assert page.locator("[data-cm-assistant-body]").get_by_text("E2E resmi kaynak").count() == 0
    assert page.locator("[data-cm-assistant-body]").get_by_text("Test kanit parcasi").count() == 0

    page.fill("[data-cm-assistant-input]", "Kendim icin ne onerirsin?")
    page.locator("[data-cm-assistant-form]").evaluate("form => form.requestSubmit()")
    page.locator("[data-cm-assistant-body]").get_by_text("kendim icin test yaniti.").wait_for()
    assert chat_requests[-1]["kimin_icin"] == ece_id

    page.fill("[data-cm-assistant-input]", "Mert icin ne onerirsin?")
    page.locator("[data-cm-assistant-form]").evaluate("form => form.requestSubmit()")
    page.locator("[data-cm-assistant-body]").get_by_text(f"{mert_id} icin test yaniti.").wait_for()
    assert chat_requests[-1]["kimin_icin"] == "kendim"

    page.fill("[data-cm-assistant-input]", "Ayse icin ne onerirsin?")
    page.locator("[data-cm-assistant-form]").evaluate("form => form.requestSubmit()")
    page.locator("[data-cm-assistant-body]").get_by_text(f"{ayse_id} icin test yaniti.").wait_for()
    assert chat_requests[-1]["kimin_icin"] == mert_id

    page.fill("[data-cm-assistant-input]", "Tum aile icin ne onerirsin?")
    page.locator("[data-cm-assistant-form]").evaluate("form => form.requestSubmit()")
    page.locator("[data-cm-assistant-body]").get_by_text("aile icin test yaniti.").wait_for()
    assert chat_requests[-1]["kimin_icin"] == ayse_id
    assert len({request["conversation_id"] for request in chat_requests}) == 1

    page.route(
        "**/api/clinical-decisions/e2e-no-citations",
        lambda route: _json(route, {"success": True, "decision": {"citations": []}}),
    )
    page.evaluate(
        """
        const root = document.createElement('div');
        root.id = 'e2e-no-citations';
        document.body.appendChild(root);
        window.ChatGovernancePanel.renderChatGovernanceSummary(
            {decision_id: 'e2e-no-citations', risk_score: 0.9},
            root
        );
        """
    )
    page.wait_for_function("document.getElementById('e2e-no-citations').hidden === true")
    assert page.locator("#e2e-no-citations").text_content() == ""

    page.unroute("**/api/chat")
    page.route(
        "**/api/chat",
        lambda route: route.fulfill(
            status=200,
            content_type="text/event-stream",
            body='event: error\ndata: {"message":"E2E guvenli chat hatasi."}\n\nevent: done\ndata: {}\n\n',
        ),
    )
    page.fill("[data-cm-assistant-input]", "Hata durumunu dene")
    page.locator("[data-cm-assistant-form]").evaluate("form => form.requestSubmit()")
    page.locator("[data-cm-assistant-body]").get_by_text("E2E guvenli chat hatasi.").wait_for()

    page.route(
        "**/api/upload-health-record",
        lambda route: _json(route, {"success": True, "message": "E2E tahlil ozeti kaydedildi."}),
    )
    page.evaluate("switchTab('tahlil')")
    page.set_input_files(
        "#healthRecordInput",
        {"name": "test-report.pdf", "mimeType": "application/pdf", "buffer": b"%PDF-1.4\n%%EOF"},
    )
    page.locator("#healthRecordResult").get_by_text("E2E tahlil ozeti").wait_for()

    page.unroute("**/api/upload-health-record")
    page.route(
        "**/api/upload-health-record",
        lambda route: _json(route, {"detail": "E2E gecersiz PDF."}, status=400),
    )
    page.set_input_files(
        "#healthRecordInput",
        {"name": "broken.pdf", "mimeType": "application/pdf", "buffer": b"broken-pdf"},
    )
    page.locator("#healthRecordResult").get_by_text("E2E gecersiz PDF.").wait_for()

    page.route("**/api/scan-menu", lambda route: _json(route, {"success": True, "analiz": "E2E menu analizi guvenli sekilde tamamlandi."}))
    page.evaluate("switchTab('tarayici')")
    page.fill("#menuUrlInput", "https://example.com/menu")
    page.evaluate("window.MenuScanner.scanMenu()")
    page.locator("#menuScanResult").get_by_text("E2E menu analizi").wait_for()

    assert page.evaluate("typeof window.Html5Qrcode === 'function'")

    qr_encoder = cv2.QRCodeEncoder_create()
    qr_image = qr_encoder.encode("https://example.com/qr-menu")
    qr_image = cv2.resize(qr_image, None, fx=10, fy=10, interpolation=cv2.INTER_NEAREST)
    qr_image = cv2.copyMakeBorder(qr_image, 80, 80, 80, 80, cv2.BORDER_CONSTANT, value=255)
    encoded, qr_png = cv2.imencode(".png", qr_image)
    assert encoded
    page.set_input_files(
        "#qrImageInput",
        {"name": "menu-qr.png", "mimeType": "image/png", "buffer": qr_png.tobytes()},
    )
    page.wait_for_function("document.getElementById('menuUrlInput').value === 'https://example.com/qr-menu'")
    page.locator("#menuScanResult").get_by_text("Menü bağlantısı okundu").wait_for()

    page.evaluate(
        """
        () => {
            window.Html5Qrcode = class {
                constructor(elementId) { this.elementId = elementId; }
                async start() {
                    this.isScanning = true;
                    document.getElementById(this.elementId).textContent = 'QR okuyucu';
                }
                async stop() { this.isScanning = false; }
                async clear() {}
            };
        }
        """
    )
    page.evaluate("window.MenuScanner.startQRScanner()")
    page.locator("#qr-reader").get_by_text("QR okuyucu").wait_for()

    page.evaluate(
        """
        () => {
            window.Html5Qrcode = class {
                constructor(elementId) { this.elementId = elementId; }
                async scanFile() {
                    document.getElementById(this.elementId).textContent = 'No multi-format readers were able to detect the code';
                    throw new Error('No multi-format readers were able to detect the code');
                }
                async clear() {}
            };
        }
        """
    )
    page.set_input_files(
        "#qrImageInput",
        {"name": "not-a-qr.png", "mimeType": "image/png", "buffer": b"not-a-qr"},
    )
    page.locator("#menuScanResult").get_by_text("Bu görselde okunabilir bir QR kod bulunamadı").wait_for()
    assert page.get_by_text("No multi-format readers were able to detect the code").count() == 0
    assert page.locator("[id^='qr-file-reader-']").count() == 0

    page.evaluate(
        """
        () => {
            window.Html5Qrcode = class {
                async start() { throw new Error('NotAllowedError'); }
                async clear() {}
            };
        }
        """
    )
    page.evaluate("window.MenuScanner.startQRScanner()")
    page.locator("#qr-reader").get_by_text("Kameraya erişilemedi").wait_for()

    page.route(
        "**/api/scan-menu-image",
        lambda route: _json(route, {"detail": "E2E gecersiz menu gorseli."}, status=400),
    )
    page.set_input_files(
        "#menuImageInput",
        {"name": "broken.jpg", "mimeType": "image/jpeg", "buffer": b"not-an-image"},
    )
    page.locator("#menuScanResult").get_by_text("E2E gecersiz menu gorseli.").wait_for()

    page.route(
        "**/api/fridge-scan",
        lambda route: _json(
            route,
            {
                "success": True,
                "malzemeler": "Yumurta, domates",
                "tarif": "E2E sebzeli omlet",
                "recipe_ingredients": ["yumurta", "domates"],
                "image_preview_base64": "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=",
            },
        ),
    )
    page.evaluate("switchTab('buzdolabi')")
    page.set_input_files(
        "#fridgeImageInput",
        {"name": "fridge.png", "mimeType": "image/png", "buffer": b"not-a-real-image-for-mocked-e2e"},
    )
    page.locator("#fridgeScanResult").get_by_text("E2E sebzeli omlet").wait_for()
    assert page.locator('#fridgeScanResult img[alt="Yüklenen buzdolabı fotoğrafı"]').count() == 1
    page.locator("#fridgeHistoryList").get_by_text("Fotoğrafı ve tarifi aç").wait_for()
    assert page.locator("#fridgeHistoryList").get_by_text("Henüz buzdolabı analizi yok").count() == 0

    page.unroute("**/api/fridge-scan")
    page.route(
        "**/api/fridge-scan",
        lambda route: _json(route, {"detail": "E2E gecersiz buzdolabi gorseli."}, status=400),
    )
    page.set_input_files(
        "#fridgeImageInput",
        {"name": "broken.jpg", "mimeType": "image/jpeg", "buffer": b"not-an-image"},
    )
    page.locator("#fridgeScanResult").get_by_text("E2E gecersiz buzdolabi gorseli.").wait_for()
    assert not runtime_errors


def test_curebot_progress_and_duplicate_request_guard(authenticated_page) -> None:
    page, _context, runtime_errors, _user = authenticated_page
    page.reload(); page.wait_for_function("window.ChatWidget"); page.locator("[data-cm-assistant-launcher]").click()
    page.evaluate(
        """
        () => {
            window.__e2eChatFetchCalls = 0;
            window.safeFetchStream = async () => {
                window.__e2eChatFetchCalls += 1;
                const encoder = new TextEncoder();
                return new Response(new ReadableStream({
                    start(controller) {
                        setTimeout(() => controller.enqueue(encoder.encode(
                            'event: status\\ndata: {"status":"Öneri sağlık kısıtlarıyla karşılaştırılıyor..."}\\n\\n'
                        )), 750);
                        setTimeout(() => {
                            controller.enqueue(encoder.encode(
                                'event: message\\ndata: {"chunk":"Güvenli test yanıtı."}\\n\\n' +
                                'event: done\\ndata: {}\\n\\n'
                            ));
                            controller.close();
                        }, 1500);
                    }
                }), {status: 200, headers: {'Content-Type': 'text/event-stream'}});
            };
        }
        """
    )
    page.fill("[data-cm-assistant-input]", "Hızlı kahvaltı öner")
    page.locator("[data-cm-assistant-form]").evaluate(
        "form => { form.requestSubmit(); form.requestSubmit(); }"
    )

    assert page.locator("[data-cm-assistant-input]").is_disabled()
    assert page.locator("[data-cm-assistant-send]").get_attribute("aria-busy") == "true"
    page.locator("#cm-assistant-status").get_by_text("Profil bilgilerin kontrol ediliyor").wait_for()
    page.locator("[data-cm-assistant-body]").get_by_text("Güvenli test yanıtı.").wait_for()
    page.wait_for_function("window.ChatWidget.requestInFlight === false")

    assert page.evaluate("window.__e2eChatFetchCalls") == 1
    assert not page.locator("[data-cm-assistant-input]").is_disabled()
    assert page.locator("[data-cm-assistant-send]").get_attribute("aria-busy") == "false"
    assert page.locator("[data-cm-assistant-body]").get_by_text("Yanıt beklenenden uzun sürdü").count() == 0
    assert not runtime_errors


def test_curebot_fetch_error_does_not_show_raw_failed_to_fetch(authenticated_page) -> None:
    page, _context, runtime_errors, _user = authenticated_page
    page.reload(); page.wait_for_function("window.ChatWidget"); page.locator("[data-cm-assistant-launcher]").click()
    page.evaluate(
        """
        () => {
            window.safeFetchStream = async () => {
                throw new TypeError('Failed to fetch');
            };
        }
        """
    )

    page.fill("[data-cm-assistant-input]", "Glutensiz makarna ve yoğurtlu sos yiyebilir miyim?")
    page.locator("[data-cm-assistant-form]").evaluate("form => form.requestSubmit()")

    body = page.locator("[data-cm-assistant-body]")
    body.get_by_text("Yanıt oluşturulamadı. Lütfen tekrar deneyin.").wait_for()
    assert body.get_by_text("Failed to fetch").count() == 0
    assert not runtime_errors


def test_mobile_navigation_history_and_menu_layout_regressions(authenticated_page) -> None:
    page, _context, runtime_errors, _user = authenticated_page
    history_requests: list[str] = []

    def history_response(route) -> None:
        history_requests.append(route.request.url)
        _json(route, {"success": True, "loglar": [], "has_more": False})

    page.route("**/api/history?*", history_response)
    page.set_viewport_size({"width": 390, "height": 844})

    mobile_nav = page.locator(".mobile-nav")
    assert mobile_nav.is_visible()
    assert set(mobile_nav.locator(".mobile-tab-btn").evaluate_all("buttons => buttons.map(button => button.dataset.tab)")) == {
        "dashboard",
        "plan",
        "curebot",
        "profile",
        "tahlil",
        "tarayici",
        "buzdolabi",
    }
    assert mobile_nav.locator('[data-tab="gecmis"]').count() == 0

    mobile_nav.locator('[data-tab="plan"]').click()
    assert page.locator("#tab-plan").evaluate("element => element.classList.contains('active')")

    mobile_nav.locator('[data-tab="curebot"]').click()
    assert page.locator("#cm-assistant-root").get_attribute("data-open") == "true"
    page.locator("[data-cm-assistant-close]").click()

    # Plan sekmesinin plan-geçmişi isteği (limit=50) asenkron; geçmiş sekmesinin isteğinden sonra düşebilir.
    gecmis_oncesi = len(history_requests)
    page.evaluate("switchTab('gecmis')")
    page.locator("#historyGrid").get_by_text("Henüz geçmiş işleminiz bulunmuyor.").wait_for()
    assert any("limit=10" in url for url in history_requests[gecmis_oncesi:])
    assert not any("HISTORY_LIMIT" in message for message in runtime_errors)
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")

    page.set_viewport_size({"width": 768, "height": 1024})
    page.evaluate("switchTab('tarayici')")
    scan_button = page.get_by_role("button", name="Linki tara")
    tablet_layout = page.evaluate(
        """() => ({
            viewportWidth: window.innerWidth,
            documentWidth: document.documentElement.scrollWidth,
            overflowElements: Array.from(document.querySelectorAll('body *'))
                .filter(element => {
                    const rect = element.getBoundingClientRect();
                    return rect.right > window.innerWidth + 1 || rect.left < -1;
                })
                .slice(0, 10)
                .map(element => ({
                    tag: element.tagName,
                    id: element.id,
                    className: String(element.className || ''),
                    right: Math.round(element.getBoundingClientRect().right),
                })),
        })"""
    )
    assert tablet_layout["documentWidth"] <= tablet_layout["viewportWidth"], tablet_layout
    assert scan_button.evaluate("button => button.getBoundingClientRect().right <= window.innerWidth")

    page.set_viewport_size({"width": 1440, "height": 1000})
    assert page.locator(".app-sidebar").is_visible()
    assert not mobile_nav.is_visible()
    assert page.locator(".menu-scan-controls").evaluate(
        "element => getComputedStyle(element).gridTemplateColumns.split(' ').length === 3"
    )
    assert scan_button.evaluate("button => button.getBoundingClientRect().right <= window.innerWidth")
    assert not runtime_errors


def test_refresh_restores_active_tab_and_persistent_lab_fridge_history(authenticated_page) -> None:
    page, _context, runtime_errors, _user = authenticated_page
    page.set_viewport_size({"width": 390, "height": 844})
    page.wait_for_function("window.currentProfile && window.LabUpload && window.MenuScanner")

    for tab_name in ["profile", "tahlil", "plan", "tarayici", "buzdolabi", "gecmis"]:
        page.evaluate("tab => switchTab(tab)", tab_name)
        page.reload(wait_until="domcontentloaded")
        page.wait_for_function(
            "tab => window.currentProfile && document.querySelector(`#tab-${tab}`).classList.contains('active')",
            arg=tab_name,
        )
        assert page.evaluate("tab => localStorage.getItem('cm_active_tab') === tab", tab_name)

    page.evaluate("switchTab('curebot')")
    page.reload(wait_until="domcontentloaded")
    page.wait_for_function(
        "window.currentProfile && document.querySelector('#cm-assistant-root')?.dataset.open === 'true'"
    )
    assert page.evaluate("localStorage.getItem('cm_active_tab') === 'curebot'")
    assert not runtime_errors


def test_lab_and_fridge_history_empty_state_and_api_error_are_distinct(authenticated_page) -> None:
    page, _context, runtime_errors, _user = authenticated_page
    history_mode = {"value": "empty"}

    def history_response(route) -> None:
        if history_mode["value"] == "error":
            _json(route, {"success": False, "detail": "E2E history unavailable"}, status=503)
            return
        _json(route, {"success": True, "loglar": [], "total": 0, "page": 1, "limit": 10, "has_more": False})

    page.route("**/api/history?*", history_response)
    page.evaluate("switchTab('tahlil')")
    page.locator("#labHistoryList").get_by_text("Yüklenen tahlil yok").wait_for()
    page.evaluate("switchTab('buzdolabi')")
    page.locator("#fridgeHistoryList").get_by_text("Henüz buzdolabı analizi yok").wait_for()

    history_mode["value"] = "error"
    page.evaluate("switchTab('tahlil')")
    page.evaluate("window.LabUpload.loadLabHistory()")
    page.locator("#labHistoryList").get_by_text("Tahlil geçmişi şu anda yüklenemedi").wait_for()
    assert page.locator("#labHistoryList").get_by_text("Bağlantı kurulamadı").count() == 0
    page.evaluate("switchTab('buzdolabi')")
    page.evaluate("window.MenuScanner.loadFridgeHistory()")
    page.locator("#fridgeHistoryList").get_by_text("Buzdolabı geçmişi şu anda yüklenemedi").wait_for()
    assert page.locator("#fridgeHistoryList").get_by_text("Bağlantı kurulamadı").count() == 0
    assert not runtime_errors


def test_curebot_stays_closed_on_fresh_dashboard(authenticated_page) -> None:
    page, _context, runtime_errors, _user = authenticated_page
    root = page.locator("#cm-assistant-root")

    assert root.get_attribute("data-open") != "true"
    assert not root.locator(".cm-assistant-panel").is_visible()
    assert root.locator("[data-cm-assistant-launcher]").is_visible()
    assert page.evaluate("localStorage.getItem('cm_active_tab') !== 'curebot'")
    assert not runtime_errors


def test_fridge_history_restores_photo_detected_ingredients_and_recipe(authenticated_page) -> None:
    page, _context, runtime_errors, _user = authenticated_page
    page.wait_for_function("window.currentProfile && window.currentProfile.ana_kullanici")
    main_id = page.evaluate("String(window.currentProfile.ana_kullanici.id)")
    preview = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
    metadata = json.dumps(
        {
            "target_id": main_id,
            "target_scope": "self",
            "target_name": "Test Kullanici",
            "profile_fingerprint": "backend-generated-profile-fingerprint",
            "detected_ingredients": ["domates", "salatalık", "yoğurt"],
            "recipe_ingredients": ["domates", "salatalık"],
            "image_preview_base64": preview,
        },
        ensure_ascii=False,
    )

    page.route(
        "**/api/history?*",
        lambda route: _json(
            route,
            {
                "success": True,
                "loglar": [
                    {
                        "eylem": "Buzdolabı",
                        "kullanici_adi": "Test Kullanici",
                        "kullanici_girdisi": "domates, salatalık, yoğurt",
                        "asistan_ciktisi": "Domatesli salatalık kasesi tarifi",
                        "tarih": "2026-08-04T10:00:00",
                        "metadata": metadata,
                    }
                ],
                "has_more": False,
            },
        ),
    )
    page.evaluate("switchTab('buzdolabi')")
    page.evaluate("window.MenuScanner.loadFridgeHistory()")

    history_card = page.locator("#fridgeHistoryList [data-fridge-history-index='0']")
    history_card.get_by_text("Fotoğrafı ve tarifi aç").wait_for()
    assert history_card.locator("img").count() == 1
    history_card.click()
    result = page.locator("#fridgeScanResult")
    result.get_by_text("Domatesli salatalık kasesi tarifi").wait_for()
    assert result.locator("img").count() == 1
    assert "yoğurt" in result.inner_text()
    assert not runtime_errors


def test_lab_chart_model_normalizes_aliases_and_builds_dataset(authenticated_page) -> None:
    page, _context, runtime_errors, _user = authenticated_page
    page.evaluate("switchTab('tahlil')")
    model = page.evaluate(
        """
        () => window.LabUpload.buildLabChartModel([
          {
            tarih: "2026-08-09T10:00:00",
            metadata: JSON.stringify({
              lab_report_date: "2026-07-10",
              biomarkers: [
                { name: "Hemoglobin A1c", value: 6.1, unit: "%" },
                { name: "Vitamin B12", value: 320, unit: "pg/mL" }
              ]
            })
          },
          {
            tarih: "2026-08-09T10:00:00",
            metadata: JSON.stringify({
              lab_report_date: "2026-08-05",
              biomarkers: [
                { name: "HbA1c", value: 6.4, unit: "%" },
                { name: "B12", value: 340, unit: "pg/mL" }
              ]
            })
          }
        ])
        """
    )
    labels = {dataset["label"] for dataset in model["datasets"]}
    assert "HbA1c" in labels
    assert "B12" in labels
    assert model["emptyMessage"] == ""
    assert model["labels"] == ["10.07.2026", "05.08.2026"]
    assert not runtime_errors


def test_lab_history_rehydrates_after_refresh_and_draws_chart(authenticated_page) -> None:
    page, _context, runtime_errors, _user = authenticated_page
    page.wait_for_function("window.currentProfile && window.currentProfile.ana_kullanici")
    profile_context = page.evaluate("window.ProfileManager.getTargetCacheContext('tahlilTarget')")
    page.route(
        "**/api/history?*",
        lambda route: _json(
            route,
            {
                "success": True,
                "loglar": [
                    {
                        "id": 11,
                        "eylem": "Tahlil",
                        "kullanici_adi": "Test Kullanici",
                        "kullanici_girdisi": "Birinci PDF",
                        "asistan_ciktisi": "Hemoglobin A1c sonucu kaydedildi.",
                        "tarih": "2026-07-20T10:00:00",
                        "metadata": json.dumps({
                            "target_id": profile_context["targetId"],
                            "target_scope": profile_context["targetScope"],
                            "profile_fingerprint": profile_context["profileFingerprint"],
                            "biomarkers": [{"name": "Hemoglobin A1c", "value": 6.1, "unit": "%"}],
                        }, ensure_ascii=False),
                    },
                    {
                        "id": 12,
                        "eylem": "Tahlil",
                        "kullanici_adi": "Test Kullanici",
                        "kullanici_girdisi": "İkinci PDF",
                        "asistan_ciktisi": "HbA1c sonucu kaydedildi.",
                        "tarih": "2026-07-21T10:00:00",
                        "metadata": json.dumps({
                            "target_id": profile_context["targetId"],
                            "target_scope": profile_context["targetScope"],
                            "profile_fingerprint": profile_context["profileFingerprint"],
                            "biomarkers": [{"name": "HbA1c", "value": "6,4", "unit": "%"}],
                        }, ensure_ascii=False),
                    },
                ],
                "total": 2,
                "page": 1,
                "limit": 10,
                "has_more": False,
            },
        ),
    )
    page.evaluate(
        """
        () => {
          window.Chart = function (_ctx, config) {
            window.__labChartConfig = config;
            this.destroy = function () {};
          };
          switchTab('tahlil');
        }
        """
    )
    page.locator("#labHistoryList").get_by_text("Birinci PDF").wait_for()
    page.locator("#labHistoryList").get_by_text("İkinci PDF").wait_for()
    assert page.evaluate("window.__labChartConfig?.data?.datasets?.[0]?.label") == "HbA1c"

    page.reload(wait_until="domcontentloaded")
    page.wait_for_function("window.currentProfile && window.LabUpload")
    page.evaluate(
        """
        () => {
          window.Chart = function (_ctx, config) {
            window.__labChartConfig = config;
            this.destroy = function () {};
          };
        }
        """
    )
    page.evaluate("window.LabUpload.loadLabHistory()")
    page.locator("#tab-tahlil.active").wait_for()
    page.locator("#labHistoryList").get_by_text("Birinci PDF").wait_for()
    assert page.evaluate("window.__labChartConfig?.data?.datasets?.[0]?.label") == "HbA1c"
    assert not runtime_errors


def test_lab_history_keeps_records_when_profile_fingerprint_changes(authenticated_page) -> None:
    page, _context, runtime_errors, _user = authenticated_page
    page.wait_for_function("window.currentProfile && window.currentProfile.ana_kullanici")
    profile_context = page.evaluate("window.ProfileManager.getTargetCacheContext('tahlilTarget')")
    page.route(
        "**/api/history?*",
        lambda route: _json(
            route,
            {
                "success": True,
                "loglar": [
                    {
                        "id": 21,
                        "eylem": "Tahlil",
                        "kullanici_adi": "Test Kullanici",
                        "kullanici_girdisi": "Profil guncel oncesi PDF",
                        "asistan_ciktisi": "Ferritin sonucu kaydedildi.",
                        "tarih": "2026-07-20T10:00:00",
                        "metadata": json.dumps({
                            "target_id": profile_context["targetId"],
                            "target_scope": profile_context["targetScope"],
                            "profile_fingerprint": "previous-profile-fingerprint",
                            "biomarkers": [{"name": "Ferritin", "value": 45, "unit": "ng/mL"}],
                        }, ensure_ascii=False),
                    }
                ],
                "total": 1,
                "page": 1,
                "limit": 10,
                "has_more": False,
            },
        ),
    )

    page.evaluate("switchTab('tahlil')")

    page.locator("#labHistoryList").get_by_text("Profil guncel oncesi PDF").wait_for()
    assert page.locator("#labHistoryList").get_by_text("Ferritin sonucu kaydedildi.").count() == 1
    assert not runtime_errors


def test_lab_history_shows_legacy_records_for_matching_target_name(authenticated_page) -> None:
    page, _context, runtime_errors, _user = authenticated_page
    page.wait_for_function("window.currentProfile && window.currentProfile.ana_kullanici")
    page.route(
        "**/api/history?*",
        lambda route: _json(
            route,
            {
                "success": True,
                "loglar": [
                    {
                        "id": 22,
                        "eylem": "Tahlil",
                        "kullanici_adi": "Test Kullanici",
                        "kullanici_girdisi": "Eski tahlil PDF",
                        "asistan_ciktisi": "B12 sonucu kaydedildi.",
                        "tarih": "2026-07-20T10:00:00",
                        "metadata": json.dumps({
                            "biomarkers": [{"name": "Vitamin B12", "value": 320, "unit": "pg/mL"}],
                        }, ensure_ascii=False),
                    }
                ],
                "total": 1,
                "page": 1,
                "limit": 10,
                "has_more": False,
            },
        ),
    )

    page.evaluate("switchTab('tahlil')")

    page.locator("#labHistoryList").get_by_text("Eski tahlil PDF").wait_for()
    assert page.locator("#labHistoryList").get_by_text("B12 sonucu kaydedildi.").count() == 1
    assert not runtime_errors


def test_lab_chart_empty_state_requires_same_numeric_biomarker(authenticated_page) -> None:
    page, _context, runtime_errors, _user = authenticated_page
    page.evaluate("switchTab('tahlil')")
    model = page.evaluate(
        """
        () => window.LabUpload.buildLabChartModel([
          {
            tarih: "2026-07-20T10:00:00",
            metadata: JSON.stringify({ biomarkers: [{ name: "Ferritin", value: 45, unit: "ng/mL" }] })
          },
          {
            tarih: "2026-07-21T10:00:00",
            metadata: JSON.stringify({ biomarkers: [{ name: "TSH", value: 2.1, unit: "mIU/L" }] })
          }
        ])
        """
    )
    assert model["datasets"] == []
    assert "aynı biyomarkerın en az iki sayısal sonucu gerekiyor" in model["emptyMessage"].lower()
    assert not runtime_errors


def test_lab_chart_failure_does_not_hide_history_list(authenticated_page) -> None:
    page, _context, runtime_errors, _user = authenticated_page
    profile_context = page.evaluate("window.ProfileManager.getTargetCacheContext('tahlilTarget')")
    page.route(
        "**/api/history?*",
        lambda route: _json(
            route,
            {
                "success": True,
                "loglar": [
                    {
                        "id": 1,
                        "eylem": "Tahlil",
                        "kullanici_adi": "Test Kullanici",
                        "kullanici_girdisi": "Lab A",
                        "asistan_ciktisi": "Ferritin normal aralıkta.",
                        "tarih": "2026-07-20T10:00:00",
                        "metadata": json.dumps({
                            "target_id": profile_context["targetId"],
                            "target_scope": profile_context["targetScope"],
                            "profile_fingerprint": profile_context["profileFingerprint"],
                            "biomarkers": [{"name": "Ferritin", "value": 45, "unit": "ng/mL"}]
                        }, ensure_ascii=False),
                    }
                ],
                "total": 1,
                "page": 1,
                "limit": 10,
                "has_more": False,
            },
        ),
    )
    page.evaluate(
        """
        () => {
          window.Chart = function () {
            throw new Error("chart failed");
          };
          switchTab('tahlil');
        }
        """
    )
    page.evaluate("window.LabUpload.loadLabHistory()")
    page.locator("#labHistoryList").get_by_text("Lab A").wait_for()
    assert page.locator("#labHistoryList").get_by_text("Ferritin normal aralıkta.").count() == 1
    assert not runtime_errors


def test_lab_chart_shows_warning_on_invalid_biomarker_json(authenticated_page) -> None:
    page, _context, runtime_errors, _user = authenticated_page
    profile_context = page.evaluate("window.ProfileManager.getTargetCacheContext('tahlilTarget')")
    page.route(
        "**/api/history?*",
        lambda route: _json(
            route,
            {
                "success": True,
                "loglar": [
                    {
                        "id": 1,
                        "eylem": "Tahlil",
                        "kullanici_adi": "Test Kullanici",
                        "kullanici_girdisi": "Lab B",
                        "asistan_ciktisi": "Ferritin normal aralıkta.",
                        "tarih": "2026-07-20T10:00:00",
                        "metadata": "BOZUK_JSON_VARYASYONU { invalid: [ }",
                    }
                ],
                "total": 1,
                "page": 1,
                "limit": 10,
                "has_more": False,
            },
        ),
    )
    page.evaluate(
        """
        () => {
          // Provide a fake Chart so we don't trigger the missing dependency error
          window.Chart = function () {
            this.destroy = function () {};
          };
          switchTab('tahlil');
        }
        """
    )
    page.evaluate("window.LabUpload.loadLabHistory()")
    
    # Verify that the invalid JSON did not crash the app, history list still rendered
    page.locator("#labHistoryList").get_by_text("Lab B").wait_for()
    assert page.locator("#labHistoryList").get_by_text("Ferritin normal aralıkta.").count() == 1
    
    # Verify that the fallback UI message is shown for missing numeric data
    page.locator("#noChartData").get_by_text("Grafik çizilebilecek sayısal veri (biyomarker) bulunamadı.").wait_for()
    assert not runtime_errors


def test_smart_grocery_data_isolation(authenticated_page) -> None:
    page, _context, runtime_errors, _user = authenticated_page
    
    # We will intercept the smart grocery API to return different responses based on target
    def intercept_grocery(route):
        request = json.loads(route.request.post_data or "{}")
        target = request.get("kimin_icin", "kendim")
        
        route.fulfill(
            status=200,
            content_type="application/json",
            body=json.dumps({
                "success": True,
                "categories": {
                    "protein": [{"name": f"{target} için protein"}]
                },
                "estimated_min_total": 100,
                "estimated_max_total": 200,
            }, ensure_ascii=False)
        )
        
    page.route("**/api/smart-grocery", intercept_grocery)

    page.evaluate(
        """
        window.currentProfile = {
            ...(window.currentProfile || {}),
            aile_uyeleri: [{id: 'member-ece', ad: 'Ece'}],
        };
        """
    )
    
    # Needs a weekly plan
    page.evaluate("window.currentPlanText = 'Test planı'")
    
    # Open grocery
    page.evaluate("window.openSmartGrocery()")
    page.locator("#smartGroceryModal").wait_for(state="visible")
    
    # Check default (kendim)
    page.locator("#smartGroceryContent").get_by_text("kendim için protein").wait_for()
    
    # Switch to member-ece
    page.locator("#groceryTarget").select_option("member-ece")
    page.locator("#smartGroceryContent").get_by_text("member-ece için protein").wait_for()
    
    # Switch back to kendim, should not make a new request and just show the cached data
    page.locator("#groceryTarget").select_option("kendim")
    page.locator("#smartGroceryContent").get_by_text("kendim için protein").wait_for()
    
    assert not runtime_errors


def test_curebot_history_restore_and_isolation(authenticated_page) -> None:
    page, _context, runtime_errors, _user = authenticated_page

    page.wait_for_function("window.ProfileManager && window.ProfileManager.getTargetCacheContext")
    
    kendim_context = page.evaluate("window.ProfileManager.getTargetCacheContext('kendim')")
    mert_context = page.evaluate("window.ProfileManager.getTargetCacheContext('member-mert')")
    
    conversation_id = "e2e-household-conversation"
    page.evaluate(
        "conversationId => { Object.keys(localStorage).filter(key => key.startsWith('cm_chat_v3_')).forEach(key => localStorage.removeItem(key)); localStorage.setItem('cm_chat_conversation_' + localStorage.getItem('cm_telefon'), conversationId); }",
        conversation_id,
    )
    
    def history_handler(route):
        _json(
            route,
            {
                "success": True,
                "loglar": [
                    {
                        "id": 1,
                        "eylem": "CureBot",
                        "kullanici_adi": "Test Kullanici",
                        "kullanici_girdisi": "Merhaba, benim icin ozel mesaj",
                        "asistan_ciktisi": "Kendim icin cevap",
                        "tarih": "2026-08-01T10:00:00",
                        "metadata": json.dumps({
                            "target_id": kendim_context["targetId"],
                            "target_scope": kendim_context["targetScope"],
                            "profile_fingerprint": kendim_context["profileFingerprint"],
                            "conversation_id": conversation_id,
                        })
                    },
                    {
                        "id": 2,
                        "eylem": "CureBot",
                        "kullanici_adi": "Test Kullanici",
                        "kullanici_girdisi": "Mert icin ozel mesaj",
                        "asistan_ciktisi": "Mert icin cevap",
                        "tarih": "2026-08-02T10:00:00",
                        "metadata": json.dumps({
                            "target_id": mert_context["targetId"],
                            "target_scope": mert_context["targetScope"],
                            "profile_fingerprint": mert_context["profileFingerprint"],
                            "conversation_id": conversation_id,
                        })
                    }
                ],
                "ok": True
            }
        )
    page.route("**/api/history*", history_handler)
    
    page.reload(); page.wait_for_function("window.ChatWidget"); page.locator("[data-cm-assistant-launcher]").click()
    page.locator("#cm-assistant-root[data-open='true']").wait_for(state="visible")
    
    page.locator("[data-cm-assistant-body]").get_by_text("Merhaba, benim icin ozel mesaj").wait_for(timeout=5000)
    page.locator("[data-cm-assistant-body]").get_by_text("Kendim icin cevap").wait_for(timeout=5000)
    page.locator("[data-cm-assistant-body]").get_by_text("Mert icin ozel mesaj").wait_for(timeout=5000)
    page.locator("[data-cm-assistant-body]").get_by_text("Mert icin cevap").wait_for(timeout=5000)

    page.evaluate(
        "() => { window.currentProfile = {...window.currentProfile, aile_uyeleri: [{id: 'member-mert', ad: 'Mert'}]}; window.updatePlanDropdown(window.currentProfile); }"
    )
    page.evaluate("window.switchTab('plan')")
    page.locator("#planTarget").select_option("member-mert")
    assert page.locator("[data-cm-assistant-body]").get_by_text("Merhaba, benim icin ozel mesaj").count() == 1
    assert page.locator("[data-cm-assistant-body]").get_by_text("Mert icin ozel mesaj").count() == 1

    assert not runtime_errors
