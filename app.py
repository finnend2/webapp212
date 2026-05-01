import os
import json
import uuid
import base64
import sqlite3
import numpy as np
from flask import Flask, request, jsonify, render_template, send_from_directory
from werkzeug.utils import secure_filename
from datetime import datetime
import io

app = Flask(__name__)
app.config['UPLOAD_FOLDER'] = 'uploads'
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB
app.secret_key = 'facecheck-cl-secret-2025'

DB_PATH = 'database/personas.db'

# ─── Database ────────────────────────────────────────────────────────────────

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    os.makedirs('database', exist_ok=True)
    os.makedirs('uploads', exist_ok=True)
    conn = get_db()
    conn.execute('''
        CREATE TABLE IF NOT EXISTS personas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            rut TEXT UNIQUE NOT NULL,
            nombre TEXT NOT NULL,
            apellido TEXT NOT NULL,
            foto_path TEXT,
            encoding BLOB,
            categoria TEXT DEFAULT 'general',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    conn.execute('''
        CREATE TABLE IF NOT EXISTS busquedas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            imagen_path TEXT,
            matches_json TEXT,
            timestamp TEXT DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    conn.commit()
    conn.close()

# ─── Face Recognition (lazy import) ──────────────────────────────────────────

def get_face_recognition():
    try:
        import face_recognition
        return face_recognition
    except ImportError:
        return None

def encode_face(image_path):
    fr = get_face_recognition()
    if fr is None:
        return None
    try:
        img = fr.load_image_file(image_path)
        encodings = fr.face_encodings(img)
        if encodings:
            return encodings[0].tobytes()
        return None
    except Exception as e:
        print(f"Error encoding: {e}")
        return None

def search_faces(query_path, tolerance=0.55):
    fr = get_face_recognition()
    if fr is None:
        return []

    try:
        query_img = fr.load_image_file(query_path)
        query_encodings = fr.face_encodings(query_img)
        if not query_encodings:
            return []
        query_enc = query_encodings[0]
    except Exception as e:
        print(f"Error loading query: {e}")
        return []

    conn = get_db()
    rows = conn.execute('SELECT * FROM personas WHERE encoding IS NOT NULL').fetchall()
    conn.close()

    results = []
    for row in rows:
        stored_enc = np.frombuffer(row['encoding'], dtype=np.float64)
        distance = fr.face_distance([stored_enc], query_enc)[0]
        similarity = max(0, (1 - distance) * 100)
        if distance <= tolerance:
            results.append({
                'rut': row['rut'],
                'nombre': row['nombre'],
                'apellido': row['apellido'],
                'categoria': row['categoria'],
                'similarity': round(float(similarity), 1),
                'foto_path': row['foto_path'],
                'distance': round(float(distance), 4)
            })

    results.sort(key=lambda x: x['similarity'], reverse=True)
    return results[:10]

# ─── Routes ──────────────────────────────────────────────────────────────────

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/admin')
def admin():
    return render_template('admin.html')

@app.route('/api/search', methods=['POST'])
def api_search():
    if 'image' not in request.files:
        return jsonify({'error': 'No image provided'}), 400

    file = request.files['image']
    if file.filename == '':
        return jsonify({'error': 'Empty filename'}), 400

    allowed = {'jpg', 'jpeg', 'png', 'webp'}
    ext = file.filename.rsplit('.', 1)[-1].lower()
    if ext not in allowed:
        return jsonify({'error': 'Invalid file type'}), 400

    filename = f"{uuid.uuid4().hex}.{ext}"
    filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
    file.save(filepath)

    fr = get_face_recognition()
    if fr is None:
        # Demo mode - return mock results
        matches = get_demo_matches()
    else:
        matches = search_faces(filepath)

    # Save search log
    conn = get_db()
    conn.execute(
        'INSERT INTO busquedas (imagen_path, matches_json) VALUES (?, ?)',
        (filename, json.dumps(matches))
    )
    conn.commit()
    conn.close()

    # Encode query image for display
    with open(filepath, 'rb') as f:
        img_b64 = base64.b64encode(f.read()).decode()

    return jsonify({
        'success': True,
        'query_image': f'data:image/{ext};base64,{img_b64}',
        'matches': matches,
        'total': len(matches),
        'engine': 'face_recognition' if fr else 'demo'
    })

@app.route('/api/personas', methods=['GET'])
def api_get_personas():
    conn = get_db()
    rows = conn.execute('SELECT id, rut, nombre, apellido, categoria, foto_path, created_at FROM personas').fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])

