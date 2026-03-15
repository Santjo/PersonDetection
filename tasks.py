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
log_format = logging.Formatter('%(asctime)s - %(process)d - %(thread)d - %(taskName)s - %(levelname)s - %(message)s')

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
    
    
    # Alle Bilder sammeln (sortiert)
    all_images = sorted([img.name for img in folder_path.glob("*") 
                        if img.is_file() and img.suffix.lower() in (".jpg", ".jpeg", ".png")])
    
    if not all_images:
        logger.info(f"Keine Bilder in {folder_path} gefunden")
        return
    
    logger.info(f"Gefunden {len(all_images)} Bilder - starte YOLO-Analyse...")
    
    # Filter images with persons
    images_with_persons = filter_images_with_persons(all_images, folder_path)
    if images_with_persons is None:
        return
    
    logger.info(f"Starte Videoerstellung aus den Bildern mit Personen in {folder_path}...")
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
        '-r', '25',
        '-pix_fmt', 'yuv420p',
        '-y',
        str(video_path)
    ]
    
    logger.info(f"Starte ffmpeg: {' '.join(ffmpeg_cmd)}")
    
    # ffmpeg Process starten
    process = subprocess.Popen(ffmpeg_cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE, stdout=subprocess.PIPE)

    # Nur Bilder mit Personen als Frames hinzufügen (JPEG Daten pipen)
    input_data = bytearray()
    for i, image in enumerate(images_with_persons):
        img_path = folder_path / image
        logger.info(f"Verarbeite Bild {i + 1}/{len(images_with_persons)}: {img_path}")
        try:
            with open(str(img_path), 'rb') as img_file:
                input_data += img_file.read()
            logger.info(f"Frame {i + 1}/{len(images_with_persons)} hinzugefügt")
        except Exception as e:
            logger.info(f"Warnung: Konnte {image} nicht lesen - übersprungen: {e}")
            continue
    # ffmpeg Process beenden
    try:
        timeout_seconds = 10 + (len(images_with_persons) * 2)  # Basis + pro Bild
        _, stderr = process.communicate(input=bytes(input_data), timeout=timeout_seconds)
    except subprocess.TimeoutExpired:
        process.kill()
        _, stderr = process.communicate()
        logger.error(f"ffmpeg Timeout nach {timeout_seconds}s – Prozess abgebrochen")
        return

    if process.returncode != 0:
        logger.error(f"Fehler bei ffmpeg: {stderr.decode()}")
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


def filter_images_with_persons(all_images, folder_path):
    """Load YOLO model, filter images that contain persons, and overwrite originals with zoomed version."""
    # YOLO Model laden
    model = YOLO('yolo26m.pt')  
    model.cpu()  # Auf CPU ausführen

    images_with_persons = []
    person_positions = []
    
    for image_name in all_images:
        img_path = folder_path / image_name
        results = model(str(img_path), classes=[0])  # Nur Personen (Klasse 0)
        
        # Personen gefunden?
        has_persons = any(int(box.cls) == 0 for result in results for box in result.boxes)
        
        if has_persons:
            images_with_persons.append(image_name)
            logger.info(f"✓ {image_name} - Personen gefunden")
            for box in results[0].boxes:
                x1, y1, x2, y2 = map(int, box.xyxy[0])  # Bounding-Box-Koordinaten
                w = x2 - x1
                h = y2 - y1
                logger.info(f"  - at: ({x1}, {y1}, {w}, {h})")
                person_positions.append((x1, y1, w, h))
        else:
            logger.debug(f"✗ {image_name} - Keine Personen, übersprungen")
    
    if not images_with_persons:
        logger.info(f"Keine Bilder mit Personen in {folder_path} gefunden")
        return None
    
    logger.info(f"{len(images_with_persons)} Bilder mit Personen in {folder_path} gefunden.")
    
    # Gemeinsames Rechteck über alle gefundenen Personen-Positionen berechnen
    area = get_enclosing_bbox(person_positions)
    
    # Bilder verarbeiten (Ausschneiden, Ratio anpassen, Hochskalieren)
    # Nutzt die zuvor definierte OpenCV-Logik
    full_paths = [folder_path / img for img in images_with_persons]
    processed_images = extract_region_from_images(full_paths, area)
    
    # Die verarbeiteten Bilder unter dem ORIGINAL-Namen speichern (überschreiben)
    for image_name, img_array in zip(images_with_persons, processed_images):
        target_path = folder_path / image_name
        success = cv2.imwrite(str(target_path), img_array)
        
        if success:
            logger.info(f"Datei überschrieben: {image_name}")
        else:
            logger.error(f"Fehler beim Überschreiben von: {image_name}")
        
    return images_with_persons


