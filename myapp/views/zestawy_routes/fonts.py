from flask import current_app
from pathlib import Path
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

def _register_pl_fonts():
    base = Path(current_app.root_path) / "static" / "fonts"
    candidates_reg = [
        base / "DejaVuSans.ttf",
        base / "dejavusans.ttf",
        Path("DejaVuSans.ttf"),
        Path("dejavusans.ttf"),
    ]
    candidates_bold = [
        base / "DejaVuSans-Bold.ttf",
        base / "dejavusans-bold.ttf",
        Path("DejaVuSans-Bold.ttf"),
        Path("dejavusans-bold.ttf"),
    ]
    for p in candidates_reg:
        if p.exists():
            pdfmetrics.registerFont(TTFont("DejaVu", str(p)))
            break
    for p in candidates_bold:
        if p.exists():
            pdfmetrics.registerFont(TTFont("DejaVu-Bold", str(p)))
            break

def _kp_document_fonts():
    # FLASH_SERVIS_KP_FINAL_20261009
    from pathlib import Path
    from flask import current_app
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    folder = Path(current_app.root_path) / "static" / "fonts" / "flashservis_kp"
    fonts = [
        ("FlashServisKP-Regular", "KP_Regular.ttf", False),
        ("FlashServisKP-Bold", "KP_Bold.ttf", True),
    ]
    for alias, filename, expected_bold in fonts:
        if alias not in pdfmetrics.getRegisteredFontNames():
            font = TTFont(alias, str(folder / filename))
            if bool(font.face.flags & 262144) != expected_bold:
                raise ValueError("Nieprawidłowy krój czcionki KP: " + filename)
            pdfmetrics.registerFont(font)
    return fonts[0][0], fonts[1][0]
