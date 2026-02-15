from flask import Flask, jsonify, request
from werkzeug.utils import secure_filename
import os


app = Flask(__name__)

# Sample data (in-memory)
items = []
UPLOAD_FOLDER = './uploads'
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

@app.route('/upload', methods=['POST'])
def upload_file():
    # Prüfen, ob die Datei im Request enthalten ist
    if 'file' not in request.files:
        return {"error": "Keine Datei Teil der Anfrage"}, 400
    
    file = request.files['file']
    
    if file.filename == '':
        return {"error": "Keine Datei ausgewählt"}, 400

    # Datei sicher speichern
    filename = secure_filename(file.filename)
    filepath = os.path.join(UPLOAD_FOLDER, filename)
    file.save(filepath)

    # --- HIER VERARBEITUNG STARTEN ---
    # Beispiel: Dateigröße messen
    file_size = os.path.getsize(filepath)
    
    return {
        "message": f"Datei {filename} erfolgreich empfangen",
        "size_bytes": file_size
    }, 201

# GET: Fetch all items
@app.route('/items', methods=['GET'])
def get_items():
    return jsonify(items)

# POST: Add a new item
@app.route('/items', methods=['POST'])
def add_item():
    new_data = request.get_json()
    items.append(new_data)
    return jsonify(new_data), 201

if __name__ == '__main__':
    app.run(debug=False, host="0.0.0.0", port=8080)