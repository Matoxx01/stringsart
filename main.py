from fastapi import FastAPI, File, UploadFile, Form, HTTPException
from fastapi.responses import HTMLResponse, FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi import Request
import numpy as np
from PIL import Image, ImageDraw
from email.mime.text import MIMEText
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from dotenv import load_dotenv
import math, time, io, base64, json, os, smtplib, subprocess, asyncio
from numba import jit, prange
import concurrent.futures
from functools import lru_cache
from typing import Optional
import create_points as cp
from email.mime.multipart import MIMEMultipart
from email.mime.image import MIMEImage
from datetime import datetime, timedelta, time as dt_time
try:
    from zoneinfo import ZoneInfo
except Exception:
    ZoneInfo = None
import hashlib
from pydantic import BaseModel
# lock para evitar condiciones de carrera al escribir images.json
images_lock = asyncio.Lock()
IMAGES_JSON_PATH = "images.json"


app = FastAPI(
    title="String Art Generator",    
    docs_url=None,
    redoc_url=None,
    openapi_url=None)

# Cargar variables de entorno
load_dotenv()
TO = os.getenv("TO")
SMTP_USER = os.getenv("SMTP_USER")
SMTP_PASS = os.getenv("SMTP_PASS")
SMTP_SERVER = os.getenv("SMTP_SERVER", "smtp.gmail.com")
SMTP_PORT = int(os.getenv("SMTP_PORT", 587))

# Habilitar CORS (para que el HTML pueda hacer fetch)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # puedes restringir a tu dominio si quieres
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Montar archivos estáticos
app.mount("/static", StaticFiles(directory="static"), name="static")
app.mount("/assets", StaticFiles(directory="assets"), name="assets")
templates = Jinja2Templates(directory="templates")

# ---------- Helpers para images.json ----------
def _load_images_json():
    if not os.path.exists(IMAGES_JSON_PATH):
        return []
    try:
        with open(IMAGES_JSON_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return []

def _save_images_json(data):
    # escritura atómica simple
    tmp = IMAGES_JSON_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, IMAGES_JSON_PATH)

async def register_image_record(data_uri: str, raw_bytes: bytes):
    """
    Guarda en images.json {hash, image (data-uri), first_seen}
    No duplica registros: compara por hash (MD5 de raw_bytes).
    """
    img_hash = hashlib.md5(raw_bytes).hexdigest()
    async with images_lock:
        images = _load_images_json()
        # evitar duplicados
        if any(item.get("hash") == img_hash for item in images):
            return {"added": False, "hash": img_hash}
        record = {
            "hash": img_hash,
            "image": data_uri,           # data:image/png;base64,xxxx
            "first_seen": datetime.utcnow().isoformat() + "Z"
        }
        images.append(record)
        _save_images_json(images)
        return {"added": True, "hash": img_hash}

# ------------------------------------------------------

