from time import time
import threading
from CompareImages import ImageComparator
from sympy import var
import logging
from logging.handlers import TimedRotatingFileHandler
from flask import Flask, request, jsonify
from waitress import serve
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
        self.homeAssistant_destination = os.getenv("HA_DEST_FOLDER", "/mnt/HA/media/eingang")
        self.maxCounts = 180


app = Flask(__name__)
app.config_obj = Config()

# Verbindung zu Redis und der Queue herstellen
q = Queue(connection=Redis())
stop_event = threading.Event()
loop_thread = None
comparator = ImageComparator()

# Logger konfigurieren
logger = logging.getLogger('waitress')
logger.setLevel(logging.INFO)
fh = TimedRotatingFileHandler(
    '/tmp/waitress.log',
    when='midnight',    # Rotate daily at midnight
    interval=1,
    backupCount=7       # Keep 7 days of logs
)
formatter = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s')
fh.setFormatter(formatter)
logger.addHandler(fh)


@app.route('/health', methods=['GET'])
def health():
    """Health-Check Endpoint"""
    return jsonify({'status': 'ok'}), 200

@app.route('/snap', methods=['GET'])
def snap():
    stop_event.clear()
    snap_thread = threading.Thread(target=snapLoop, daemon=True)
    snap_thread.start()
    return jsonify({'status': 'started'}), 200

def snapLoop():
    config = app.config_obj
    callback_url = config.HA_EVENT_ENDPOINT # <-- temp: Hier die URL des Upload-Endpoints eintragen
    captured_count = 0
    filenameRef = None

    while not stop_event.is_set() and captured_count < config.maxCounts:
        try:
            # Schnappschuss von der Kamera abrufen
            response = requests.get(config.camera_url, params=config.camera_params, auth=config.camera_auth, timeout=5)
            
            # Prüfen, ob der Aufruf erfolgreich war (Status 200)
            if response.status_code == 200:
                filename = f'{config.snapshot_folder}/snapshot_{time.strftime("%Y%m%d_%H%M%S", time.localtime())}_{captured_count}.jpg'
                with open(filename, 'wb') as f:
                    f.write(response.content)
                # Ähnlichkeit zum letzten Bild berechnen, wenn es eines gibt   
                if (captured_count > 0):
                    similarity = comparator.compare(filenameRef, filename)
                    logger.info(f"Ähnlichkeit von {filenameRef} zum letzten Bild {filename}: ({(similarity['combined'] * 100):.2f}%)")
               # entsprechend der Ähnlichkeit entscheiden, ob das Bild analysiert werden soll
                if (captured_count == 0 or similarity['combined'] <= 0.97):
                    job = q.enqueue(analyze_and_callback, filename, callback_url)
                    filenameRef = filename
                    logger.info(f"Bild {filename} zur Analyse in die Queue gestellt (Job-ID: {job.id})")
                else:
                    logger.info(f"Bild {filename} übersprungen (zu ähnlich zum letzten Bild)")
                    stop_event.wait(timeout=1)

                captured_count += 1
                
            else:
                logger.warning(f"Fehler bei Bild {captured_count}: Status {response.status_code}")
                
        except Exception as e:
            logger.error(f"Verbindung zur Kamera fehlgeschlagen: {e}")


@app.route('/snapStop', methods=['GET'])        
def stop_loop():
    stop_event.set()
    return jsonify({'status': 'stopped'}), 200    


if __name__ == '__main__':
    config  = app.config_obj
    os.makedirs(config.homeAssistant_destination, exist_ok=True)
    os.makedirs(config.snapshot_folder, exist_ok=True)
    serve(app, host='0.0.0.0', port=5000)