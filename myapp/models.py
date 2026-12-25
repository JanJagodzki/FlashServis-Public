from datetime import datetime
from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash
from myapp import db
from sqlalchemy import func, true

class User(UserMixin, db.Model):
    __tablename__ = "users"  # 👈 zmienione z "user"
    __table_args__ = {"schema": "public"}

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(150), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

class Client(db.Model):
    __tablename__ = "client"
    id = db.Column(db.Integer, primary_key=True)
    # Legacy rows stay NULL; only new inserts receive the actual creation time.
    created_at = db.Column(
        db.DateTime(timezone=True), nullable=True, server_default=func.now()
    )
    parent_id = db.Column(db.Integer, db.ForeignKey("client.id"), nullable=True)
    name = db.Column(db.String(255))
    phone = db.Column(db.String(50))
    phone2 = db.Column(db.String(50))
    phone3 = db.Column(db.String(50))
    email = db.Column(db.String(100))
    address = db.Column(db.String(200))
    city = db.Column(db.String(100))
    county = db.Column(db.String(100))
    voivodeship = db.Column(db.String(100))
    postal_code = db.Column(db.String(20))
    place_id = db.Column(db.String(200))
    last_service = db.Column(db.Date)
    description = db.Column(db.Text)
    coordinates = db.Column(db.String(100))
    service_interval = db.Column(db.Integer, default=1)
    status = db.Column(db.String(20), nullable=False, server_default="Aktywny")

    @staticmethod
    def is_inactive_status(value) -> bool:
        """Rozpoznaje różne zapisy statusu nieaktywnego."""
        import re

        normalized = re.sub(r"[\s_\-]+", "", str(value or "").strip().casefold())
        return normalized in {
            "ukryty",
            "ukryta",
            "ukryci",
            "hidden",
            "nieaktywny",
            "nieaktywna",
            "nieaktywni",
            "inactive",
        }

    @classmethod
    def hidden_service_client_ids(cls) -> set[int]:
        """
        Zwraca ID wszystkich rekordów należących do rodziny klienta,
        w której co najmniej jeden rekord ma status nieaktywny.

        Dzięki temu job zapisany na klonie/podkliencie również znika,
        gdy nieaktywny jest klient główny albo inny rekord tej samej rodziny.
        Wynik jest buforowany wyłącznie na czas pojedynczego requestu.
        """
        try:
            from flask import g, has_request_context

            if has_request_context():
                cached = getattr(g, "_hidden_service_client_ids", None)
                if cached is not None:
                    return cached
        except Exception:
            g = None
            has_request_context = lambda: False

        rows = db.session.query(cls.id, cls.parent_id, cls.status).all()
        if not rows:
            result: set[int] = set()
            if has_request_context():
                g._hidden_service_client_ids = result
            return result

        parent_by_id = {
            int(client_id): (int(parent_id) if parent_id is not None else None)
            for client_id, parent_id, _status in rows
        }

        root_cache: dict[int, int] = {}

        def root_id(client_id: int) -> int:
            if client_id in root_cache:
                return root_cache[client_id]

            current = client_id
            visited: set[int] = set()
            while True:
                if current in visited:
                    # Uszkodzona pętla w danych: traktujemy bieżący rekord jako korzeń.
                    root = current
                    break
                visited.add(current)

                parent_id = parent_by_id.get(current)
                if parent_id is None or parent_id not in parent_by_id:
                    root = current
                    break
                current = parent_id

            for item in visited:
                root_cache[item] = root
            return root

        inactive_roots = {
            root_id(int(client_id))
            for client_id, _parent_id, status in rows
            if cls.is_inactive_status(status)
        }
        if not inactive_roots:
            result: set[int] = set()
        else:
            result = {
                int(client_id)
                for client_id, _parent_id, _status in rows
                if root_id(int(client_id)) in inactive_roots
            }

        if has_request_context():
            g._hidden_service_client_ids = result
        return result

    @classmethod
    def service_jobs_visible_clause(cls):
        """
        Warunek SQL wykluczający wszystkie rekordy rodzin klientów nieaktywnych.
        Używaj po dołączeniu tabeli Client do zapytania.
        """
        hidden_ids = cls.hidden_service_client_ids()
        if not hidden_ids:
            return true()
        return ~cls.id.in_(hidden_ids)

    # relacja klonująca
    parent = db.relationship("Client", remote_side=[id], backref="clones")

    # powiązania
    equipment = db.relationship(
        "Equipment", backref="client", lazy=True, cascade="all, delete-orphan"
    )
    service_records = db.relationship(
        "ServiceRecord",
        backref=db.backref("client"),
        lazy="dynamic",
        cascade="all, delete-orphan",
    )
    service_descriptions = db.relationship(
        "ServiceDescription", backref=db.backref("client"), cascade="all, delete-orphan"
    )
    photos = db.relationship(
        "ClientPhoto", backref="client", lazy=True, cascade="all, delete-orphan"
    )

