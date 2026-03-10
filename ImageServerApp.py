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
import cv2
import shutil
import tempfile

class Config:
    def __init__(self):
        for var in ["CAMERA_USER", "CAMERA_PASSWORD", "HA_TOKEN"]:
                if not os.getenv(var):
                    raise ValueError(f"Required environment variable '{var}' is not set")
        
        self.HA_EVENT_ENDPOINT = 'http://192.168.178.139:8123/api/events/person_am_eingang'
        self.camera_ip = '192.168.178.31'        
        self.camera_url = f"http://{self.camera_ip}:8899/api/v1/snap.cgi"
        self.camera_params = {'chn': '0'}
        self.camera_auth = (os.getenv("CAMERA_USER"), os.getenv("CAMERA_PASSWORD"))  
        self.camera_url_rtsp = f"rtsp://{self.camera_auth[0]}:{self.camera_auth[1]}@{self.camera_ip}:554/live/ch{self.camera_params['chn']}"
        self.snapshot_folder = os.getenv("SNAPSHOT_FOLDER", "/tmp")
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
    f'{app.config_obj.snapshot_folder}/waitress.log',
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
    snap_thread = threading.Thread(target=get_rtsp_snapshot, daemon=True)
    snap_thread.start()
    return jsonify({'status': 'started'}), 200

def get_rtsp_snapshot():
    logger.info("Starte RTSP Snapshot Loop")
    config = app.config_obj
    callback_url = config.HA_EVENT_ENDPOINT
    
    cap = cv2.VideoCapture(config.camera_url_rtsp, cv2.CAP_FFMPEG)
    if not cap.isOpened():
        logger.error('Cannot open RTSP stream')
        send_home_assistant_message(f"Bewegung am Eingang um {time.strftime('%H:%M:%S, %d.%m.%Y')} :-( RTSP Stream konnte nicht geöffnet werden", config.HA_EVENT_ENDPOINT)
        return False

    # FPS sicher abrufen (Fallback auf 15, falls Stream keine Info liefert)
    fps = cap.get(cv2.CAP_PROP_FPS)
    if fps <= 0: fps = 15
    
    captured_count = 0
    frame_idx = 0
    frameRef = None
    
    # Erstellt ein permanentes Verzeichnis, das wir manuell im Worker löschen
    # (TemporaryDirectory würde sich löschen, sobald diese Funktion endet)
    tempDirPath = tempfile.mkdtemp(prefix='uploads_', dir=f'{config.snapshot_folder}/')
    
    try:
        while not stop_event.is_set() and captured_count < config.maxCounts:
            ret, frame = cap.read()
            if not ret:
                logger.warning("Frame konnte nicht gelesen werden")
                break
                
            frame_idx += 1
            
            # Nur jeden "FPS-ten" Frame prüfen (ca. 1 Frame pro Sekunde)
            if frame_idx % int(int(fps/2)) == 0:
                is_unique = False
                
                # Erster Frame ist immer die Referenz
                if frameRef is None:
                    is_unique = True
                else:
                    similarity = comparator.compare(frameRef, frame)
                    score = similarity.get('combined', 0)
                    logger.debug(f"Ähnlichkeit: ({(score * 100):.2f}%)")
                    
                    if score <= 0.97:
                        is_unique = True
                
                if is_unique:
                    timestamp = time.strftime("%Y%m%d_%H%M%S")
                    filename = os.path.join(tempDirPath, f'snapshot_{timestamp}_{captured_count}.jpg')
                    
                    # Qualität auf 20 für schnellere Verarbeitung/weniger Speicher
                    cv2.imwrite(filename, frame, [cv2.IMWRITE_JPEG_QUALITY, 20])
                    
                    frameRef = frame.copy() # Kopie speichern, um Speicher-Referenz-Fehler zu vermeiden
                    captured_count += 1
                    logger.info(f"Frame {captured_count} gespeichert.")

    except Exception as e:
        logger.error(f"Fehler im RTSP Loop: {e}")
        send_home_assistant_message(f"Fehler im RTSP Loop: {e}", config.HA_EVENT_ENDPOINT)

    finally:
        cap.release()
        cv2.destroyAllWindows()

    # Nur Job enqueuen, wenn auch Bilder gemacht wurden
    if captured_count > 0:
        job = q.enqueue(analyze_and_callback, tempDirPath, callback_url)
        logger.info(f"RTSP Snapshot Loop beendet. {captured_count} Bilder in Queue (Pfad: {tempDirPath})")
    else:
        # Falls kein Bild gemacht wurde, leeres Verzeichnis löschen
        os.rmdir(tempDirPath)
        logger.warning("Loop beendet, keine Bilder gespeichert.")

    return True


@app.route('/snapStop', methods=['GET'])        
def stop_loop():
    logger.info("Stop-Request erhalten, beende RTSP Snapshot Loop...")
    stop_event.set()
    return jsonify({'status': 'stopped'}), 200    

def send_home_assistant_message(message, ha_end_point):
    logger.info(f"Sende Nachricht an Home Assistant: {message}")
    ha_token = os.getenv('HA_TOKEN')
    if ha_token is None:
        logger.error("Fehler: Home Assistant Token nicht gesetzt. Bitte die Umgebungsvariable 'HA_TOKEN' setzen.")
        return
    
    headers = {
            'Authorization': f'Bearer {ha_token}',
            'Content-Type': 'application/json',
        }

    json_data = {"message": message}

    response = requests.post(ha_end_point, headers=headers, json=json_data)
    logger.info(f"Event 'person_am_eingang' am HA gesendet, Status: {response.status_code}")


if __name__ == '__main__':
    config  = app.config_obj
    os.makedirs(config.homeAssistant_destination, exist_ok=True)
    os.makedirs(config.snapshot_folder, exist_ok=True)
    serve(app, host='0.0.0.0', port=5000)