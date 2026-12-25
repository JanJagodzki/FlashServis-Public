from flask import jsonify, render_template, request
from flask_login import login_required
from myapp.models import GeoEntry
from myapp.utils.postal_loader import df_postal
from myapp.utils.postal_resolution import postal_candidates, resolve_location
from myapp.views.client_routes.blueprint import client_bp

@client_bp.route("/get_location", methods=["POST"])
def get_location():
    data = request.get_json(silent=True) or {}
    code = data.get("postal_code", "")
    rows = postal_candidates(code, data.get("city", ""))
    chosen = resolve_location(
        code, data.get("city", ""), data.get("county", ""), data.get("voivodeship", "")
    )
    # Only return a full location when the town is unambiguous too.
    if chosen and len({r["Miejscowość"] for r in rows}) == 1:
        return jsonify(chosen)
    return jsonify(
        {"Województwo": "", "Powiat": "", "Gmina": "", "Miejscowość": "", "candidates": rows}
    )

@client_bp.route("/suggest_miejscowosci", methods=["POST"])
def suggest_miejscowosci():
    data = request.get_json(silent=True) or {}
    # Accept legacy full-code callers; never expand a two-digit prefix.
    return jsonify(postal_candidates(data.get("postal_code") or data.get("prefix", "")))

@client_bp.route("/powiaty_dla_woj", methods=["POST"])
def powiaty_dla_woj():
    data = request.get_json() or {}
    woj = data.get("wojewodztwo", "").strip().title()
    # filtrujemy df_postal po województwie i tworzymy listę powiatów
    pows = df_postal[df_postal["Województwo"] == woj]["Powiat"].dropna().unique()
    return jsonify(sorted(pows.tolist()))

@client_bp.route("/geoentries")
@login_required
def show_geoentries():
    entries = GeoEntry.query.order_by(GeoEntry.created_at.desc()).all()
    return render_template("geo_entries.html", entries=entries)
