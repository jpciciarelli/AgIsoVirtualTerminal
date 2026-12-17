#!/usr/bin/env python3
"""
AppImages CPP Tool
==================
Lee, extrae y reemplaza imágenes PNG embebidas en archivos AppImages.cpp
generados automáticamente (formato de array de bytes en C++).

Uso:
    python appimages_tool.py --extract       # Extrae las imágenes a PNG
    python appimages_tool.py --replace logo2_png nueva_logo.png   # Reemplaza una imagen
    python appimages_tool.py --info          # Muestra info de las imágenes

Ejemplo de uso:
    python.exe .\tools\images\appimages_tool.py --replace logo2_png .\tools\images\logo2_yomel.png .\src\AppImages.cpp
    python.exe .\tools\images\appimages_tool.py --replace logosmall_png .\tools\images\logosmall_yomel.png .\src\AppImages.cpp
"""

import re
import sys
import struct
import argparse
from pathlib import Path


# ──────────────────────────────────────────────
# Parseo del archivo .cpp
# ──────────────────────────────────────────────

def parse_cpp_file(cpp_path: str) -> dict:
    """
    Parsea el archivo .cpp y devuelve un dict con las imágenes encontradas.
    Estructura devuelta:
        {
            "logo2_png":     {"bytes": bytes, "var_temp": "temp1"},
            "logosmall_png": {"bytes": bytes, "var_temp": "temp2"},
        }
    """
    text = Path(cpp_path).read_text(encoding="utf-8", errors="replace")

    # Busca bloques: static const unsigned char tempN[] = { ... };
    temp_pattern = re.compile(
        r'static\s+const\s+unsigned\s+char\s+(\w+)\s*\[\s*\]\s*=\s*\{([^}]+)\}\s*;',
        re.DOTALL
    )

    # Busca asignaciones: const char *AppImages::nombre_png = (const char *)tempN;
    assign_pattern = re.compile(
        r'const\s+char\s*\*\s*AppImages\s*::\s*(\w+)\s*=\s*\(const\s+char\s*\*\)\s*(\w+)\s*;'
    )

    # Extraer arrays de bytes
    temp_arrays = {}
    for m in temp_pattern.finditer(text):
        var_name = m.group(1)
        raw_numbers = m.group(2)
        numbers = [int(x.strip()) for x in raw_numbers.split(',') if x.strip().isdigit()]
        temp_arrays[var_name] = bytes(numbers)

    # Mapear nombre público → variable temp
    images = {}
    for m in assign_pattern.finditer(text):
        image_name = m.group(1)   # ej: logo2_png
        temp_var   = m.group(2)   # ej: temp1
        if temp_var in temp_arrays:
            images[image_name] = {
                "bytes":    temp_arrays[temp_var],
                "var_temp": temp_var,
            }

    return images


# ──────────────────────────────────────────────
# Utilidades PNG
# ──────────────────────────────────────────────

def get_png_dimensions(data: bytes) -> tuple[int, int] | None:
    """Devuelve (ancho, alto) de un PNG o None si no es válido."""
    if len(data) < 24 or data[:8] != b'\x89PNG\r\n\x1a\n':
        return None
    w = struct.unpack('>I', data[16:20])[0]
    h = struct.unpack('>I', data[20:24])[0]
    return w, h


def png_color_type_str(data: bytes) -> str:
    if len(data) < 26:
        return "desconocido"
    ct = data[25]
    mapping = {0: "Escala de grises", 2: "RGB", 3: "Indexado",
               4: "Escala de grises+Alpha", 6: "RGBA"}
    return mapping.get(ct, f"tipo {ct}")


# ──────────────────────────────────────────────
# Comando: --info
# ──────────────────────────────────────────────

def cmd_info(cpp_path: str):
    print(f"\n📄 Archivo: {cpp_path}")
    images = parse_cpp_file(cpp_path)

    if not images:
        print("  ⚠️  No se encontraron imágenes embebidas.")
        return

    print(f"  {len(images)} imagen(es) encontrada(s):\n")
    for name, info in images.items():
        data = info["bytes"]
        dims = get_png_dimensions(data)
        color = png_color_type_str(data)
        print(f"  🖼  {name}")
        print(f"       Variable C++: {info['var_temp']}")
        print(f"       Tamaño:       {len(data):,} bytes")
        if dims:
            print(f"       Dimensiones:  {dims[0]} × {dims[1]} px")
            print(f"       Color:        {color}")
        else:
            print(f"       ⚠️  No parece un PNG válido")
        print()


# ──────────────────────────────────────────────
# Comando: --extract
# ──────────────────────────────────────────────

