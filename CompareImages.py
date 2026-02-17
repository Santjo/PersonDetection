import cv2
import numpy as np
import argparse

class ImageComparator:
    def __init__(self, bins=(8, 8, 8)):
        """
        :param bins: Anzahl der "Körbe" pro Kanal (H, S, V). 
                     Ein kleinerer Wert macht den Vergleich robuster gegenüber Rauschen.
        """
        self.bins = bins

    def _calculate_histogram(self, image_path):
        # Bild laden
        image = cv2.imread(image_path)
        if image is None:
            raise ValueError(f"Bild konnte nicht geladen werden: {image_path}")

        # In den HSV-Farbraum konvertieren (besser für Farbvergleiche)
        hsv_image = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)

        # Histogramm berechnen
        hist = cv2.calcHist([hsv_image], [0, 1, 2], None, self.bins, [0, 180, 0, 256, 0, 256])

        # Normalisieren, damit die Bildgröße keine Rolle spielt
        hist = cv2.normalize(hist, hist).flatten()
        return hist

    def compare(self, img_path_1, img_path_2):
        """
        Vergleicht zwei Bilder mittels Kosinus-Ähnlichkeit.
        Ergebnis: 1.0 = identisch, 0.0 = völlig verschieden.
        """
        hist1 = self._calculate_histogram(img_path_1)
        hist2 = self._calculate_histogram(img_path_2)

        # Kosinus-Ähnlichkeit berechnen
        # Formel: (A · B) / (||A|| * ||B||)
        dot_product = np.dot(hist1, hist2)
        norm_a = np.linalg.norm(hist1)
        norm_b = np.linalg.norm(hist2)

        return dot_product / (norm_a * norm_b)
        
if __name__ == "__main__":
      # Argument-Parser einrichten
    parser = argparse.ArgumentParser(description='Personenerkennung mit YOLOv8')
    parser.add_argument('image_path1', type=str, help='Pfad zum ersten Bild, das analysiert werden soll')
    parser.add_argument('image_path2', type=str, help='Pfad zum zweiten Bild, das analysiert werden soll')
    args = parser.parse_args()
     
    comparator = ImageComparator()
    try:
        score = comparator.compare(args.image_path1, args.image_path2)
        print(f"Ähnlichkeit: {score:.4f} ({(score * 100):.2f}%)")
    except Exception as e:
        print(f"Fehler: {e}")
