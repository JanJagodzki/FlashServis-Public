"""Dane wystawcy są konfiguracją instalacji, nigdy częścią publicznego kodu."""

import os
from io import BytesIO

from flask import has_request_context, session
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen.canvas import Canvas

def use_sample_receipt():
    return has_request_context() and session.get("demo_until") is not None

def receipt_details():
    if use_sample_receipt():
        return ["DEMO", "Dokument przykładowy"], "Nie wykonuj przelewu", ""
    lines = os.getenv("KP_ISSUER", "Dane wystawcy").split("|")
    return lines, os.getenv("KP_TRANSFER_TITLE", "Przelew"), os.getenv("KP_BANK", "")

def sample_template():
    buffer = BytesIO()
    page = Canvas(buffer, pagesize=A4)
    for top in (A4[1] - 10 * mm, A4[1] / 2 - 5 * mm):
        page.setFont("DejaVu-Bold", 12)
        page.drawString(20 * mm, top - 10 * mm, "KP  /  DEMO  /  Dokument przykładowy")
        page.setFont("DejaVu", 9)
        page.drawString(20 * mm, top - 17 * mm, "Wpłacający")
        page.drawString(20 * mm, top - 44 * mm, "Wykonane prace")
        page.drawRightString(184 * mm, top - 44 * mm, "Kwota (zł)")
        page.line(20 * mm, top - 46 * mm, 190 * mm, top - 46 * mm)
    page.save()
    buffer.seek(0)
    return buffer
