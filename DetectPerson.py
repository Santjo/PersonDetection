from ultralytics import YOLO
import cv2
import argparse

def main():
    # Argument-Parser einrichten
    parser = argparse.ArgumentParser(description='Personenerkennung mit YOLOv8')
    parser.add_argument('image_path', type=str, help='Pfad zum Bild, das analysiert werden soll')
    args = parser.parse_args()

    # Model laden (7 MB, lädt beim ersten Mal automatisch herunter)
    model = YOLO('yolo26m.pt')  #
    model.cpu()  # Auf CPU ausführen (kein GPU-Support nötig)

    # Bild laden und analysieren
    results = model(args.image_path, classes=[0])  # Klasse 0 = Person in COCO

    s=results[0].boxes.xyxy.cpu().numpy()  # Bounding-Box-Koordinaten

    # Personen gefunden? (Klasse 0 = Person)
    has_persons = any(int(box.cls) == 0 for result in results for box in result.boxes)
    print(f"Personen vorhanden: {has_persons}")

if __name__ == "__main__":
    main()