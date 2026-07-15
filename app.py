import os
import pickle
import datetime
import pandas as pd
from flask import Flask, request, jsonify, send_file, render_template

app = Flask(__name__)

# --- CONFIGURATION PATHS ---
# BASE_DIR is now derived from this file's own location, so the app works
# unchanged on your laptop, a teammate's machine, or Render's servers.
# Every path can still be overridden with an environment variable if you
# ever want to point at a different folder (e.g. a mounted persistent disk).
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

MODEL_PATH = os.environ.get("MODEL_PATH", os.path.join(BASE_DIR, "models", "flood_rf_model.pkl"))
DATABASE_PATH = os.environ.get("DATABASE_PATH", os.path.join(BASE_DIR, "data", "recorded_flood_data.csv"))

CSV_COLUMNS = ["timestamp", "temperature", "humidity", "soil_moisture", "rain", "flood_level"]

# --- LOAD THE TRAINED MODEL ---
rf_model = None
if os.path.exists(MODEL_PATH):
    try:
        with open(MODEL_PATH, "rb") as f:
            rf_model = pickle.load(f)
        print("Model loaded successfully from", MODEL_PATH)
    except Exception as e:
        print(f"Warning: could not load model at {MODEL_PATH}: {e}")
else:
    print(f"Warning: model not found at {MODEL_PATH}. Predictions will return -1 until it's added.")

# --- INITIALIZE CSV DATABASE ---
os.makedirs(os.path.dirname(DATABASE_PATH), exist_ok=True)
if not os.path.exists(DATABASE_PATH):
    pd.DataFrame(columns=CSV_COLUMNS).to_csv(DATABASE_PATH, index=False)
    print("Created a new CSV storage database at", DATABASE_PATH)

# In-memory snapshot of the latest reading, used by the GET endpoint and
# to avoid hitting disk on every dashboard refresh.
latest_reading = {
    "timestamp": None,
    "temperature": 0.0,
    "humidity": 0.0,
    "soil_moisture": 0.0,
    "rain": 0,
    "flood_level": 0,
}


def _seed_latest_reading_from_csv():
    """On startup, recover the last known reading so the dashboard doesn't
    show empty state after a redeploy/restart."""
    global latest_reading
    try:
        df = pd.read_csv(DATABASE_PATH)
        if not df.empty:
            latest_reading = df.iloc[-1].to_dict()
    except Exception:
        pass


_seed_latest_reading_from_csv()


# --- PAGE ---
@app.route("/", methods=["GET"])
def dashboard():
    return render_template("index.html")


# --- API ENDPOINTS ---

# 1. POST API: Receives raw readings from NodeMCU, predicts flood level, and saves to CSV
@app.route("/api/sensor_data", methods=["POST"])
def receive_sensor_data():
    global latest_reading

    try:
        data = request.get_json(force=True, silent=False)

        temp = float(data["temperature"])
        humidity = float(data["humidity"])
        soil = float(data["soil_moisture"])
        rain = int(data["rain"])

        current_time = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        if rf_model is not None:
            input_features = pd.DataFrame(
                [[temp, humidity, soil, rain]],
                columns=["temperature", "humidity", "soil_moisture", "rain"],
            )
            flood_level = int(rf_model.predict(input_features)[0])
        else:
            flood_level = -1  # model unavailable fallback

        new_record = {
            "timestamp": current_time,
            "temperature": temp,
            "humidity": humidity,
            "soil_moisture": soil,
            "rain": rain,
            "flood_level": flood_level,
        }

        latest_reading = new_record

        df_new = pd.DataFrame([new_record])
        df_new.to_csv(DATABASE_PATH, mode="a", header=False, index=False)

        return (
            jsonify(
                {
                    "status": "success",
                    "message": "Data recorded and processed",
                    "predicted_flood_level": flood_level,
                }
            ),
            201,
        )

    except Exception as e:
        return jsonify({"status": "error", "message": f"Failed to process data: {str(e)}"}), 400


# 2. GET API: Fetches the absolute latest reading
@app.route("/api/latest_data", methods=["GET"])
def get_latest_data():
    return jsonify(latest_reading), 200


# 3. GET API: Fetches recent history for charting on the dashboard
@app.route("/api/history", methods=["GET"])
def get_history():
    limit = request.args.get("limit", default=200, type=int)
    try:
        df = pd.read_csv(DATABASE_PATH)
        df = df.tail(limit)
        return jsonify(df.to_dict(orient="records")), 200
    except Exception as e:
        return jsonify({"status": "error", "message": f"Failed to read history: {str(e)}"}), 500


# 4. DOWNLOAD ROUTE: Serves the accumulated CSV data sheet directly to a browser
@app.route("/download/database", methods=["GET"])
def download_database():
    if os.path.exists(DATABASE_PATH):
        return send_file(
            DATABASE_PATH,
            mimetype="text/csv",
            as_attachment=True,
            download_name=f"flood_records_{datetime.datetime.now().strftime('%Y%m%d')}.csv",
        )
    else:
        return jsonify({"status": "error", "message": "Database file does not exist yet."}), 404


# 5. HEALTH CHECK: handy for Render / uptime monitors
@app.route("/healthz", methods=["GET"])
def healthz():
    return jsonify({"status": "ok", "model_loaded": rf_model is not None}), 200


if __name__ == "__main__":
    # PORT is injected by Render; defaults to 5000 for local runs.
    # host='0.0.0.0' also lets your ESP8266 reach this over local Wi-Fi.
    port = int(os.environ.get("PORT", 5000))
    debug = os.environ.get("FLASK_DEBUG", "true").lower() == "true"
    app.run(host="0.0.0.0", port=port, debug=debug)