def cmd_extract(cpp_path: str, output_dir: str = "."):
    images = parse_cpp_file(cpp_path)

    if not images:
        print("⚠️  No se encontraron imágenes para extraer.")
        return

    out_path = Path(output_dir)
    out_path.mkdir(parents=True, exist_ok=True)

    print(f"\n📤 Extrayendo imágenes desde: {cpp_path}\n")
    for name, info in images.items():
        filename = out_path / f"{name}.png"
        filename.write_bytes(info["bytes"])
        dims = get_png_dimensions(info["bytes"])
        size_str = f"{dims[0]}×{dims[1]}" if dims else "dimensiones desconocidas"
        print(f"  ✅  {name}  →  {filename}  ({size_str}, {len(info['bytes']):,} bytes)")

    print(f"\n✔ Listo. Archivos guardados en: {out_path.resolve()}\n")


# ──────────────────────────────────────────────
# Comando: --replace
# ──────────────────────────────────────────────

def bytes_to_c_array(data: bytes, var_name: str) -> str:
    """Convierte bytes a declaración C++ de array."""
    nums = ", ".join(str(b) for b in data)
    return f"static const unsigned char {var_name}[] = {{ {nums} }};"


def cmd_replace(cpp_path: str, image_name: str, new_png_path: str, output_cpp: str | None = None):
    """
    Reemplaza la imagen `image_name` dentro del .cpp con el PNG en `new_png_path`.
    Si no se especifica output_cpp, sobreescribe el archivo original
    (haciendo un backup .bak primero).
    """
    cpp_file = Path(cpp_path)
    new_png  = Path(new_png_path)

    if not cpp_file.exists():
        print(f"❌ No se encuentra el archivo: {cpp_path}")
        sys.exit(1)

    if not new_png.exists():
        print(f"❌ No se encuentra el PNG: {new_png_path}")
        sys.exit(1)

    # Verificar que sea un PNG válido
    new_data = new_png.read_bytes()
    if new_data[:8] != b'\x89PNG\r\n\x1a\n':
        print(f"❌ El archivo {new_png_path} no parece ser un PNG válido.")
        sys.exit(1)

    # Parsear el cpp para encontrar la variable temp asociada
    images = parse_cpp_file(cpp_path)
    if image_name not in images:
        print(f"❌ Imagen '{image_name}' no encontrada en el archivo.")
        print(f"   Imágenes disponibles: {', '.join(images.keys())}")
        sys.exit(1)

    var_temp = images[image_name]["var_temp"]
    old_dims = get_png_dimensions(images[image_name]["bytes"])
    new_dims = get_png_dimensions(new_data)

    print(f"\n🔄 Reemplazando '{image_name}' ({var_temp})")
    if old_dims:
        print(f"   Imagen anterior: {old_dims[0]}×{old_dims[1]} px, {len(images[image_name]['bytes']):,} bytes")
    if new_dims:
        print(f"   Imagen nueva:    {new_dims[0]}×{new_dims[1]} px, {len(new_data):,} bytes")

    # Leer el cpp original
    original_text = cpp_file.read_text(encoding="utf-8", errors="replace")

    # Generar el nuevo bloque del array
    new_array_str = bytes_to_c_array(new_data, var_temp)

    # Reemplazar el bloque static const unsigned char tempN[] = { ... };
    # usando regex que tolera cualquier cantidad de números/espacios/newlines
    array_pattern = re.compile(
        r'static\s+const\s+unsigned\s+char\s+' + re.escape(var_temp) +
        r'\s*\[\s*\]\s*=\s*\{[^}]+\}\s*;',
        re.DOTALL
    )

    if not array_pattern.search(original_text):
        print(f"❌ No se pudo localizar el bloque del array '{var_temp}' en el archivo.")
        sys.exit(1)

    new_text = array_pattern.sub(new_array_str, original_text)

    # Determinar destino
    if output_cpp:
        dest = Path(output_cpp)
    else:
        # Backup del original
        backup = cpp_file.with_suffix(".cpp.bak")
        backup.write_text(original_text, encoding="utf-8")
        print(f"   💾 Backup creado: {backup}")
        dest = cpp_file

    dest.write_text(new_text, encoding="utf-8")
    print(f"   ✅ Archivo guardado: {dest.resolve()}\n")


# ──────────────────────────────────────────────
# Comando: --replace-all  (reemplaza varias a la vez)
# ──────────────────────────────────────────────

