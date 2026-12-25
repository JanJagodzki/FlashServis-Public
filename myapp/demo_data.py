"""Fikcyjne dane do prezentacji. Nigdy nie odczytujemy kartotek innej firmy."""

from datetime import date, time, timedelta
from myapp import db
from myapp.models import Client, Equipment, ServiceJob, ServiceLine

EXAMPLES = [
    (
        "Pracownia Lipa",
        "Lipowa 12",
        "52.4076,16.9131",
        "Klimatyzator",
        "Przegląd klimatyzacji",
        180,
    ),
    ("Studio Polna", "Polna 4", "52.4142,16.8879", "Filtr wody", "Wymiana wkładów", 120),
    ("Dom pod Lasem", "Leśna 8", "52.3978,16.9362", "Kocioł", "Wymiana czujnika", 240),
    (
        "Biuro Nad Rzeką",
        "Parkowa 6",
        "52.4038,16.9005",
        "Pompa ciepła",
        "Kontrola ciśnienia",
        200,
    ),
]

def add_examples():
    today = date.today()
    for number, (name, street, coordinates, device, task, price) in enumerate(EXAMPLES):
        client = Client(
            name=name,
            email=f"kontakt{number + 1}@example.invalid",
            address=street,
            city="Poznań",
            county="Poznań",
            voivodeship="Wielkopolskie",
            postal_code="60-100",
            coordinates=coordinates,
            service_interval=6,
            last_service=today - timedelta(days=180),
            description="Przykład do testowania aplikacji",
        )
        equipment = Equipment(
            client=client, name=device, service_general=True, service_general_cost=price
        )
        job = ServiceJob(
            client=client,
            equipment=equipment,
            scheduled_date=today + timedelta(days=number // 2),
            start_time=time(9 + 2 * number),
            end_time=time(10 + 2 * number),
            notes=task,
            cost=price,
        )
        job.service_lines.append(ServiceLine(name=task, price=price))
        db.session.add(job)
