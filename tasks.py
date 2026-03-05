import time
import requests
from ultralytics import YOLO
import cv2
import os
import shutil
from pathlib import Path
import subprocess
import numpy as np
import logging
from logging.handlers import RotatingFileHandler

# Logger konfigurieren
logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

# Log-Format
log_format = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')

# RotatingFileHandler - Datei mit Rotation
log_dir = Path(os.getenv('SNAPSHOT_FOLDER'))
log_dir.mkdir(exist_ok=True)
log_file = log_dir / 'tasks.log'

# Max 5MB pro Datei, max 5 Backup-Dateien
rotating_handler = RotatingFileHandler(
    log_file,
    maxBytes=5*1024*1024,  # 5 MB
    backupCount=5
)
rotating_handler.setLevel(logging.INFO)
rotating_handler.setFormatter(log_format)
logger.addHandler(rotating_handler)

# StreamHandler - Console-Output
stream_handler = logging.StreamHandler()
stream_handler.setLevel(logging.INFO)
stream_handler.setFormatter(log_format)
logger.addHandler(stream_handler)


def analyze_and_callback(file_folder, ha_endpoint_url):
    logger.info(f"Starte Analyse für: {file_folder}...")
    folder_path = Path(file_folder)
    
    # YOLO Model laden
    model = YOLO('yolo26m.pt')  
    model.cpu()  # Auf CPU ausführen
    
    # Alle Bilder sammeln (sortiert)
    all_images = sorted([img.name for img in folder_path.glob("*") 
                        if img.is_file() and img.suffix.lower() in (".jpg", ".jpeg", ".png")])
    
    if not all_images:
        logger.info(f"Keine Bilder in {folder_path} gefunden")
        return
    
    logger.info(f"Gefunden {len(all_images)} Bilder - starte YOLO-Analyse...")
    
    # Nur Bilder mit Personen filtern
    images_with_persons = []
    for image_name in all_images:
        img_path = folder_path / image_name
        results = model(str(img_path), classes=[0])  # Nur Personen (Klasse 0)
        
        # Personen gefunden?
        has_persons = any(int(box.cls) == 0 for result in results for box in result.boxes)
        
        if has_persons:
            images_with_persons.append(image_name)
            logger.info(f"✓ {image_name} - Personen gefunden")
        else:
            logger.debug(f"✗ {image_name} - Keine Personen, übersprungen")
    
    if not images_with_persons:
        logger.info("Keine Bilder mit Personen gefunden")
        return
    
    logger.info(f"{len(images_with_persons)} Bilder mit Personen - starte Videoerstellung...")
    
    # Video-Path basierend auf erstem Bild mit Personen
    first_image_stem = Path(images_with_persons[0]).stem
    video_path = folder_path / f"{first_image_stem}.mp4"
    
    # Erste Frame laden für Dimensionen
    first_frame = cv2.imread(str(folder_path / images_with_persons[0]))
    if first_frame is None:
        logger.error(f"Fehler: Konnte nicht auf Bild {images_with_persons[0]} zugreifen")
        return
    
    height, width = (320, 680)
    logger.info(f"Video-Auflösung: {width}x{height}, 1 FPS")
    
    # ffmpeg Kommando mit image2pipe
    ffmpeg_cmd = [
        'ffmpeg',
        '-framerate', '1',
        '-f', 'image2pipe',
        '-i', '-',
        '-c:v', 'libx264',
        '-s', f'{width}x{height}',
        '-r', f'{len(images_with_persons)}',
        '-pix_fmt', 'yuv420p',
        '-y',
        str(video_path)
    ]
    
    logger.info(f"Starte ffmpeg: {' '.join(ffmpeg_cmd)}")
    
    # ffmpeg Process starten
    process = subprocess.Popen(ffmpeg_cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE, stdout=subprocess.PIPE)
    
    # Nur Bilder mit Personen als Frames hinzufügen (JPEG Daten pipen)
    for i, image in enumerate(images_with_persons):
        img_path = folder_path / image
        
        # JPEG-Daten direkt lesen und zu ffmpeg pipen
        try:
            with open(str(img_path), 'rb') as img_file:
                process.stdin.write(img_file.read())
            logger.info(f"Frame {i + 1}/{len(images_with_persons)} hinzugefügt")
        except Exception as e:
            logger.info(f"Warnung: Konnte {image} nicht lesen - übersprungen: {e}")
            continue
    
    # ffmpeg Process beenden
    process.stdin.close()
    process.wait()
    
    if process.returncode != 0:
        stderr = process.stderr.read().decode()
        logger.error(f"Fehler bei ffmpeg: {stderr}")
        return
    
    logger.info(f"Video erstellt: {video_path}")
    
    # Video in Zielordner kopieren
    dest_folder = os.getenv("HA_DEST_FOLDER", "/mnt/HA/media/eingang")
    os.makedirs(dest_folder, exist_ok=True)
    
    file_name = video_path.name
    new_path = os.path.join(dest_folder, file_name)
    shutil.copy2(str(video_path), new_path)
    logger.info(f"Video kopiert nach: {new_path}")
    
    # Home Assistant Event senden
    send_home_assistant_event(new_path, ha_endpoint_url)
        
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

