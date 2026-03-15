import subprocess
import os
from datetime import datetime
import logging

# Configure logger
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# --- KONFIGURATION ---
IP_ADRESSE = "192.168.178.31"
BENUTZER = "<user>"
PASSWORT = "<passwd>" # Das Passwort aus der App (Lokale Anwendung)
DAUER_SEKUNDEN = 10
DATEI_NAME = f"aufnahme_{datetime.now().strftime('%Y%m%d_%H%M%S')}.mp4"

# RTSP URL für Galayou/Wansview (ch0 ist HD, ch1 wäre SD)
rtsp_url = f"rtsp://{BENUTZER}:{PASSWORT}@{IP_ADRESSE}:554/live/ch1"

def record_video():
    logger.info(f"Starte Aufnahme für {DAUER_SEKUNDEN} Sekunden...")
    
    # FFmpeg Befehl:
    # -i: Input URL
    # -t: Dauer in Sekunden
    # -c copy: Video-Daten direkt kopieren (spart CPU-Last und erhält Qualität)
    command = [
        'ffmpeg',
        '-y',               # Bestehende Dateien ohne Nachfrage überschreiben
        '-i', rtsp_url,
        '-t', str(DAUER_SEKUNDEN),
        '-c', 'copy',
        DATEI_NAME
    ]

    try:
        # Führt den Befehl aus und wartet, bis er fertig ist
        subprocess.run(command, check=True)
        logger.info(f"Erfolg! Video gespeichert als: {DATEI_NAME}")
    except subprocess.CalledProcessError as e:
        logger.error(f"Fehler bei der Aufnahme: {e}")
    except FileNotFoundError:
        logger.error("Fehler: FFmpeg wurde nicht gefunden. Bitte installiere FFmpeg.")

def send_home_assistant_event(file_path, ha_end_point):

    if not os.path.exists(file_path):
        logger.error(f"Datei nicht gefunden: {file_path}")
        return
    
    ha_token = os.getenv('HA_TOKEN')
    if ha_token is None:
        logger.error("Fehler: Home Assistant Token nicht gesetzt. Bitte die Umgebungsvariable 'HA_TOKEN' setzen.")
        return
    
    headers = {
            'Authorization': f'Bearer {ha_token}',
            'Content-Type': 'application/json',
        }

    json_data = {"video": file_path}

    response = requests.post(ha_end_point, headers=headers, json=json_data)
    logger.info(f"Event 'person_am_eingang' am HA gesendet, Status: {response.status_code}")


if __name__ == "__main__":
    record_video()