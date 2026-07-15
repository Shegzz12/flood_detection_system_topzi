# Watermark — Flood Monitoring Station

Flask API + dashboard for a NodeMCU/ESP8266 flood-sensor node. The device POSTs
readings, a Random Forest model scores the flood level, everything is logged
to CSV, and the dashboard visualizes it live.

```
flood-monitor/
├── app.py                  # Flask API + dashboard route
├── requirements.txt
├── Procfile                 # for Render/Heroku-style start command
├── render.yaml              # Render blueprint (optional, for one-click deploy)
├── templates/index.html     # dashboard page
├── static/css/style.css
├── static/js/dashboard.js
├── models/flood_rf_model.pkl  # <- add your trained model here (not included)
└── data/recorded_flood_data.csv  # created automatically on first run
```

## 1. Run it locally

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# Drop your trained model in place:
#   models/flood_rf_model.pkl

python app.py
```

Visit `http://localhost:5000` for the dashboard. Your ESP8266 should POST to
`http://<your-computer-ip>:5000/api/sensor_data` on the same Wi-Fi network.

No code changes are needed between local and hosted use — `app.py` resolves
all paths relative to its own location, and reads `MODEL_PATH`, `DATABASE_PATH`
and `PORT` from the environment if you ever want to override them.

## 2. Push to GitHub

```bash
git init
git add .
git commit -m "Flood monitoring station: API + dashboard"
git branch -M main
git remote add origin https://github.com/<your-username>/<repo-name>.git
git push -u origin main
```

The `.gitignore` keeps the generated CSV log and virtualenv out of the repo.
**Your `flood_rf_model.pkl` is not excluded** — commit it normally so it
deploys with the app (use [Git LFS](https://git-lfs.github.com/) instead if
it's larger than ~50MB).

## 3. Deploy on Render

**Option A — Blueprint (recommended):** push `render.yaml` to the repo, then
in Render click **New > Blueprint** and point it at your GitHub repo. Render
reads the file and configures the service automatically.

**Option B — Manual:**
1. **New > Web Service** → connect your GitHub repo.
2. Runtime: `Python 3`.
3. Build command: `pip install -r requirements.txt`
4. Start command: `gunicorn app:app`
5. Deploy.

Render assigns the port via the `PORT` environment variable, which `app.py`
already reads — no changes needed.

### A note on the CSV log in production
Render's free-tier disk is **ephemeral**: it resets on every deploy or
restart, so `recorded_flood_data.csv` won't survive indefinitely there. Fine
for testing; for a permanent log, either:
- attach a [Render persistent disk](https://render.com/docs/disks) and set
  `DATABASE_PATH` to a path on it (see the commented-out block in
  `render.yaml`), or
- swap the CSV writes in `app.py` for a small hosted database (Postgres,
  SQLite on a persistent disk, etc.) once you outgrow CSV.

## API reference

| Method | Route                | Purpose                                    |
|--------|-----------------------|---------------------------------------------|
| POST   | `/api/sensor_data`    | Submit a reading, get back the predicted flood level |
| GET    | `/api/latest_data`    | Latest reading (used by the dashboard)     |
| GET    | `/api/history?limit=` | Recent readings for charting               |
| GET    | `/download/database`  | Download the full CSV log                  |
| GET    | `/healthz`            | Uptime check                                |
| GET    | `/`                   | Dashboard                                   |

Example POST payload:
```json
{
  "temperature": 27.4,
  "humidity": 81.2,
  "soil_moisture": 63.0,
  "rain": 1
}
```

## Flood-level scale
Taken directly from your ESP8266 firmware's own classification logic:

| Level | Meaning       |
|-------|---------------|
| 0–1   | No tendency   |
| 2     | Medium tendency |
| 3     | High tendency |
| 4–5   | Flood alert!  |

The gauge and its color states (`static/js/dashboard.js`) mirror these bands
exactly. If the model's classes ever change, update `MAX_LEVEL` and
`LEVEL_LABELS` there, and the tick positions in `templates/index.html`'s
`<g class="ticks">` block.

## Pointing the ESP8266 at a hosted server
The firmware hardcodes a local IP:
```cpp
const char* serverPostUrl = "http://192.168.2.230:5000/api/sensor_data";
const char* serverGetUrl  = "http://192.168.2.230:5000/api/latest_data";
```
That's correct for talking to the Flask app on your home network, but once
the app is on Render you'd need to point the device at the public URL
instead (e.g. `https://your-app.onrender.com/api/sensor_data`). Two things
to know before you do:
- **It has to become `https://`, not `http://`.** Render only serves your
  app over TLS on its public domain.
- **`HTTPClient` on ESP8266 can't do a plain `http.begin(client, url)` for
  HTTPS** — it needs `WiFiClientSecure` instead of `WiFiClient`, plus either
  a certificate fingerprint or `client.setInsecure()` (simplest, but skips
  certificate validation — fine for a hobby project, not for anything
  security-sensitive).

If you want, I can adjust the `.ino` to switch between your local server and
the Render URL (or to use `WiFiClientSecure`) — just let me know which one
you're running against.
