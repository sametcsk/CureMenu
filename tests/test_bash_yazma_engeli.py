"""Görev 84: Bash/PowerShell ile src/, tests/ ve kapı-korumalı yollara dosya yazmayı engelleyen PreToolUse hook'u.

CLAUDE.md 8c / Görev 43: korumalı yollara yalnız Write/Edit ile yazılır. Hook disiplin denetimidir (dürüst hata
yakalar); kasıtlı atlatma savunması değildir. Korumalı yol listesi `architecture_gate`'ten okunur (tek kaynak).
Yanlış pozitif (meşru komutun engellenmesi) bu dosyanın asıl konusudur: SERBEST tablosu gerçek oturum komutlarıdır.
"""
from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

KOK = Path(__file__).resolve().parents[1]
HOOK = KOK / ".claude" / "hooks" / "bash_yazma_engeli.py"


@pytest.fixture(scope="module")
def hook():
    spec = importlib.util.spec_from_file_location("bash_yazma_engeli", HOOK)
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


HD = "\n"  # heredoc satır sonu (testte okunur kalsın)

_KURUCU_YOLU = pytest.mark.skipif(
    KOK.name.lower() != "healmenu", reason="komut kurucunun makinesindeki depo yoluna (…\\healmenu) bağlı")

ENGELLENMELI = [
    # --- yerinde düzenleme
    "sed -i 's/a/b/' src/x.py",
    "sed -i.bak 's/a/b/' tests/test_x.py",
    "sed --in-place -e 's/a/b/' src/x.py",
    "sed -ni 's/a/b/p' src/x.py",
    "perl -pi -e 's/a/b/' src/x.py",
    "awk -i inplace '{print}' src/x.py",
    # --- yönlendirme
    "echo hi > src/x.py",
    "echo hi >> tests/a.py",
    "printf x >| src/a.py",
    "echo x &> src/a.py",
    "echo x 2> src/a.py",
    "cat > src/new.py <<'EOF'" + HD + "print(1)" + HD + "EOF",
    "echo x > data/ilac_dipnotlari.json",
    "echo x > .githooks/pre-commit",
    "echo x > .claude/hooks/architecture_gate.py",
    "echo x > alembic/versions/0100_x.py",
    "echo x > apps/web/a.ts",
    "echo x > src/quality/besin.py",
    # --- tee / cp / mv / yama
    "echo x | tee src/a.py",
    "echo x | tee -a tests/a.py",
    "cp .tmp/a.py src/a.py",
    "mv x.py tests/x.py",
    "install -m 644 a.py src/a.py",
    "git apply fix.patch",
    "patch -p1 < fix.diff",
    # --- satır içi python (heredoc / -c)
    "python - <<'E'" + HD + "open('src/x.py','w').write('a')" + HD + "E",
    "python - <<'E'" + HD + "p = 'tests/test_a.py'" + HD + "s = open(p).read().replace('a','b')" + HD + "open(p,'w',encoding='utf-8').write(s)" + HD + "E",
    "python -c \"open('tests/a.py','w').write('x')\"",
    "python -c \"from pathlib import Path; Path('src/a.py').write_text('x')\"",
    "python -c \"import shutil; shutil.copy('a','src/a.py')\"",
    "python -c \"open(p,'w').write('x')\"",  # hedef bilinmiyor + .tmp yok
    # --- sarmalayıcı kabuk
    "bash -c \"sed -i s/a/b/ src/x.py\"",
    "sh -c 'echo x > tests/a.py'",
    # --- mutlak / değişkenli / cd ile göreli yollar
    # Kurucunun makinesindeki mutlak yollar: yalnız depo `…\healmenu` altındaysa anlamlı (başka klonda hook yolu
    # depo içi saymaz). Eşdeğer, makineden bağımsız kapsam aşağıdaki `KOK` türevli satırlarda.
    pytest.param("echo x > C:\\Users\\samet\\PycharmProjects\\healmenu\\src\\x.py", marks=_KURUCU_YOLU),
    pytest.param("echo x > /c/Users/samet/PycharmProjects/healmenu/src/x.py", marks=_KURUCU_YOLU),
    f"echo x > {KOK.as_posix()}/src/x.py",
    f"echo x > {KOK.as_posix()}/tests/x.py",
    "echo x > $CLAUDE_PROJECT_DIR/src/x.py",
    "echo x > \"$CLAUDE_PROJECT_DIR/tests/x.py\"",
    "cd src && echo x > a.py",
    "cd tests; sed -i 's/a/b/' test_a.py",
]

