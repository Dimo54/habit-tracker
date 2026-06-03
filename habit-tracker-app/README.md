# Habit Tracker aplikacija

Lokalna Python/Streamlit aplikacija za svakodnevne navike, posebne zadatke po datumima i mesečnu statistiku.

## Pokretanje na Ubuntu-u

Otvori terminal u folderu projekta i pokreni:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
streamlit run app.py
```

Kada se pokrene, otvori adresu koju terminal prikaže, najčešće:

```text
http://localhost:8501
```

Podaci se čuvaju u fajlu `habit_tracker.db` koji se automatski napravi pored `app.py`.