@app.route('/api/personas', methods=['POST'])
def api_add_persona():
    nombre = request.form.get('nombre', '').strip()
    apellido = request.form.get('apellido', '').strip()
    rut = request.form.get('rut', '').strip()
    categoria = request.form.get('categoria', 'general').strip()

    if not all([nombre, apellido, rut]):
        return jsonify({'error': 'Nombre, apellido y RUT son requeridos'}), 400

    foto_path = None
    encoding = None

    if 'foto' in request.files and request.files['foto'].filename:
        foto = request.files['foto']
        ext = foto.filename.rsplit('.', 1)[-1].lower()
        fname = f"persona_{uuid.uuid4().hex}.{ext}"
        fpath = os.path.join(app.config['UPLOAD_FOLDER'], fname)
        foto.save(fpath)
        foto_path = fname
        encoding = encode_face(fpath)

    try:
        conn = get_db()
        conn.execute(
            'INSERT INTO personas (rut, nombre, apellido, foto_path, encoding, categoria) VALUES (?, ?, ?, ?, ?, ?)',
            (rut, nombre, apellido, foto_path, encoding, categoria)
        )
        conn.commit()
        conn.close()
        return jsonify({'success': True, 'encoded': encoding is not None})
    except sqlite3.IntegrityError:
        return jsonify({'error': 'RUT ya existe en la base de datos'}), 409

@app.route('/api/personas/<int:pid>', methods=['DELETE'])
def api_delete_persona(pid):
    conn = get_db()
    conn.execute('DELETE FROM personas WHERE id = ?', (pid,))
    conn.commit()
    conn.close()
    return jsonify({'success': True})

@app.route('/api/stats', methods=['GET'])
def api_stats():
    conn = get_db()
    total = conn.execute('SELECT COUNT(*) FROM personas').fetchone()[0]
    encoded = conn.execute('SELECT COUNT(*) FROM personas WHERE encoding IS NOT NULL').fetchone()[0]
    searches = conn.execute('SELECT COUNT(*) FROM busquedas').fetchone()[0]
    conn.close()
    return jsonify({
        'total_personas': total,
        'con_encoding': encoded,
        'busquedas_realizadas': searches,
        'engine': 'face_recognition' if get_face_recognition() else 'demo'
    })

@app.route('/uploads/<filename>')
def uploaded_file(filename):
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)

def get_demo_matches():
    """Demo results when face_recognition not installed"""
    return [
        {'rut': '12.345.678-9', 'nombre': 'Carlos', 'apellido': 'Ramírez González', 'categoria': 'general', 'similarity': 94.2, 'foto_path': None, 'distance': 0.058},
        {'rut': '9.876.543-2', 'nombre': 'Ana', 'apellido': 'Muñoz Soto', 'categoria': 'vip', 'similarity': 78.5, 'foto_path': None, 'distance': 0.215},
        {'rut': '15.432.109-K', 'nombre': 'Pedro', 'apellido': 'Vargas Leal', 'categoria': 'general', 'similarity': 61.3, 'foto_path': None, 'distance': 0.387},
    ]

# ─── Seed demo data ───────────────────────────────────────────────────────────

def seed_demo():
    conn = get_db()
    count = conn.execute('SELECT COUNT(*) FROM personas').fetchone()[0]
    if count == 0:
        demo_people = [
            ('12.345.678-9', 'Carlos', 'Ramírez González', 'general'),
            ('9.876.543-2', 'Ana', 'Muñoz Soto', 'vip'),
            ('15.432.109-K', 'Pedro', 'Vargas Leal', 'general'),
            ('7.654.321-3', 'María', 'López Fuentes', 'restringido'),
            ('18.901.234-5', 'Jorge', 'Castillo Pino', 'general'),
        ]
        for rut, nombre, apellido, cat in demo_people:
            conn.execute(
                'INSERT OR IGNORE INTO personas (rut, nombre, apellido, categoria) VALUES (?, ?, ?, ?)',
                (rut, nombre, apellido, cat)
            )
        conn.commit()
    conn.close()

if __name__ == '__main__':
    init_db()
    seed_demo()
    print("🚀 FaceCheck CL corriendo en http://localhost:5000")
    app.run(debug=True, port=5000)