def cmd_replace_all(cpp_path: str, replacements: list[tuple[str, str]], output_cpp: str | None = None):
    """
    Reemplaza múltiples imágenes en una sola pasada.
    replacements: lista de (image_name, png_path)
    """
    cpp_file = Path(cpp_path)
    images   = parse_cpp_file(cpp_path)
    text     = cpp_file.read_text(encoding="utf-8", errors="replace")

    print(f"\n🔄 Reemplazando {len(replacements)} imagen(es) en: {cpp_path}\n")

    for image_name, new_png_path in replacements:
        new_png = Path(new_png_path)

        if image_name not in images:
            print(f"  ⚠️  '{image_name}' no encontrada — saltando.")
            continue
        if not new_png.exists():
            print(f"  ⚠️  PNG no encontrado: {new_png_path} — saltando.")
            continue

        new_data = new_png.read_bytes()
        if new_data[:8] != b'\x89PNG\r\n\x1a\n':
            print(f"  ⚠️  {new_png_path} no es un PNG válido — saltando.")
            continue

        var_temp = images[image_name]["var_temp"]
        pattern  = re.compile(
            r'static\s+const\s+unsigned\s+char\s+' + re.escape(var_temp) +
            r'\s*\[\s*\]\s*=\s*\{[^}]+\}\s*;',
            re.DOTALL
        )
        new_array_str = bytes_to_c_array(new_data, var_temp)
        text = pattern.sub(new_array_str, text)

        dims = get_png_dimensions(new_data)
        size_str = f"{dims[0]}×{dims[1]}" if dims else "?"
        print(f"  ✅  {image_name}  ←  {new_png_path}  ({size_str}, {len(new_data):,} bytes)")

    if output_cpp:
        dest = Path(output_cpp)
    else:
        backup = cpp_file.with_suffix(".cpp.bak")
        backup.write_text(cpp_file.read_text(encoding="utf-8", errors="replace"), encoding="utf-8")
        print(f"\n  💾 Backup: {backup}")
        dest = cpp_file

    dest.write_text(text, encoding="utf-8")
    print(f"  ✅  Guardado: {dest.resolve()}\n")


# ──────────────────────────────────────────────
# CLI
# ──────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="Herramienta para leer y reemplazar imágenes en AppImages.cpp",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Ejemplos:
  # Ver info de las imágenes embebidas
  python appimages_tool.py AppImages.cpp --info

  # Extraer las imágenes a archivos PNG
  python appimages_tool.py AppImages.cpp --extract
  python appimages_tool.py AppImages.cpp --extract --output-dir ./imagenes_extraidas

  # Reemplazar una imagen (sobreescribe con backup automático)
  python appimages_tool.py AppImages.cpp --replace logo2_png mi_nuevo_logo.png

  # Reemplazar y guardar en un archivo nuevo
  python appimages_tool.py AppImages.cpp --replace logosmall_png icono.png --output AppImages_nuevo.cpp

  # Reemplazar múltiples imágenes a la vez
  python appimages_tool.py AppImages.cpp --replace-all logo2_png=logo_grande.png logosmall_png=logo_chico.png
        """
    )

    parser.add_argument("cpp_file", help="Ruta al archivo AppImages.cpp")

    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--info",    action="store_true", help="Mostrar info de las imágenes")
    group.add_argument("--extract", action="store_true", help="Extraer imágenes a PNG")
    group.add_argument("--replace", nargs=2, metavar=("NOMBRE", "PNG"),
                       help="Reemplazar una imagen: --replace logo2_png nuevo.png")
    group.add_argument("--replace-all", nargs="+", metavar="NOMBRE=PNG",
                       help="Reemplazar varias: --replace-all logo2_png=a.png logosmall_png=b.png")

    parser.add_argument("--output-dir", default=".", metavar="DIR",
                        help="Directorio de salida para --extract (default: .)")
    parser.add_argument("--output", metavar="FILE",
                        help="Archivo cpp de salida para --replace / --replace-all")

    args = parser.parse_args()

    if args.info:
        cmd_info(args.cpp_file)

    elif args.extract:
        cmd_extract(args.cpp_file, args.output_dir)

    elif args.replace:
        cmd_replace(args.cpp_file, args.replace[0], args.replace[1], args.output)

    elif args.replace_all:
        pairs = []
        for item in args.replace_all:
            if "=" not in item:
                print(f"❌ Formato inválido: '{item}'. Usar NOMBRE=ruta.png")
                sys.exit(1)
            name, path = item.split("=", 1)
            pairs.append((name.strip(), path.strip()))
        cmd_replace_all(args.cpp_file, pairs, args.output)


if __name__ == "__main__":
    main()