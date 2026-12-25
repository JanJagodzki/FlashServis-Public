#!/usr/bin/env python3
# -*- coding: utf-8 -*-

from __future__ import annotations

import argparse
import time

from sqlalchemy import func, or_

from myapp import create_app, db
from myapp.models import Client, GeoEntry, ServiceJob
from myapp.utils.geocoding import geocode_address

def build_full_address(client: Client) -> str:
    locality = " ".join(part for part in [client.postal_code, client.city] if part).strip()

    parts = [
        client.address,
        locality,
        client.county,
        client.voivodeship,
        "Polska",
    ]
    return ", ".join(str(part).strip() for part in parts if part and str(part).strip())

def missing_coordinates_filter():
    return or_(
        Client.coordinates.is_(None),
        func.trim(Client.coordinates) == "",
    )

def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--sleep", type=float, default=1.1)
    parser.add_argument("--only-with-jobs", action="store_true")
    parser.add_argument("--commit-every", type=int, default=20)
    args = parser.parse_args()

    app = create_app()

    with app.app_context():
        query = Client.query.filter(missing_coordinates_filter())

        if args.only_with_jobs:
            query = query.join(ServiceJob, ServiceJob.client_id == Client.id).distinct()

        query = query.filter(
            Client.address.isnot(None),
            func.trim(Client.address) != "",
            Client.city.isnot(None),
            func.trim(Client.city) != "",
        ).order_by(Client.id.asc())

        total = query.count()
        if args.limit > 0:
            query = query.limit(args.limit)

        client_ids = [client.id for client in query.all()]

        print(f"Klienci bez współrzędnych spełniający warunki: {total}")
        print(f"Klienci w tym uruchomieniu: {len(client_ids)}")

        if not args.apply:
            print("\nPodgląd pierwszych adresów:")
            for client_id in client_ids[:10]:
                client = db.session.get(Client, client_id)
                print(f"  {client.id}: {client.name or 'brak'} | {build_full_address(client)}")
            print("\nBrak zapisu. Uruchom ponownie z --apply.")
            return

        ok = 0
        failed = 0
        skipped = 0
        cache = {}

        for position, client_id in enumerate(client_ids, start=1):
            client = db.session.get(Client, client_id)
            if client is None:
                skipped += 1
                continue

            if client.coordinates and client.coordinates.strip():
                skipped += 1
                continue

            full_address = build_full_address(client)
            if not full_address:
                failed += 1
                print(f"[BRAK ADRESU] id={client.id} {client.name or 'brak'}")
                continue

            if full_address in cache:
                result = cache[full_address]
            else:
                result = geocode_address(full_address)
                cache[full_address] = result
                time.sleep(max(0.0, args.sleep))

            if not result:
                failed += 1
                print(
                    f"[NIE ZNALEZIONO] {position}/{len(client_ids)} id={client.id} | {full_address}"
                )
                continue

            lat, lon, place_id = result
            client.coordinates = f"{lat},{lon}"
            client.place_id = place_id

            db.session.add(
                GeoEntry(
                    name=client.name or f"Klient {client.id}",
                    latitude=float(lat),
                    longitude=float(lon),
                )
            )

            ok += 1
            print(
                f"[OK] {position}/{len(client_ids)} id={client.id} "
                f"| {client.name or 'brak'} | {client.coordinates}"
            )

            if ok % max(1, args.commit_every) == 0:
                db.session.commit()
                print(f"[COMMIT] zapisano dotychczas: {ok}")

        db.session.commit()

        remaining = Client.query.filter(missing_coordinates_filter()).count()
        print("\n=== PODSUMOWANIE ===")
        print(f"Zgeokodowano: {ok}")
        print(f"Nie znaleziono: {failed}")
        print(f"Pominięto: {skipped}")
        print(f"Nadal bez coordinates w całej tabeli Client: {remaining}")

if __name__ == "__main__":
    main()
