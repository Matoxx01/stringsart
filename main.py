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
templates = Jinja2Templates(directory="templates")

# Variables globales para el algoritmo de string art
IMG_WIDTH = 500
IMG_HEIGHT = 500
IMG_SIZE_SQ = 250000
pin_coords = np.zeros((240, 2), dtype=np.float64)
source_image = np.array([])
line_cache = {}
line_indices = {}

@jit(nopython=True)
def bresenham_line(x0, y0, x1, y1):
    """Fast Bresenham line algorithm with Numba JIT compilation"""
    points = []
    
    dx = abs(x1 - x0)
    dy = abs(y1 - y0)
    
    sx = 1 if x0 < x1 else -1
    sy = 1 if y0 < y1 else -1
    
    err = dx - dy
    
    while True:
        points.append((int(x0), int(y0)))
        
        if x0 == x1 and y0 == y1:
            break
            
        e2 = 2 * err
        if e2 > -dy:
            err -= dy
            x0 += sx
        if e2 < dx:
            err += dx
            y0 += sy
    
    return points

@lru_cache(maxsize=240*240//2)
def get_line_pixels(pin1, pin2, pins_count):
    """Get pixel indices for a line between two pins - CACHED"""
    x0, y0 = pin_coords[pin1]
    x1, y1 = pin_coords[pin2]
    
    points = bresenham_line(x0, y0, x1, y1)
    
    # Convert to 1D indices, filtering out of bounds
    indices = []
    for x, y in points:
        if 0 <= x < IMG_WIDTH and 0 <= y < IMG_HEIGHT:
            indices.append(y * IMG_WIDTH + x)
    
    return np.array(indices, dtype=np.int32)

@jit(nopython=True)
def calculate_line_error_fast(error, indices):
    """Fast line error calculation with Numba"""
    total = 0.0
    for idx in indices:
        if 0 <= idx < len(error):
            total += error[idx]
    return total

@jit(nopython=True)
def update_error_fast(error, indices, weight):
    """Fast error update with Numba"""
    for idx in indices:
        if 0 <= idx < len(error):
            error[idx] -= weight

def process_image_and_generate_sequence(image_bytes, pins=240, min_distance=30, max_lines=4000, line_weight=30):
    """Process uploaded image and generate string art sequence"""
    global IMG_WIDTH, IMG_HEIGHT, IMG_SIZE_SQ, source_image, pin_coords
    
    # Load image from bytes
    img = Image.open(io.BytesIO(image_bytes))
    
    # Resize if image is too large for faster processing
    max_size = 800
    if max(img.size) > max_size:
        img.thumbnail((max_size, max_size), Image.Resampling.LANCZOS)
    
    # Convert to grayscale if needed
    if img.mode != 'L':
        img = img.convert('L')
    
    # Update dimensions
    IMG_WIDTH, IMG_HEIGHT = img.size
    IMG_SIZE_SQ = IMG_WIDTH * IMG_HEIGHT
    
    # Convert to numpy array
    source_image = np.array(img, dtype=np.float64).flatten()
    
    # Calculate pin coordinates
    center_x = IMG_WIDTH / 2
    center_y = IMG_HEIGHT / 2
    radius = min(IMG_WIDTH, IMG_HEIGHT) / 2 - 1
    
    # Vectorized calculation using numpy
    angles = np.linspace(0, 2 * np.pi, pins, endpoint=False)
    pin_coords = np.zeros((pins, 2), dtype=np.float64)
    pin_coords[:, 0] = np.floor(center_x + radius * np.cos(angles))
    pin_coords[:, 1] = np.floor(center_y + radius * np.sin(angles))
    
    # Initialize error array
    error = 255.0 - source_image.copy()
    
    line_sequence = [0]
    current_pin = 0
    last_pins = set()
    max_last_pins = 20
    
    # Pre-calculate valid pin offsets
    valid_offsets = list(range(min_distance, pins - min_distance))
    
    for line_num in range(max_lines):
        best_pin = -1
        max_err = 0.0
        best_indices = None
        
        # Find valid candidates
        candidates = []
        for offset in valid_offsets:
            test_pin = (current_pin + offset) % pins
            
            # Skip if pin was used recently
            if test_pin in last_pins:
                continue
                
            candidates.append(test_pin)
        
        if not candidates:
            break
            
        # Find best candidate
        for test_pin in candidates:
            indices = get_line_pixels(min(current_pin, test_pin), max(current_pin, test_pin), pins)
            line_err = calculate_line_error_fast(error, indices)
            
            if line_err > max_err:
                max_err = line_err
                best_pin = test_pin
                best_indices = indices
        
        if best_pin == -1:
            break
        
        # Add best pin to sequence
        line_sequence.append(best_pin)
        
        # Update error array
        update_error_fast(error, best_indices, line_weight)
        
        # Update last pins tracking
        last_pins.add(best_pin)
        if len(last_pins) > max_last_pins:
            last_pins.pop()
        
        current_pin = best_pin
    
    return line_sequence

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
    return templates.TemplateResponse("index.html", {"request": request})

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
        sequence = process_image_and_generate_sequence(
            image_bytes, pins, min_distance, max_lines, line_weight
        )
        
        # Convert image to base64 for preview
        img = Image.open(io.BytesIO(image_bytes))
        if img.mode != 'RGB':
            img = img.convert('RGB')
        
        # Resize for preview
        img.thumbnail((400, 400), Image.Resampling.LANCZOS)
        
        buffer = io.BytesIO()
        img.save(buffer, format='PNG')
        img_base64 = base64.b64encode(buffer.getvalue()).decode()
        
        return JSONResponse({
            "success": True,
            "sequence": sequence,
            "image_preview": f"data:image/png;base64,{img_base64}",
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
    
    from fastapi.responses import FileResponse

@app.get("/ads.txt")
async def ads():
    return FileResponse("ads.txt")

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
    # Ejecuta la tarea en segundo plano
    asyncio.create_task(schedule_ads_update(interval_seconds=3600))  # cada 1 hora

if __name__ == "__main__":
    import uvicorn
    
    # Create directories if they don't exist
    os.makedirs("templates", exist_ok=True)
    os.makedirs("static", exist_ok=True)
    
    uvicorn.run(app, host="0.0.0.0", port=8000)