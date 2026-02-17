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
            new_path = shutil.copy(file_path,  os.getenv("HA_DEST_FOLDER", "/mnt/HA/media/eingang"))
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