SERBEST = [
    # --- oturumdaki gerçek komutlar
    "python -m pytest -q tests --ignore=tests/e2e -n 12 --dist loadfile -rf --tb=short > .tmp/reports/a13_tam.txt 2>&1",
    "python -m pytest -q tests/test_a.py -rf --tb=short > .tmp/reports/a.txt 2>&1; tail -3 .tmp/reports/a.txt | cut -c1-200",
    "(python -m pytest -q tests/e2e -rf --tb=short > .tmp/reports/e2e.txt 2>&1; echo \"e2e bitti\" >> .tmp/reports/e2e.txt)",
    "git commit -q -m \"$(cat <<'EOF'" + HD + "Gorev 84: sed -i ve > src/x.py ile yazmak yasak, tests/ icin de" + HD + "EOF" + HD + ")\"",
    "git commit -m \"fix: src/ ve tests/ > yonlendirme sed -i\"",
    "grep -n \"sed -i\" CLAUDE.md",
    "grep \"> src/x\" notlar.txt",
    "echo \"a > src/x.py\"",
    "echo x > .tmp/reports/x",
    "echo x >> .tmp/reports/x.txt 2>/dev/null",
    "ls src > /dev/null 2>&1",
    "echo err >&2",
    "git diff src > .tmp/d.diff",
    "git add src/x.py && git add tests/t.py",
    "for f in src/a.py tests/b.py; do git add \"$f\"; done",
    "git checkout -q main && git merge --no-ff gorev84-a1-1 -m \"Merge\"",
    "git apply --check fix.patch",
    "git apply --stat fix.patch",
    "git push origin main > .tmp/reports/push.txt 2>&1; echo \"push cikis=$?\" >> .tmp/reports/push.txt",
    # --- okuma
    "sed -n 1,20p src/x.py",
    "sed 's/a/b/' src/x.py > .tmp/out.txt",
    "cat src/x.py tests/t.py",
    "ls src tests && wc -l src/routers/chat.py",
    "rm -rf tests/__pycache__",
    "cd src && ls",
    "cd src && cat a.py > ../.tmp/x.txt",
    # --- python: salt okuma / yalnız .tmp'ye yazma / betik çalıştırma
    "python - <<'E'" + HD + "import json" + HD + "print(json.load(open('.claude/settings.json')))" + HD + "E",
    "python -c \"print(1)\"",
    "python -c \"open('.tmp/reports/a.txt','w').write('x')\"",
    "python - <<'E'" + HD + "p='docs/klinik/bilinen_sorunlar.md'" + HD + "open(p,'a',encoding='utf-8').write('x')" + HD + "E",
    "python - <<'E'" + HD + "p='CLAUDE.md'" + HD + "s=open(p,encoding='utf-8').read()" + HD + "open(p,'w',encoding='utf-8').write(s)" + HD + "E",
    "python scripts/hibrit_tohum.py",
    "python .claude/hooks/architecture_gate.py --status",
    # --- repo dışı ve korumasız yollar
    "echo x > /tmp/a.txt",
    "cat > C:\\Users\\samet\\AppData\\Local\\Temp\\claude\\scratchpad\\s.py <<'EOF'" + HD + "print(1)" + HD + "EOF",
    "echo x > docs/not.md",
    "echo x > frontend/a.js",
    "sed -i 's/a/b/' .tmp/reports/x.txt",
    "tee .tmp/reports/x.txt < /dev/null",
    "cp src/a.py .tmp/yedek.py",
    "mv .tmp/a .tmp/b",
    "bash -c \"echo x > .tmp/a\"",
]

PS_ENGELLENMELI = [
    "Set-Content -Path src/x.py -Value 'a'",
    "(Get-Content src/x.py) -replace 'a','b' | Set-Content src/x.py",
    "'x' | Out-File tests\\a.py",
    "Add-Content tests/a.py \"x\"",
    "\"x\" > src\\a.py",
    "Copy-Item .tmp\\a.py src\\a.py",
    "[IO.File]::WriteAllText('src/a.py','x')",
    "New-Item -ItemType File -Path tests/test_new.py",
]

PS_SERBEST = [
    "Get-Content src/x.py",
    "Set-Content -Path .tmp/reports/a.txt -Value 'x'",
    "python -m pytest -q tests > .tmp/reports/x.txt 2>&1",
    "Get-ChildItem src -Recurse | Select-Object -First 3",
    "git status --short",
]