class Equipment(db.Model):
    __tablename__ = "equipment"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    eq_type = db.Column(db.String(50))
    client_id = db.Column(db.Integer, db.ForeignKey("client.id"), nullable=False)

    service_general = db.Column(db.Boolean, default=False)
    service_general_cost = db.Column(db.Numeric(10, 2), default=0)
    service_upper = db.Column(db.Boolean, default=False)
    service_upper_cost = db.Column(db.Numeric(10, 2), default=0)
    service_lower = db.Column(db.Boolean, default=False)
    service_lower_cost = db.Column(db.Numeric(10, 2), default=0)
    service_interval = db.Column(db.Integer, default=6)
    description = db.Column(db.Text)

    # relacja 1-N: tickety serwisowe (już istnieje poprzez backref w ServiceJob)


    service_descriptions = db.relationship(
        "ServiceDescription",  # model podrzędny
        backref="equipment",  # pozwala w ServiceDescription.equipment
        cascade="all, delete-orphan",
        lazy=True,
    )

class EquipmentAssignment(db.Model):
    __tablename__ = "equipment_assignment"
    id = db.Column(db.Integer, primary_key=True)
    client_id = db.Column(db.Integer, db.ForeignKey("client.id"), nullable=False)
    equipment_id = db.Column(db.Integer, db.ForeignKey("equipment.id"), nullable=False)
    custom_interval = db.Column(db.Integer)
    custom_cost = db.Column(db.Numeric(10, 2))
    service_general_override = db.Column(db.Boolean)

class ServiceRecord(db.Model):
    __tablename__ = "service_record"
    id = db.Column(db.Integer, primary_key=True)
    client_id = db.Column(db.Integer, db.ForeignKey("client.id"), nullable=False)
    service_date = db.Column(db.Date, nullable=False)
    completed = db.Column(db.Boolean, default=False)
    paid = db.Column(db.Boolean, default=False)
    visit_scheduled = db.Column(db.Boolean, default=False)
    service_cost = db.Column(db.Numeric(10, 2), default=0)

# models.py
class ServiceDescription(db.Model):
    __tablename__ = "service_description"

    id = db.Column(db.Integer, primary_key=True)
    client_id = db.Column(db.Integer, db.ForeignKey("client.id"), nullable=False)
    equipment_id = db.Column(
        db.Integer, db.ForeignKey("equipment.id", ondelete="CASCADE"), nullable=False
    )
    name = db.Column(db.String(200), nullable=False)
    price = db.Column(db.Numeric(10, 2), default=0, nullable=False)
    interval = db.Column(db.Integer)

# relacja wiele-do-wielu zestawy-klienci
set_clients = db.Table(
    "set_clients",
    db.Column("set_id", db.Integer, db.ForeignKey("service_set.id")),
    db.Column("client_id", db.Integer, db.ForeignKey("client.id")),
)

