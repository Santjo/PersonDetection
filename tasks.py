import time
import requests
from ultralytics import YOLO
import cv2
import os
import shutil


def analyze_and_callback(file_path, ha_endpoint_url):
    print(f"Starte Analyse für: {file_path}...")
    
    # Model laden (7 MB, lädt beim ersten Mal automatisch herunter)
    model = YOLO('yolo26m.pt')  
    model.cpu()  # Auf CPU ausführen (kein GPU-Support nötig)

    # Bild laden und analysieren
    results = model(file_path, classes=[0])  # Nur Personen (Klasse 0) erkennen
    # Personen gefunden?
    has_persons = any(int(box.cls) == 0 for result in results for box in result.boxes)
    print(f"Personen vorhanden: {has_persons}")

    # 2. Den Client informieren (Der asynchrone Callback)
    try:
        # test_url = "http://localhost:8080/items"  # <-- Hier die URL des Upload-Endpoints eintragen
        # response = requests.post(test_url, json={"result": has_persons, "file": file_path}, timeout=5)
        # print(f"Callback gesendet an {test_url}, Status: {response.status_code}")

        if has_persons:
            for box in results[0].boxes:
                if int(box.cls) == 0:  # Nur Personen (Klasse 0)
                    x1, y1, x2, y2 = map(int, box.xyxy[0])  # Bounding-Box-Koordinaten
                    enlarged_region = enlarge_region(file_path, (x1, y1, x2, y2), scale_factor=1.75, expand_percent=50)            
                    file_name = os.path.basename(file_path)
                    new_path = os.path.join(os.getenv("HA_DEST_FOLDER", "/mnt/HA/media/eingang"), file_name)
                    cv2.imwrite(new_path, enlarged_region)                             
                    send_home_assistant_event(new_path, ha_endpoint_url)
        
    except Exception as e:
        print(f"Callback fehlgeschlagen: {e}")


def send_home_assistant_event(file_path, ha_end_point):

    if not os.path.exists(file_path):
        print(f"Datei nicht gefunden: {file_path}")
        return
    
    ha_token = os.getenv('HA_TOKEN')
    if ha_token is None:
        print("Fehler: Home Assistant Token nicht gesetzt. Bitte die Umgebungsvariable 'HA_TOKEN' setzen.")
        return
    
    headers = {
            'Authorization': f'Bearer {ha_token}',
            'Content-Type': 'application/json',
        }

    json_data = {"img": file_path}

    response = requests.post(ha_end_point, headers=headers, json=json_data)
    print(f"Event 'person_am_eingang' am HA gesendet, Status: {response.status_code}")

def enlarge_region(image_path, region_coords, scale_factor, expand_percent=20):
    """OpenCV Version"""
    img = cv2.imread(image_path)
    h, w = img.shape[:2]
    
    # Original Seitenverhältnis
    original_ratio = w / h
    
    # Region aus Original
    left, top, right, bottom = region_coords
    region_w = right - left
    region_h = bottom - top
    
    # Schritt 1: Region um expand_percent erweitern
    expand_factor = 1 + (expand_percent / 100)
    expanded_w = int(region_w * expand_factor)
    expanded_h = int(region_h * expand_factor)
    
    left = left - (expanded_w - region_w) // 2
    top = top - (expanded_h - region_h) // 2
    right = left + expanded_w
    bottom = top + expanded_h
    
    print(f"Schritt 1 - Region um {expand_percent}% erweitert: ({left}, {top}, {right}, {bottom})")
    
    # Schritt 2: Auf originales Seitenverhältnis anpassen
    region_w = right - left
    region_h = bottom - top
    region_ratio = region_w / region_h
    
    if region_ratio > original_ratio:
        new_h = int(region_w / original_ratio)
        top = top - (new_h - region_h) // 2
        bottom = top + new_h
    else:
        new_w = int(region_h * original_ratio)
        left = left - (new_w - region_w) // 2
        right = left + new_w
    
    # Im Bild begrenzen
    left = max(0, left)
    top = max(0, top)
    right = min(w, right)
    bottom = min(h, bottom)
    
    print(f"Schritt 2 - Auf Ratio angepasst: ({left}, {top}, {right}, {bottom})")
    
    # Region ausschneiden
    final_region = img[top:bottom, left:right]
    
    # Schritt 3: Vergrößern
    new_w = int((right - left) * scale_factor)
    new_h = int((bottom - top) * scale_factor)
    
    enlarged = cv2.resize(final_region, (new_w, new_h), interpolation=cv2.INTER_LANCZOS4)
    
    print(f"Schritt 3 - Vergrößert auf: {new_w}x{new_h}")
    
    return enlarged