@pytest.mark.parametrize("komut", ENGELLENMELI)
def test_engellenmeli(hook, komut):
    assert hook.incele(komut, "Bash", str(KOK)), f"engellenmeliydi: {komut!r}"


@pytest.mark.parametrize("komut", SERBEST)
def test_serbest_kalmali_yanlis_pozitif_yok(hook, komut):
    assert hook.incele(komut, "Bash", str(KOK)) is None, f"meşru komut engellendi: {komut!r}"


@pytest.mark.parametrize("komut", PS_ENGELLENMELI)
def test_powershell_engellenmeli(hook, komut):
    assert hook.incele(komut, "PowerShell", str(KOK)), f"engellenmeliydi: {komut!r}"


@pytest.mark.parametrize("komut", PS_SERBEST)
def test_powershell_serbest(hook, komut):
    assert hook.incele(komut, "PowerShell", str(KOK)) is None, f"meşru komut engellendi: {komut!r}"


def test_korunan_yol_listesi_tek_kaynak_gate(hook):
    """Liste elle yazılmaz: kapının her statik korumalı yolu hook'ta da korumalı (ve src/tests/apps/alembic)."""
    gate = hook.gate
    for yol in (*gate.GATED_FILES, *gate.GATED_CLINICAL_DATA, *gate.GATED_KAPI_DAYANAKLARI):
        yol = yol + "ornek.json" if yol.endswith("/") else yol  # dizin öneki girdisi: altındaki dosya
        assert hook.korumali_mi(yol), yol
    for yol in ("src/yeni.py", "tests/test_yeni.py", "apps/web/a.ts", "alembic/versions/0100_x.py"):
        assert hook.korumali_mi(yol), yol
    for yol in (".tmp/reports/x.txt", "docs/not.md", "frontend/a.js", "scripts/hibrit_tohum.py", "README.md"):
        assert not hook.korumali_mi(yol), yol


def test_ayristirici_hatasinda_komut_engellenmez_uyari_basilir(hook, monkeypatch, capsys):
    def patla(*a, **k):
        raise RuntimeError("ayrıştırıcı bozuldu")

    monkeypatch.setattr(hook, "incele", patla)
    olay = {"tool_name": "Bash", "tool_input": {"command": "echo x > src/a.py"}, "cwd": str(KOK)}
    monkeypatch.setattr(sys, "stdin", __import__("io").StringIO(json.dumps(olay)))
    assert hook.main() == 0
    cikti = capsys.readouterr()
    assert "permissionDecision" not in cikti.out and "UYARI" in cikti.err


def _calistir(olay: dict | str) -> subprocess.CompletedProcess:
    girdi = olay if isinstance(olay, str) else json.dumps(olay)
    return subprocess.run([sys.executable, str(HOOK)], input=girdi, capture_output=True, text=True, encoding="utf-8",
                          cwd=str(KOK), timeout=30)


def test_protokol_engelleme_json_doner():
    r = _calistir({"tool_name": "Bash", "tool_input": {"command": "sed -i 's/a/b/' src/x.py"}, "cwd": str(KOK)})
    cikti = json.loads(r.stdout)
    assert r.returncode == 0 and cikti["hookSpecificOutput"]["permissionDecision"] == "deny"
    assert "Write/Edit" in cikti["hookSpecificOutput"]["permissionDecisionReason"]


def test_protokol_serbest_komut_sessiz():
    r = _calistir({"tool_name": "Bash", "tool_input": {"command": "python -m pytest -q tests > .tmp/reports/x.txt 2>&1"}, "cwd": str(KOK)})
    assert r.returncode == 0 and r.stdout.strip() == ""


@pytest.mark.parametrize("girdi", ["", "bu json degil", "[]", json.dumps({"tool_name": "Bash"}), json.dumps({"tool_input": {"command": 5}})])
def test_protokol_bozuk_girdi_fail_open(girdi):
    r = _calistir(girdi)
    assert r.returncode == 0 and "permissionDecision" not in r.stdout


def test_hook_settings_json_a_kayitli():
    ayar = json.loads((KOK / ".claude" / "settings.json").read_text(encoding="utf-8"))
    girdiler = [g for g in ayar["hooks"]["PreToolUse"] if "Bash" in g["matcher"] and "PowerShell" in g["matcher"]]
    assert girdiler and any("bash_yazma_engeli.py" in h["command"] for g in girdiler for h in g["hooks"])
