import cv2
import numpy as np
from skimage.metrics import structural_similarity as ssim
import argparse

class ImageComparator:
    def __init__(self, resize_dim=(300, 300)):
        # Für SSIM müssen Bilder dieselbe Größe haben
        self.resize_dim = resize_dim

    def _preprocess(self, img_input):
        """
        Preprocesses an image from either a file path or a numpy array.
        
        Args:
            img_input: Either a string (file path) or numpy array (image object)
        
        Returns:
            Resized image as numpy array
        """
        # Check if input is a file path (string) or image array (numpy)
        if isinstance(img_input, str):
            img = cv2.imread(img_input)
            if img is None:
                raise ValueError(f"Bild nicht gefunden: {img_input}")
        elif isinstance(img_input, np.ndarray):
            img = img_input.copy()
        else:
            raise TypeError(f"Input muss ein Dateipfad (str) oder Image-Array (numpy.ndarray) sein, erhielt: {type(img_input)}")
        
        # Größe vereinheitlichen
        img = cv2.resize(img, self.resize_dim)
        return img

    def get_histogram_similarity(self, img1, img2):
        """Vergleicht die Farbverteilung (HSV)."""
        scores = []
        hsv1 = cv2.cvtColor(img1, cv2.COLOR_BGR2HSV)
        hsv2 = cv2.cvtColor(img2, cv2.COLOR_BGR2HSV)
        
        for i in range(3): # Kanäle H, S, V
            hist1 = cv2.calcHist([hsv1], [i], None, [256], [0, 256])
            hist2 = cv2.calcHist([hsv2], [i], None, [256], [0, 256])
            # OpenCVs Correlation: 1.0 ist perfekt
            score = cv2.compareHist(hist1, hist2, cv2.HISTCMP_CORREL)
            scores.append(score)
        
        return np.mean(scores)

    def get_structural_similarity(self, img1, img2):
        """Vergleicht Texturen und Kanten (Graustufen)."""
        gray1 = cv2.cvtColor(img1, cv2.COLOR_BGR2GRAY)
        gray2 = cv2.cvtColor(img2, cv2.COLOR_BGR2GRAY)
        
        # win_size: Fenstergröße für den Vergleich (ungerade Zahl)
        score, _ = ssim(gray1, gray2, full=True)
        return score

    def compare(self, path1, path2):
        img1 = self._preprocess(path1)
        img2 = self._preprocess(path2)
        
        h_score = self.get_histogram_similarity(img1, img2)
        s_score = self.get_structural_similarity(img1, img2)
        
        # Kombinierter Score (Gewichtung 30/70 für Struktur)
        combined = (h_score * 0.3) + (s_score * 0.7)
        
        return {
            "histogram": round(h_score, 4),
            "structural": round(s_score, 4),
            "combined": round(combined, 4)
        }


        
if __name__ == "__main__":
      # Argument-Parser einrichten
    parser = argparse.ArgumentParser(description='Personenerkennung mit YOLOv8')
    parser.add_argument('image_path1', type=str, help='Pfad zum ersten Bild, das analysiert werden soll')
    parser.add_argument('image_path2', type=str, help='Pfad zum zweiten Bild, das analysiert werden soll')
    args = parser.parse_args()
     
    comparator = ImageComparator()
    try:
        score = comparator.compare(args.image_path1, args.image_path2)
        print(f"{args.image_path1}\t{args.image_path2}\t{(score['combined'] * 100):.2f}%\t{(score['histogram'] * 100):.2f}%\t{(score['structural'] * 100):.2f}%")
    except Exception as e:
        print(f"Fehler: {e}")