async def send_weekly_report():
    """
    Construye el HTML a partir de templates/mail.html y envía el correo HTML
    con las imágenes adjuntadas inline (CID). Luego vacía images.json.
    """
    if not TO or not SMTP_USER or not SMTP_PASS:
        print("No se enviará reporte semanal: faltan variables de entorno.")
        return

    # Cargar imágenes registradas
    images = _load_images_json()
    if not images:
        print("No hay imágenes registradas esta semana. No se enviará correo.")
        return

    # Renderizar plantilla Jinja2 — la plantilla usará src="cid:{{ img.hash }}"
    try:
        template = templates.env.get_template("mail.html")
        html_body = template.render({
            "images": images,
            "count": len(images),
            "generated_at": datetime.utcnow().isoformat() + "Z"
        })
    except Exception as e:
        print("Error renderizando plantilla mail.html:", e)
        html_body = "<p>Reporte semanal generado pero hubo un error al renderizar la plantilla.</p>"

    # Construir mensaje multipart/related (HTML + imágenes inline)
    msg_root = MIMEMultipart("related")
    subject = f"📸 Registro semanal de imágenes ({len(images)})"
    msg_root["Subject"] = subject
    msg_root["From"] = SMTP_USER
    msg_root["To"] = TO

    # multipart/alternative dentro de related para texto y html
    from email.mime.text import MIMEText as _MIMEText
    msg_alternative = MIMEMultipart("alternative")
    msg_root.attach(msg_alternative)

    # Texto plano fallback
    text_fallback = "Resumen semanal de imágenes. Si no ve el HTML, use un cliente que soporte HTML."
    msg_alternative.attach(_MIMEText(text_fallback, "plain", "utf-8"))
    msg_alternative.attach(_MIMEText(html_body, "html", "utf-8"))

    # Adjuntar cada imagen como MIMEImage con Content-ID = <hash>
    attached_any = False
    for img in images:
        data_uri = img.get("image", "")
        # extraer base64
        try:
            b64part = data_uri.split(",", 1)[1]
            raw = base64.b64decode(b64part)
        except Exception as e:
            print("Warning: no se pudo decodificar imagen:", e)
            continue

        # detectar tipo con Pillow (más robusto que imghdr)
        try:
            pil_img = Image.open(io.BytesIO(raw))
            img_format = pil_img.format  # e.g. 'PNG', 'JPEG'
            subtype = img_format.lower() if img_format else "png"
        except Exception:
            subtype = "png"

        try:
            mime_img = MIMEImage(raw, _subtype=subtype)
            # Content-ID para usar en el HTML: cid:hash
            cid = img.get("hash") or hashlib.md5(raw).hexdigest()
            mime_img.add_header("Content-ID", f"<{cid}>")
            mime_img.add_header("Content-Disposition", "inline", filename=f"{cid}.{subtype}")
            msg_root.attach(mime_img)
            attached_any = True
        except Exception as e:
            print("Warning: no se pudo adjuntar imagen:", e)
            continue

    # Envío SMTP
    try:
        with smtplib.SMTP(SMTP_SERVER, SMTP_PORT) as server:
            # si el servidor es local de debug (puerto 1025) quizás no soporte starttls/login
            if not (SMTP_SERVER in ("localhost", "127.0.0.1") and SMTP_PORT in (1025,)):
                server.starttls()
                server.login(SMTP_USER, SMTP_PASS)
            server.sendmail(SMTP_USER, [TO], msg_root.as_string())
        print("Reporte semanal enviado correctamente.")
        # Vaciar images.json después de enviar para no reenviar las mismas imágenes
        async with images_lock:
            _save_images_json([])
    except Exception as e:
        print("Error al enviar reporte semanal:", e)

async def schedule_weekly_report():
    """
    Programa el envío para el próximo miércoles 00:00 (zona America/Santiago si está disponible).
    Luego se repite cada semana.
    """
    tz = None
    try:
        tz = ZoneInfo("America/Santiago") if ZoneInfo is not None else None
    except Exception:
        tz = None

    while True:
        now = datetime.now(tz) if tz else datetime.utcnow()
        # En Python: Monday=0 ... Sunday=6. Wednesday = 2
        target_weekday = 2
        days_ahead = (target_weekday - now.weekday() + 7) % 7
        target_date = (now + timedelta(days=days_ahead)).date()
        # objetivo: target_date a las 00:00 en tz
        if tz:
            target = datetime.combine(target_date, dt_time.min).replace(tzinfo=tz)
        else:
            target = datetime.combine(target_date, dt_time.min)

        # Si ya pasó el target de hoy, programar la próxima semana
        if target <= now:
            target = target + timedelta(days=7)

        sleep_seconds = (target - now).total_seconds()
        print(f"schedule_weekly_report: durmiendo {sleep_seconds} s hasta {target.isoformat()}")
        await asyncio.sleep(sleep_seconds)

        # En el momento exacto: enviar reporte
        try:
            await send_weekly_report()
        except Exception as e:
            print("Error en envío semanal:", e)
        # pequeño sleep para evitar reentradas inmediatas
        await asyncio.sleep(1)

