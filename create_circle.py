from PIL import Image, ImageDraw
import math, os, time

os.system('cls')

puntos = input("¿Cuantos puntos quieres que tenga la circunferencia interna? (Default: 240): ")
puntosr = int(puntos) if puntos.strip() else 240
os.system('cls')

r = input("¿Cuál quieres que sea el tamaño de cada puntos? (Default: 20): ")
r = int(r) if r.strip() else 20
os.system('cls')

size = input("¿Cuál quieres que sea el tamaño de la imagen (ancho y alto) en cm? (Default: 60 cm): ")
size = int(size) if size.strip() else 60
os.system('cls')

circle_size = input("¿Cuál quieres que sea el tamaño de la circunferencia interna en cm? (Default: 53 cm): ")
circle_size = int(circle_size) if circle_size.strip() else 53
os.system('cls')

normal_circle = input("¿Cuál quieres que sea el tamaño de la circunferencia exterior en cm? (Default: 56 cm): ")
normal_circle = int(normal_circle) if normal_circle.strip() else 56
os.system('cls')

grado = input("¿Cuál quieres que sea el tamaño de la linea de la circunferencia externa? (Default: 20): ")
grador = int(grado) if grado.strip() else 20
os.system('cls')

name = input("¿Cuál quieres que sea el nombre del archivo de salida? (Default: circunferencia): ")
name = name.strip() if name.strip() else "circunferencia"
os.system('cls')
print("Generando imagen.")
time.sleep(1)
os.system('cls')
print("Generando imagen..")
time.sleep(1)
os.system('cls')
print("Generando imagen...")
time.sleep(0.5)

# Parámetros
dpi = 300  # resolución en puntos por pulgada
cm_to_inch = 1 / 2.54

# Tamaño de la imagen en píxeles (60x60 cm para dejar margen)
width_cm = size
height_cm = size
width_px = int(width_cm * cm_to_inch * dpi)
height_px = int(height_cm * cm_to_inch * dpi)

circle_diameter_cm = circle_size

circle_radius_cm = circle_diameter_cm / 2
circle_radius_px = circle_radius_cm * cm_to_inch * dpi

outer_diameter_cm = normal_circle
outer_radius_px = (outer_diameter_cm / 2) * cm_to_inch * dpi

# Centro de la imagen
center_x = width_px // 2
center_y = height_px // 2

# Crear imagen blanca
img = Image.new("RGB", (width_px, height_px), "white")
draw = ImageDraw.Draw(img)

bbox_outer = [
    center_x - outer_radius_px,
    center_y - outer_radius_px,
    center_x + outer_radius_px,
    center_y + outer_radius_px,
]
grado = int(grado) if grado.strip() else 20
draw.ellipse(bbox_outer, outline="black", width=grado)  # ancho de línea=2 px

# Dibujar 240 puntos uniformemente distribuidos
num_points = puntos
num_points = int(num_points) if num_points.strip() else 240
for i in range(num_points):
    angle = (2 * math.pi / num_points) * i
    x = center_x + circle_radius_px * math.cos(angle)
    y = center_y + circle_radius_px * math.sin(angle)
    draw.ellipse((x - r, y - r, x + r, y + r), fill="black")

# Guardar imagen
img.save(f"{name}.png", dpi=(dpi, dpi))
os.system('cls')
print(f"Imagen generada: {name}.png")