class ServiceSet(db.Model):
    __tablename__ = "service_set"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    is_complete = db.Column(db.Boolean, default=False)
    starting_point_text = db.Column(db.String(255))
    starting_point_coords = db.Column(db.String(50))
    ending_point = db.Column(db.String(200))
    search_query = db.Column(db.String(255))
    search_voivodeship = db.Column(db.String(100))
    search_county = db.Column(db.String(100))
    search_date_from = db.Column(db.Date)
    search_date_to = db.Column(db.Date)
    execution_date = db.Column(db.Date)

    clients = db.relationship(
        "Client", secondary=set_clients, backref=db.backref("service_sets", lazy="dynamic")
    )

class ServiceJob(db.Model):
    __tablename__ = "service_job"

    id = db.Column(db.Integer, primary_key=True)
    client_id = db.Column(db.Integer, db.ForeignKey("client.id"), nullable=False)
    equipment_id = db.Column(db.Integer, db.ForeignKey("equipment.id"), nullable=False)
    set_id = db.Column(db.Integer, db.ForeignKey("service_set.id"), nullable=True)

    set = db.relationship("ServiceSet", backref="jobs")
    scheduled_date = db.Column(db.Date, nullable=False)
    start_time = db.Column(db.Time, nullable=True)
    end_time = db.Column(db.Time, nullable=True)
    visit_scheduled = db.Column(db.Boolean, default=False)

    completed = db.Column(db.Boolean, default=False)
    notes = db.Column(db.Text)
    cost = db.Column(db.Numeric(10, 2), default=0)

    service_description_id = db.Column(db.Integer, db.ForeignKey("service_description.id"))
    service_desc = db.relationship("ServiceDescription")

    client = db.relationship("Client", backref="service_jobs")
    equipment = db.relationship("Equipment", backref="service_jobs")

    kp_order = db.Column(db.Integer, index=True)


    service_lines = db.relationship(
        "ServiceLine", backref="job", cascade="all, delete-orphan", lazy=True
    )

class EquipmentTemplate(db.Model):
    __tablename__ = "equipment_template"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    eq_type = db.Column(db.String(50))
    descriptions = db.relationship(
        "TemplateDescription",
        backref="template",
        cascade="all, delete-orphan",
    )

class TemplateDescription(db.Model):
    __tablename__ = "template_description"
    id = db.Column(db.Integer, primary_key=True)
    template_id = db.Column(db.Integer, db.ForeignKey("equipment_template.id"), nullable=False)
    name = db.Column(db.String(200), nullable=False)
    price = db.Column(db.Numeric(10, 2), default=0)
    interval = db.Column(db.Integer)

from datetime import timezone

created_at = datetime.now(timezone.utc)

class GeoEntry(db.Model):
    __tablename__ = "geo_entry"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(255), nullable=False)
    latitude = db.Column(db.Float, nullable=False)
    longitude = db.Column(db.Float, nullable=False)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

class ServiceLine(db.Model):
    __tablename__ = "service_line"

    id = db.Column(db.Integer, primary_key=True)
    job_id = db.Column(
        db.Integer, db.ForeignKey("service_job.id", ondelete="CASCADE"), nullable=False
    )

    name = db.Column(db.String(200), nullable=False)
    price = db.Column(db.Numeric(10, 2), default=0)

from datetime import datetime
from myapp import db

class ClientPhoto(db.Model):
    __tablename__ = "client_photos"

    id = db.Column(db.Integer, primary_key=True)
    client_id = db.Column(db.Integer, db.ForeignKey("client.id"), nullable=False)
    filename = db.Column(db.String(255), nullable=False)
    uploaded_at = db.Column(
        db.DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None)
    )

class ServiceSetPlan(db.Model):
    __tablename__ = "service_set_plan"
    set_id = db.Column(
        db.Integer, db.ForeignKey("service_set.id", ondelete="CASCADE"), primary_key=True
    )
    payload = db.Column(db.JSON, nullable=False)

# Completed work is always scheduled; unfinished work keeps the existing set rule.
from sqlalchemy import event as _service_job_event

@_service_job_event.listens_for(ServiceJob, "before_insert")
@_service_job_event.listens_for(ServiceJob, "before_update")
def _clear_unassigned_visit(_mapper, _connection, job):
    job.visit_scheduled = bool(job.completed or job.set_id is not None)