def generate_circle_template(pins=240, point_size=20, image_size=60, circle_size=53, outer_circle=56, line_width=20):
    """Generate circle template for printing"""
    dpi = 300
    cm_to_inch = 1 / 2.54
    
    # Image dimensions in pixels
    width_px = int(image_size * cm_to_inch * dpi)
    height_px = int(image_size * cm_to_inch * dpi)
    
    circle_radius_px = (circle_size / 2) * cm_to_inch * dpi
    outer_radius_px = (outer_circle / 2) * cm_to_inch * dpi
    
    # Center of the image
    center_x = width_px // 2
    center_y = height_px // 2
    
    # Create white image
    img = Image.new("RGB", (width_px, height_px), "white")
    draw = ImageDraw.Draw(img)
    
    # Draw outer circle
    bbox_outer = [
        center_x - outer_radius_px,
        center_y - outer_radius_px,
        center_x + outer_radius_px,
        center_y + outer_radius_px,
    ]
    draw.ellipse(bbox_outer, outline="black", width=line_width)
    
    # Draw points uniformly distributed
    for i in range(pins):
        angle = (2 * math.pi / pins) * i
        x = center_x + circle_radius_px * math.cos(angle)
        y = center_y + circle_radius_px * math.sin(angle)
        draw.ellipse((x - point_size, y - point_size, x + point_size, y + point_size), fill="black")
    
    return img

@app.get("/", response_class=HTMLResponse)
async def read_root(request: Request):
    timestamp = int(time.time())
    return templates.TemplateResponse("index.html", {"request": request, "timestamp": timestamp})


@app.post("/process_image")
async def process_image(
    image: UploadFile = File(...),
    pins: int = Form(240),
    min_distance: int = Form(30),
    max_lines: int = Form(4000),
    line_weight: int = Form(30)
):
    """Process uploaded image and return string art sequence"""
    try:
        # Validate file type
        if not image.content_type.startswith('image/'):
            raise HTTPException(status_code=400, detail="File must be an image")
        
        # Read image bytes
        image_bytes = await image.read()
        
        # Generate sequence
        # Guardar la imagen subida en la ruta que espera create_points.py
        temp_path = "./image.jpg"
        with open(temp_path, "wb") as f:
            f.write(image_bytes)

        # Ajustar parámetros del módulo create_points
        cp.PINS = pins
        cp.MIN_DISTANCE = min_distance
        cp.MAX_LINES = max_lines
        cp.LINE_WEIGHT = line_weight

        try:
            # Llamar al main() de create_points para generar la secuencia
            sequence = cp.main()
        finally:
            # Intentar borrar el archivo temporal para que no quede almacenado
            try:
                if os.path.exists(temp_path):
                    os.remove(temp_path)
            except Exception:
                pass
        
        # Convert image to base64 for preview
        img = Image.open(io.BytesIO(image_bytes))
        if img.mode != 'RGB':
            img = img.convert('RGB')
        
        # Resize for preview
        img.thumbnail((400, 400), Image.Resampling.LANCZOS)
        
        buffer = io.BytesIO()
        img.save(buffer, format='PNG')

        img_base64 = base64.b64encode(buffer.getvalue()).decode()
        data_uri = f"data:image/png;base64,{img_base64}"

        try:
            await register_image_record(data_uri, buffer.getvalue())
        except Exception as e:
            print("Warning: no se pudo registrar imagen:", e)

        return JSONResponse({
            "success": True,
            "sequence": sequence,
            "image_preview": data_uri,
            "total_lines": len(sequence) - 1
        })
    
    except Exception as e:
        return JSONResponse({
            "success": False,
            "error": str(e)
        }, status_code=500)

@app.post("/generate_template")
async def generate_template(
    pins: int = Form(240),
    point_size: int = Form(20),
    image_size: int = Form(60),
    circle_size: int = Form(53),
    outer_circle: int = Form(56),
    line_width: int = Form(20),
    filename: str = Form("template")
):
    """Generate circle template for printing"""
    try:
        img = generate_circle_template(
            pins, point_size, image_size, circle_size, outer_circle, line_width
        )
        
        # Save to temporary file
        temp_filename = f"{filename}.png"
        img.save(temp_filename, dpi=(300, 300))
        
        # Convert to base64 for preview
        buffer = io.BytesIO()
        # Create smaller version for preview
        preview_img = img.copy()
        preview_img.thumbnail((400, 400), Image.Resampling.LANCZOS)
        preview_img.save(buffer, format='PNG')
        img_base64 = base64.b64encode(buffer.getvalue()).decode()
        
        return JSONResponse({
            "success": True,
            "template_preview": f"data:image/png;base64,{img_base64}",
            "download_url": f"/download_template/{temp_filename}",
            "filename": temp_filename
        })
    
    except Exception as e:
        return JSONResponse({
            "success": False,
            "error": str(e)
        }, status_code=500)

