# CarShelf 🚗

CarShelf is a mini Flask app that combines a clean web UI with a REST API to:
- Browse **all vehicle makes/models** from NHTSA vPIC (live)
- Save vehicles to a local **SQLite** “garage”
- Log maintenance intervals and view **Next Due** status

## Run locally
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python app.py
