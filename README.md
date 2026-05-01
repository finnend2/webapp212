# FaceCheck CL 🔍

Sistema de reconocimiento facial para búsqueda de personas por RUT/Nombre, similar a facecheck.id.

## Stack

- **Backend**: Flask (Python)
- **Motor facial**: `face_recognition` (dlib, 100% offline/local)
- **BD**: SQLite (RUT, Nombre, Apellido, Categoría, Encoding facial)
- **Frontend**: HTML/CSS/JS — UI estilo terminal hacker

---

## Instalación en Ubuntu VPS

### 1. Dependencias del sistema
```bash
sudo apt update
sudo apt install -y python3-pip python3-venv cmake build-essential libboost-all-dev
```

### 2. Entorno virtual
```bash
cd facecheck-cl
python3 -m venv venv
source venv/bin/activate
```

### 3. Instalar paquetes Python
```bash
pip install flask numpy
# Motor facial (tarda ~5 min compilando dlib):
pip install face_recognition
```

### 4. Ejecutar
```bash
python app.py
```
Abre: http://localhost:5000

---

## Uso

### Buscar
1. Ve a http://localhost:5000
2. Sube una foto con un rostro
3. El sistema compara contra toda la BD y muestra matches con % similitud

### Agregar personas
1. Ve a http://localhost:5000/admin
2. Ingresa RUT, Nombre, Apellido, Categoría
3. Sube foto (JPG/PNG) — el sistema genera el encoding automáticamente

---

## Modo Demo

Si `face_recognition` no está instalado, el sistema corre en **modo demo** con resultados ficticios para probar la UI.

---

## Producción con Nginx + Gunicorn

```bash
pip install gunicorn
gunicorn -w 2 -b 0.0.0.0:5000 app:app
```

```nginx
location / {
    proxy_pass http://127.0.0.1:5000;
    proxy_set_header Host $host;
    client_max_body_size 16M;
}
```

---

## Categorías

| Categoría | Uso |
|-----------|-----|
| `general` | Persona registrada normal |
| `vip` | Acceso especial |
| `restringido` | Alerta — acceso denegado |

---

## Privacidad

Todos los datos se procesan localmente. Ninguna imagen o dato es enviado a terceros.
Compatible con Ley 19.628 (Chile) y la nueva Ley de Protección de Datos Personales.