@app.get("/download_template/{filename}")
async def download_template(filename: str):
    """Download generated template"""
    if os.path.exists(filename):
        return FileResponse(
            filename, 
            media_type='image/png',
            filename=filename
        )
    else:
        raise HTTPException(status_code=404, detail="File not found")
    
# ---------- Endpoint de mail ----------
# Modelo de datos
class Feedback(BaseModel):
    name: str
    email: str
    comment: str

@app.post("/send-feedback")
def send_feedback(feedback: Feedback):
    if not TO or not SMTP_USER or not SMTP_PASS:
        raise HTTPException(status_code=500, detail="Faltan variables de entorno")

    subject = "📝 Nuevo Formulario de Satisfacción"
    body = f"""
    Nuevo comentario recibido:

    👤 Nombre: {feedback.name}
    📧 Correo: {feedback.email}

    💬 Comentario:
    {feedback.comment}
    """

    msg = MIMEText(body, "plain", "utf-8")
    msg["Subject"] = subject
    msg["From"] = SMTP_USER
    msg["To"] = TO

    try:
        with smtplib.SMTP(SMTP_SERVER, SMTP_PORT) as server:
            server.starttls()
            server.login(SMTP_USER, SMTP_PASS)
            server.sendmail(SMTP_USER, TO, msg.as_string())

        return {"success": "Formulario enviado correctamente"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error al enviar: {str(e)}")

@app.get("/ads.txt")
async def ads():
    return FileResponse("ads.txt")

class ImageRegisterRequest(BaseModel):
    image_data: str  # data:image/png;base64,...  (o base64 sin prefijo)
    # opcional: si quieres pasar raw bytes hash, pero no es obligatorio
    hash: Optional[str] = None

@app.post("/register_image")
async def register_image_endpoint(payload: ImageRegisterRequest):
    """
    Guarda la imagen (no repetida) en images.json.
    """
    try:
        data_uri = payload.image_data
        # Si vino sin prefijo "data:...", asumimos PNG y agregamos prefijo
        if not data_uri.startswith("data:"):
            data_uri = "data:image/png;base64," + data_uri

        # Extraer base64 y convertir a bytes para hashing
        try:
            base64_part = data_uri.split(",", 1)[1]
            raw_bytes = base64.b64decode(base64_part)
        except Exception:
            return JSONResponse({"success": False, "error": "Formato base64 inválido"}, status_code=400)

        res = await register_image_record(data_uri, raw_bytes)
        return {"success": True, "added": res["added"], "hash": res["hash"]}
    except Exception as e:
        return JSONResponse({"success": False, "error": str(e)}, status_code=500)

def update_ads_txt():
    try:
        # Ejecuta el script PHP
        result = subprocess.run(
            ["php", "update_ads.php"],
            capture_output=True,
            text=True
        )
        print(result.stdout)  # Mensaje de éxito
        if result.stderr:
            print("Error:", result.stderr)
    except Exception as e:
        print("Falló la actualización de ads.txt:", e)

@app.exception_handler(404)
async def custom_404_handler(request: Request, exc):
    return templates.TemplateResponse("404.html", {"request": request}, status_code=404)

async def schedule_ads_update(interval_seconds: int = 3600):
    while True:
        update_ads_txt()
        await asyncio.sleep(interval_seconds)

@app.on_event("startup")
async def startup_event():
    # Ejecuta la tarea en segundo plano (ads update ya existente)
    asyncio.create_task(schedule_ads_update(interval_seconds=3600))  # cada 1 hora

    # Tarea para reporte semanal (miércoles 00:00 America/Santiago)
    asyncio.create_task(schedule_weekly_report())

if __name__ == "__main__":
    import uvicorn
    
    # Create directories if they don't exist
    os.makedirs("templates", exist_ok=True)
    os.makedirs("static", exist_ok=True)
    
    uvicorn.run(app, host="0.0.0.0", port=8000)