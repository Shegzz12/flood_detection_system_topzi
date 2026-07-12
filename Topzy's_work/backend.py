import os
import pickle
import datetime
import pandas as pd
from flask import Flask, request, jsonify, send_file

app = Flask(__name__)

# --- CONFIGURATION PATHS ---
BASE_DIR = r"C:\Users\letinnovations-pc\Desktop\let\Topzy's_work"
MODEL_PATH = os.path.join(BASE_DIR, "flood_rf_model.pkl")
DATABASE_PATH = os.path.join(BASE_DIR, "recorded_flood_data.csv")

# --- LOAD THE TRAINED MODEL ---
if os.path.exists(MODEL_PATH):
    with open(MODEL_PATH, 'wb' if not os.path.exists(MODEL_PATH) else 'rb') as f:
        # Load the pre-trained Random Forest model
        rf_model = pickle.load(f)
    print("🤖 Machine Learning model loaded successfully!")
else:
    print(f"⚠️ Warning: Model not found at {MODEL_PATH}. Make sure to run your export cell first.")
    rf_model = None

# --- INITIALIZE CSV DATABASE ---
# Create the CSV file with headers if it does not exist yet
if not os.path.exists(DATABASE_PATH):
    df_headers = pd.DataFrame(columns=['timestamp', 'temperature', 'humidity', 'soil_moisture', 'rain', 'flood_level'])
    df_headers.to_csv(DATABASE_PATH, index=False)
    print("📁 Created a new CSV storage database.")

# Global variable to store the latest sensor reading in memory for the GET request
latest_reading = {
    "timestamp": "No data received yet",
    "temperature": 0.0,
    "humidity": 0.0,
    "soil_moisture": 0.0,
    "rain": 0,
    "flood_level": 0
}


# --- API ENDPOINTS ---

# 1. POST API: Receives raw readings from NodeMCU, predicts flood level, and saves to CSV
@app.route('/api/sensor_data', methods=['POST'])
def receive_sensor_data():
    global latest_reading
    
    try:
        # Accept JSON data from the request payload
        data = request.get_json()
        
        # Extract sensor inputs
        temp = float(data['temperature'])
        humidity = float(data['humidity'])
        soil = float(data['soil_moisture'])
        rain = int(data['rain'])
        
        # Format the current timestamp
        current_time = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        
        # 2. Pass readings through the ML model
        if rf_model is not None:
            # Prepare data frame format with correct feature names for the model
            input_features = pd.DataFrame([[temp, humidity, soil, rain]], 
                                          columns=['temperature', 'humidity', 'soil_moisture', 'rain'])
            prediction = rf_model.predict(input_features)
            flood_level = int(prediction[0])
        else:
            flood_level = -1  # Model error fallback
            
        # 3. Create a structure for the new record
        new_record = {
            "timestamp": current_time,
            "temperature": temp,
            "humidity": humidity,
            "soil_moisture": soil,
            "rain": rain,
            "flood_level": flood_level
        }
        
        # Update our in-memory global tracker
        latest_reading = new_record
        
        # 4. Save/Append data directly to the CSV database box
        df_new = pd.DataFrame([new_record])
        df_new.to_csv(DATABASE_PATH, mode='a', header=False, index=False)
        
        return jsonify({
            "status": "success",
            "message": "Data recorded and processed",
            "predicted_flood_level": flood_level
        }), 201

    except Exception as e:
        return jsonify({
            "status": "error",
            "message": f"Failed to process data: {str(e)}"
        }), 400


# 2. GET API: Fetches the absolute latest reading stored in memory
@app.route('/api/latest_data', methods=['GET'])
def get_latest_data():
    return jsonify(latest_reading), 200


# 3. DOWNLOAD ROUTE: Serves the accumulated CSV data sheet file directly to a browser
@app.route('/download/database', methods=['GET'])
def download_database():
    if os.path.exists(DATABASE_PATH):
        return send_file(
            DATABASE_PATH,
            mimetype='text/csv',
            as_attachment=True,
            download_name=f"flood_records_{datetime.datetime.now().strftime('%Y%m%d')}.csv"
        )
    else:
        return jsonify({"status": "error", "message": "Database file does not exist yet."}), 404


if __name__ == '__main__':
    # host='0.0.0.0' allows your ESP8266 to communicate over your local Wi-Fi network
    app.run(host='0.0.0.0', port=5000, debug=True)