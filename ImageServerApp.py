from time import time

from sympy import var
from flask import Flask, request, jsonify
from redis import Redis
from rq import Queue
import requests
from tasks import analyze_and_callback
import os
import time

class Config:
    def __init__(self):
        for var in ["CAMERA_USER", "CAMERA_PASSWORD", "HA_TOKEN"]:
                if not os.getenv(var):
                    raise ValueError(f"Required environment variable '{var}' is not set")
        
        self.HA_EVENT_ENDPOINT = 'http://192.168.178.139:8123/api/events/person_am_eingang'        
        self.camera_url = "http://192.168.178.31:8899/api/v1/snap.cgi"
        self.camera_params = {'chn': '0'}
        self.camera_auth = (os.getenv("CAMERA_USER"), os.getenv("CAMERA_PASSWORD"))  
        self.records = {"counts": 6, "delay": 1}
        self.snapshot_folder = os.getenv("SNAPSHOT_FOLDER", "/home/sa/git/src/uploads")
        self.snapshot_folder = os.getenv("HA_DEST_FOLDER", "/mnt/HA/media/eingang")


app = Flask(__name__)
app.config_obj = Config()

# Verbindung zu Redis und der Queue herstellen
q = Queue(connection=Redis())


@app.route('/health', methods=['GET'])
def health():
    """Health-Check Endpoint"""
    return jsonify({'status': 'ok'}), 200

@app.route('/snap', methods=['GET'])
def snap():
    config = app.config_obj
    callback_url = config.HA_EVENT_ENDPOINT # <-- temp: Hier die URL des Upload-Endpoints eintragen
    
    captured_count = 0
    
    # Wir machen die Schnappschüsse
    for x in range(config.records['counts']):   
        try:
            response = requests.get(config.camera_url, params=config.camera_params, auth=config.camera_auth, timeout=5)
            
            # Prüfen, ob der Aufruf erfolgreich war (Status 200)
            if response.status_code == 200:
                filename = f'{config.snapshot_folder}/snapshot_{time.strftime("%Y%m%d_%H%M%S", time.localtime())}_{x}.jpg'
                with open(filename, 'wb') as f:
                    f.write(response.content)
                    # Job in die Queue schieben
                job = q.enqueue(analyze_and_callback, filename, callback_url)
                captured_count += 1
            else:
                print(f"Fehler bei Bild {x}: Status {response.status_code}")
                
        except Exception as e:
            print(f"Verbindung zur Kamera fehlgeschlagen: {e}")

        # Warten, falls noch weitere Bilder folgen
        if x < config.records['counts'] - 1:  # Nur warten, wenn es noch weitere Bilder gibt
            time.sleep(config.records['delay'])
        
    return jsonify({
        'status': 'ok', 
        'images_saved': captured_count
    }), 200


if __name__ == '__main__':
    os.makedirs("/mnt/HA/media/eingang", exist_ok=True)
    app.run(host='0.0.0.0', port=5000)