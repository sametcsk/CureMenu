"""Minimal .xlsx yazıcı/okuyucu (yalnız standart kütüphane; bağımlılık eklememek için). Görev 24b.

Yazar: tek sayfa, metin/sayı hücreleri, stil (başlık/sarı/gri), sütun genişliği, açılır liste doğrulaması.
Okur: ilk sayfayı; paylaşılan dizgi (Excel kaydedince yazar), satır içi dizgi, sayı ve formül sonucu hücrelerini.
"""
from __future__ import annotations

import re
import zipfile
from typing import Any
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape

NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
STILLER = {None: 0, "baslik": 1, "sari": 2, "gri": 3, "kalin": 4}  # styles.xml cellXfs sırası


def sutun_harfi(i: int) -> str:
    """0 -> A, 25 -> Z, 26 -> AA."""
    s = ""
    i += 1
    while i:
        i, kalan = divmod(i - 1, 26)
        s = chr(65 + kalan) + s
    return s


_STILLER_XML = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="11"/><name val="Calibri"/></font></fonts>
<fills count="4"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill>
<fill><patternFill patternType="solid"><fgColor rgb="FFFFFF00"/><bgColor indexed="64"/></patternFill></fill>
<fill><patternFill patternType="solid"><fgColor rgb="FFD9E1F2"/><bgColor indexed="64"/></patternFill></fill></fills>
<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>
<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>
<cellXfs count="5">
<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"><alignment vertical="top" wrapText="1"/></xf>
<xf numFmtId="0" fontId="1" fillId="3" borderId="0" xfId="0" applyFont="1" applyFill="1"><alignment vertical="top" wrapText="1"/></xf>
<xf numFmtId="0" fontId="0" fillId="2" borderId="0" xfId="0" applyFill="1"><alignment vertical="top" wrapText="1"/></xf>
<xf numFmtId="0" fontId="0" fillId="3" borderId="0" xfId="0" applyFill="1"><alignment vertical="top" wrapText="1"/></xf>
<xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1"><alignment vertical="top" wrapText="1"/></xf>
</cellXfs>
<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>
</styleSheet>"""


def yaz(yol: str, satirlar: list[list[Any]], genislikler: list[float] | None = None, liste_dogrulama: dict[str, str] | None = None,
        sayfa_adi: str = "Yemekler") -> None:
    """`satirlar`: her hücre ya değer ya (değer, stil). `liste_dogrulama`: {"O2 O15": "Evet,Düzelt,Hayır"}."""
    govde = []
    for r, satir in enumerate(satirlar, start=1):
        hucreler = []
        for c, h in enumerate(satir):
            deger, stil = h if isinstance(h, tuple) else (h, None)
            adres = f"{sutun_harfi(c)}{r}"
            s = STILLER[stil]
            if deger is None or deger == "":
                if s:
                    hucreler.append(f'<c r="{adres}" s="{s}"/>')
            elif isinstance(deger, bool) or not isinstance(deger, (int, float)):
                hucreler.append(f'<c r="{adres}" s="{s}" t="inlineStr"><is><t xml:space="preserve">{escape(str(deger))}</t></is></c>')
            else:
                hucreler.append(f'<c r="{adres}" s="{s}"><v>{deger!r}</v></c>')
        govde.append(f'<row r="{r}">{"".join(hucreler)}</row>')
    sutunlar = ""
    if genislikler:
        sutunlar = "<cols>" + "".join(f'<col min="{i}" max="{i}" width="{w}" customWidth="1"/>' for i, w in enumerate(genislikler, start=1)) + "</cols>"
    dv = ""
    if liste_dogrulama:
        dv = f'<dataValidations count="{len(liste_dogrulama)}">' + "".join(
            f'<dataValidation type="list" allowBlank="1" showErrorMessage="1" sqref="{escape(alan)}"><formula1>"{escape(liste)}"</formula1></dataValidation>'
            for alan, liste in liste_dogrulama.items()) + "</dataValidations>"
    sayfa = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
             f'<worksheet xmlns="{NS["m"]}"><sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews>'
             f'{sutunlar}<sheetData>{"".join(govde)}</sheetData>{dv}</worksheet>')
    with zipfile.ZipFile(yol, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                   '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'
                   '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
                   '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
                   '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/></Types>')
        z.writestr("_rels/.rels", '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>')
        z.writestr("xl/workbook.xml", f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><workbook xmlns="{NS["m"]}" '
                   'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>'
                   f'<sheet name="{escape(sayfa_adi)}" sheetId="1" r:id="rId1"/></sheets></workbook>')
        z.writestr("xl/_rels/workbook.xml.rels", '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
                   '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>')
        z.writestr("xl/worksheets/sheet1.xml", sayfa)
        z.writestr("xl/styles.xml", _STILLER_XML)


def _sutun_indeksi(adres: str) -> int:
    harfler = re.match(r"[A-Z]+", adres).group(0)
    n = 0
    for h in harfler:
        n = n * 26 + (ord(h) - 64)
    return n - 1


def oku(yol: str) -> list[list[Any]]:
    """İlk sayfayı satır listesi olarak döndürür (eksik hücre = None). Sayılar float/int, metinler str."""
    with zipfile.ZipFile(yol) as z:
        paylasilan: list[str] = []
        if "xl/sharedStrings.xml" in z.namelist():
            kok = ET.fromstring(z.read("xl/sharedStrings.xml"))
            for si in kok.findall("m:si", NS):
                paylasilan.append("".join(t.text or "" for t in si.iter(f"{{{NS['m']}}}t")))
        sayfalar = sorted(n for n in z.namelist() if re.match(r"xl/worksheets/sheet\d+\.xml$", n))
        if not sayfalar:
            raise ValueError("xlsx içinde sayfa yok")
        kok = ET.fromstring(z.read(sayfalar[0]))
    satirlar: list[list[Any]] = []
    for satir in kok.iter(f"{{{NS['m']}}}row"):
        no = int(satir.get("r"))
        while len(satirlar) < no:
            satirlar.append([])
        hedef = satirlar[no - 1]
        for c in satir.findall("m:c", NS):
            i = _sutun_indeksi(c.get("r"))
            tip = c.get("t")
            v = c.find("m:v", NS)
            if tip == "inlineStr":
                deger: Any = "".join(t.text or "" for t in c.iter(f"{{{NS['m']}}}t"))
            elif v is None or v.text is None:
                deger = None
            elif tip == "s":
                deger = paylasilan[int(v.text)]
            elif tip in ("str", "e"):
                deger = v.text
            elif tip == "b":
                deger = v.text == "1"
            else:
                sayi = float(v.text)
                deger = int(sayi) if sayi.is_integer() else sayi
            while len(hedef) <= i:
                hedef.append(None)
            hedef[i] = deger
    return satirlar
