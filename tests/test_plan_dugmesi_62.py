"""Görev 62 küçük ön yüz düzeltmesi (frontend hata düzeltme istisnası, kurucu onaylı) — "Plan oluştur" düğmesi.

Kök neden: `dashboard.html` düğmesi etkin doğuyor, tıklama dinleyicisi ise `weekly-plan-manager.js` `init`'te
bağlanıyordu; modül yüklenmeden yapılan tıklama sessizce kayboluyordu. Düzeltme: HTML'de `disabled`, `init` dinleyiciyi
bağladıktan sonra açar.
"""
import re
from pathlib import Path


def test_plan_dugmesi_kapali_dogar_init_acar():
    html = Path("frontend/dashboard.html").read_text(encoding="utf-8")
    assert re.search(r'<button id="generatePlanBtn" disabled\b', html)
    js = Path("frontend/modules/weekly-plan-manager.js").read_text(encoding="utf-8")
    init = js[js.index("init() {"):js.index("async generatePlan()")]
    assert init.index("addEventListener('click'") < init.index("generateBtn.disabled = false")
