import os
from flask import (
    abort,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    send_from_directory,
    url_for,
)
from flask_login import login_required
from myapp import db
from myapp.models import Client, ClientPhoto
from myapp.views.client_routes.blueprint import client_bp
from werkzeug.utils import secure_filename

ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "gif", "webp"}

def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS

def _client_photo_folder(client_id: int) -> str:
    """Fizyczny katalog zdjęć klienta używany przez upload i odczyt."""
    from myapp.tenancy import photo_root

    return os.path.join(photo_root(), str(int(client_id)))

def _save_client_photo(client: Client, file) -> ClientPhoto:
    """Zapisuje zdjęcie z unikalną nazwą i tworzy rekord ClientPhoto."""
    from uuid import uuid4

    if not file or not file.filename or not allowed_file(file.filename):
        raise ValueError("Niepoprawny plik zdjęcia.")

    original = secure_filename(file.filename)
    if not original:
        raise ValueError("Niepoprawna nazwa pliku.")

    stem, ext = os.path.splitext(original)
    filename = f"{stem[:80]}_{uuid4().hex[:10]}{ext.lower()}"

    # Validate the actual image, not just its filename or Content-Type.
    from io import BytesIO
    from PIL import Image, UnidentifiedImageError

    max_bytes = 15 * 1024 * 1024
    raw = file.stream.read(max_bytes + 1)
    if not raw or len(raw) > max_bytes:
        raise ValueError("Zdjęcie jest puste lub przekracza 15 MB.")
    expected_format = {
        ".jpg": "JPEG",
        ".jpeg": "JPEG",
        ".png": "PNG",
        ".gif": "GIF",
        ".webp": "WEBP",
    }.get(ext.lower())
    if expected_format is None:
        raise ValueError("Niepoprawne rozszerzenie zdjęcia.")
    try:
        with Image.open(BytesIO(raw)) as image:
            if image.format != expected_format or image.width * image.height > 60_000_000:
                raise ValueError("Niepoprawny format lub rozdzielczość zdjęcia.")
            image.verify()
        # verify() alone does not decode pixel data (notably for JPEG).
        with Image.open(BytesIO(raw)) as image:
            image.load()
    except (
        UnidentifiedImageError,
        OSError,
        ValueError,
        SyntaxError,
        Image.DecompressionBombError,
    ) as exc:
        raise ValueError("Nie udało się odczytać zdjęcia.") from exc

    folder = _client_photo_folder(client.id)
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, filename), "xb") as output:
        output.write(raw)

    photo = ClientPhoto(client_id=client.id, filename=filename)
    db.session.add(photo)
    db.session.flush()
    return photo

@client_bp.route("/client/<int:client_id>/gallery")
@login_required
def client_gallery(client_id):
    client = db.get_or_404(Client, client_id)
    photos = (
        ClientPhoto.query.filter_by(client_id=client.id)
        .order_by(ClientPhoto.uploaded_at.desc(), ClientPhoto.id.desc())
        .all()
    )
    return render_template("client_gallery.html", client=client, photos=photos)

@client_bp.route("/client/photo/<int:photo_id>")
@login_required
def client_photo_file(photo_id: int):
    """
    Serwuje zdjęcie przez Flask zamiast przez /static.
    Dzięki temu galeria działa również wtedy, gdy nginx ma osobny alias /static.
    """
    photo = db.get_or_404(ClientPhoto, photo_id)
    return send_from_directory(
        _client_photo_folder(photo.client_id),
        photo.filename,
        conditional=True,
    )

@client_bp.route("/client/<int:client_id>/upload_photo", methods=["POST"])
@login_required
def upload_client_photo(client_id):
    client = db.get_or_404(Client, client_id)
    try:
        _save_client_photo(client, request.files.get("file"))
        db.session.commit()
    except ValueError as exc:
        db.session.rollback()
        flash(str(exc), "danger")
        return redirect(url_for("client.client_gallery", client_id=client.id))
    except Exception:
        db.session.rollback()
        current_app.logger.exception("Błąd zapisu zdjęcia klienta %s", client.id)
        flash("Nie udało się zapisać zdjęcia.", "danger")
        return redirect(url_for("client.client_gallery", client_id=client.id))

    flash("✅ Zdjęcie dodane.", "success")
    return redirect(url_for("client.client_gallery", client_id=client.id))

@client_bp.route("/client/<int:client_id>/delete_photo/<int:photo_id>", methods=["POST"])
@login_required
def delete_client_photo(client_id, photo_id):
    photo = db.get_or_404(ClientPhoto, photo_id)
    if photo.client_id != client_id:
        abort(403)

    try:
        os.remove(os.path.join(_client_photo_folder(client_id), photo.filename))
    except OSError:
        pass

    db.session.delete(photo)
    db.session.commit()
    flash("🗑️ Zdjęcie usunięte.", "success")
    return redirect(url_for("client.client_gallery", client_id=client_id))
