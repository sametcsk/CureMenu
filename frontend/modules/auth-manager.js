// frontend/modules/auth-manager.js

function clearAccountHealthCaches(accountKey) {
    const normalizedAccountKey = String(accountKey || '').trim();
    if (!normalizedAccountKey) return;

    const ownedPrefixes = [
        `cm_chat_v2_${normalizedAccountKey}_`,
        `cm_chat_v3_${normalizedAccountKey}_`,
        `cm_chat_conversation_${normalizedAccountKey}`,
        `cm_saved_plan_json_${normalizedAccountKey}_`,
        `cm_grocery_${normalizedAccountKey}_`,
        `cm_check_${normalizedAccountKey}_`,
        `cm_target_${normalizedAccountKey}_`,
    ];
    Object.keys(localStorage)
        .filter(key => ownedPrefixes.some(prefix => key.startsWith(prefix)))
        .forEach(key => localStorage.removeItem(key));
}

window.AuthManager = {
    getUser() {
        return {
            telefon: localStorage.getItem('cm_telefon') || '',
            kullanici_adi: localStorage.getItem('cm_kullanici_adi') || ''
        };
    },

    requireAuth() {
        const user = this.getUser();
        if (!user.telefon) {
            window.location.href = '/giris';
            return null;
        }
        return user;
    },

    // Giriş kimliği tek alandır: "@" içeriyorsa e-posta, değilse telefon (API iki yolu da destekler).
    async login(kimlikGirdisi, sifre) {
        const girdi = String(kimlikGirdisi || '').trim();
        const govde = girdi.includes('@') ? { email: girdi.toLowerCase(), sifre } : { telefon: girdi.replace(/\s/g, ''), sifre };
        const loginRes = await fetch((window.API || '') + '/api/login', {
            method: 'POST',
            credentials: 'include',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(govde),
        });
        
        const loginData = await loginRes.json();
        
        if (!loginRes.ok || !loginData.success) {
            throw new Error(loginData.detail || 'Giriş yapılamadı.');
        }

        const telefon = loginData.kimlik || govde.email || govde.telefon;  // sunucunun kanonik oturum kimliği (önbellek anahtarı)
        localStorage.setItem('cm_telefon', telefon);
        localStorage.setItem('cm_kullanici_adi', loginData.kullanici_adi || '');
        localStorage.setItem('cm_has_profile', loginData.has_profile ? 'true' : 'false');
        localStorage.removeItem('cm_active_tab');
        
        return loginData;
    },

    // E-posta zorunlu (arayüzde), telefon isteğe bağlı: boş telefon istekte hiç gönderilmez.
    async register(telefon, kullanici_adi, sifre, email) {
        const govde = { kullanici_adi, sifre, email: String(email || '').trim().toLowerCase() };
        if (telefon) govde.telefon = telefon;
        const registerRes = await fetch((window.API || '') + '/api/register', {
            method: 'POST',
            credentials: 'include',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(govde),
        });
        
        const registerData = await registerRes.json();
        
        if (!registerRes.ok || !registerData.success) {
            throw new Error(registerData.detail || 'Kayıt yapılamadı.');
        }
        
        localStorage.setItem('cm_telefon', registerData.kimlik || telefon || govde.email);
        localStorage.setItem('cm_kullanici_adi', registerData.kullanici_adi || kullanici_adi || '');
        localStorage.setItem('cm_has_profile', 'false');
        localStorage.setItem('cm_onboarding_done', 'false');
        
        return registerData;
    },

    async logout(hedef = '/') {
        const accountKey = this.getUser().telefon;
        try {
            await fetch((window.API || '') + '/api/logout', { method: 'POST', credentials: 'include' });
        } catch(e) {}

        clearAccountHealthCaches(accountKey);
        ['cm_telefon', 'cm_kullanici_adi', 'cm_has_profile', 'cm_onboarding_done', 'cm_disclaimer_ok', 'cm_active_tab', 'cm_analytics_anonymous', 'cm_research_cohort'].forEach(k => localStorage.removeItem(k));
        window.location.href = hedef;
    }
};

// Expose legacy global functions for backward compatibility with inline HTML handlers
window.getUser = () => window.AuthManager.getUser();
window.logout = () => window.AuthManager.logout();