def extract_region_from_images(image_paths, region_coords):
    """
    Extrahiert eine Region (x, y, w, h) mit OpenCV, passt das Ratio an 
    und skaliert auf Originalgröße zurück.
    """
    extracted_images = []
    x_in, y_in, w_in, h_in = region_coords
    
    # Mittelpunkt der Zielregion berechnen
    center_x = x_in + (w_in / 2)
    center_y = y_in + (h_in / 2)

    for path in image_paths:
        img = cv2.imread(str(path))
        if img is None:
            logger.error(f"Fehler: Bild konnte nicht geladen werden: {str(path)}")
            continue

        orig_h, orig_w = img.shape[:2]
        target_ratio = orig_w / orig_h
        input_ratio = w_in / h_in

        # Ratio-Anpassung: Region vergrößern, um Verzerrung zu vermeiden
        if input_ratio < target_ratio:
            new_w = h_in * target_ratio
            new_h = h_in
        else:
            new_w = w_in
            new_h = w_in / target_ratio

        # Neue Eckpunkte berechnen (Float für Präzision)
        x1 = int(center_x - (new_w / 2))
        y1 = int(center_y - (new_h / 2))
        x2 = int(center_x + (new_w / 2))
        y2 = int(center_y + (new_h / 2))

        # --- Padding-Logik (falls Ausschnitt über Bildrand geht) ---
        pad_top = max(0, -y1)
        pad_bottom = max(0, y2 - orig_h)
        pad_left = max(0, -x1)
        pad_right = max(0, x2 - orig_w)

        if pad_top > 0 or pad_bottom > 0 or pad_left > 0 or pad_right > 0:
            # Bild temporär erweitern (schwarzer Rand)
            img_padded = cv2.copyMakeBorder(
                img, pad_top, pad_bottom, pad_left, pad_right, 
                cv2.BORDER_CONSTANT, value=[0, 0, 0]
            )
            # Koordinaten für das gepaddete Bild anpassen
            crop = img_padded[y1+pad_top : y2+pad_top, x1+pad_left : x2+pad_left]
        else:
            # Normaler Crop innerhalb der Grenzen
            crop = img[y1:y2, x1:x2]

        # Auf Originalgröße hochskalieren
        resized = cv2.resize(crop, (orig_w, orig_h), interpolation=cv2.INTER_LANCZOS4)
        
        extracted_images.append(resized)

    return extracted_images

def get_enclosing_bbox(rects):
    """
    Berechnet das kleinste gemeinsame Rechteck, das alle übergebenen Rechtecke umschließt.
    
    :param rects: Liste von Tuplen/Listen im Format (x, y, w, h)
    :return: Tuple (x, y, w, h) des übergeordneten Rechtecks
    """
    if not rects:
        return None

    # Initialisierung mit extremen Werten
    min_x = float('inf')
    min_y = float('inf')
    max_x = float('-inf')
    max_y = float('-inf')

    for (x, y, w, h) in rects:
        # Linke obere Ecke vergleichen
        min_x = min(min_x, x)
        min_y = min(min_y, y)
        
        # Rechte untere Ecke berechnen und vergleichen
        max_x = max(max_x, x + w)
        max_y = max(max_y, y + h)

    # Zurückrechnen in (x, y, w, h)
    enclosing_w = max_x - min_x
    enclosing_h = max_y - min_y

    return (int(min_x), int(min_y), int(enclosing_w), int(enclosing_h))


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

