# FlashServis

Program do obsługi klientów, zleceń i tras serwisowych.

Uruchom Docker i otwórz terminal w katalogu projektu. Użyj Pythona 3.14.

```sh
python -m pip install -r requirements.txt
python local_setup.py prepare
docker compose up -d --wait
python local_setup.py init-db
python -m flask --app wsgi:app run
```

Otwórz [FlashServis](http://127.0.0.1:5000) i kliknij Demo. Polecenia z local_setup.py wykonaj tylko raz.
