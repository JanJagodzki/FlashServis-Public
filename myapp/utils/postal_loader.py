# -*- coding: utf-8 -*-
"""
Ładowanie oficjalnego spisu kodów pocztowych do aplikacji.

Założenia:
- df_postal: zawiera pełne dane z Excela, W TYM duplikaty tego samego "Kod"
             (po to, by w podpowiedziach pokazać wszystkie miejscowości).
- postal_dict: słownik do autofill po pełnym kodzie, budowany z pierwszego
               wystąpienia "Kod" (unikalny indeks wymagany przez orient='index').
- dynamic_voivodeships / dynamic_counties: listy unikalnych wartości dla selectów.

Jeśli chcesz podać własną ścieżkę do pliku, ustaw zmienną środowiskową
POSTAL_XLSX_PATH na pełną ścieżkę do XLSX.
"""

import os
import pandas as pd

# Ścieżka do pliku Excel (możesz nadpisać przez POSTAL_XLSX_PATH)
postal_file = os.getenv(
    "POSTAL_XLSX_PATH",
    os.path.join(
        os.path.dirname(__file__),
        "..",
        "..",
        "data",
        "Oficjalny_Spis_Pocztowych_Numerw_Adresowych_2024.xlsx",
    ),
)

try:
    # Wczytaj dane (dtype=str zapewnia, że np. "63-410" nie zniknie przez NaN/numeryczny typ)
    df_postal = pd.read_excel(postal_file, sheet_name=0, dtype=str)

    # Upewnij się, że kolumny mają oczekiwane nazwy
    rename_map = {
        "Kod pocztowy": "Kod",
        # Poniższe często już mają dobre nazwy, ale mapujemy defensywnie
        "Wojewodztwo": "Województwo",
        "Powiat ": "Powiat",
        "Gmina ": "Gmina",
        "Miejscowosc": "Miejscowość",
    }
    df_postal.rename(columns=rename_map, inplace=True)

    # Wymagane kolumny
    required_cols = ["Kod", "Województwo", "Powiat", "Gmina", "Miejscowość"]
    for col in required_cols:
        if col not in df_postal.columns:
            df_postal[col] = ""

    # Czyszczenie i formatowanie
    for col in required_cols:
        df_postal[col] = df_postal[col].fillna("").astype(str).str.strip()

    # Estetyka nazw własnych
    df_postal["Województwo"] = df_postal["Województwo"].str.title()
    df_postal["Powiat"] = df_postal["Powiat"].str.title()
    df_postal["Gmina"] = df_postal["Gmina"].str.title()
    df_postal["Miejscowość"] = df_postal["Miejscowość"].str.title()

    # df_postal pozostaje pełny (w tym duplikaty "Kod"), aby w podpowiedziach
    # móc pokazać wszystkie miejscowości mające ten sam kod.

    # Słownik do autofill po pełnym kodzie:
    # - z pierwszego wystąpienia "Kod" (keep="first"), aby indeks był unikalny
    df_for_dict = df_postal[df_postal["Kod"] != ""].drop_duplicates(
        subset=["Kod"], keep="first"
    )
    postal_dict = df_for_dict.set_index("Kod")[
        ["Województwo", "Powiat", "Gmina", "Miejscowość"]
    ].to_dict(orient="index")

    # Dynamiczne listy (do selectów): unikalne, bez pustych
    dynamic_voivodeships = sorted([v for v in df_postal["Województwo"].unique().tolist() if v])
    dynamic_counties = sorted([p for p in df_postal["Powiat"].unique().tolist() if p])

except Exception as e:
    # Jeśli cokolwiek pójdzie nie tak, niech moduł się załaduje z pustymi strukturami
    print("❌ Błąd ładowania kodów pocztowych:", e)
    df_postal = pd.DataFrame(columns=["Kod", "Województwo", "Powiat", "Gmina", "Miejscowość"])
    postal_dict = {}
    dynamic_counties = []
    dynamic_voivodeships = []
