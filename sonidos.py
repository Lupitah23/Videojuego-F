import math
from array import array
from pathlib import Path

import pygame

ROOT_DIR = Path(__file__).resolve().parent
SONIDOS_DIRS = [
    ROOT_DIR / "Sounds",
    ROOT_DIR / "assets" / "sounds",
    ROOT_DIR / "assets" / "Sounds",
]
EXTENSIONES = {".wav", ".ogg", ".mp3", ".flac"}

# nombres de archivo que usa el juego (sin extensión)
NOMBRES_ESPERADOS = [
    "ataqueprincipal", "ataqueprincipal2", "ataqueprincipal3",
    "beberecuperarvida", "gameover", "revivir",
    "muerteesqueleto", "muertegoblin", "muertehongo", "muertemurcielago",
    "murcielago",
    "disparo", "pistola", "disparo_pistola",
    "completadavida", "completadapistola",
]

# volumen de 0.0 a 1.0, ajústalo aquí si algún sonido se oye muy fuerte o muy bajito
VOLUMEN_POR_DEFECTO = 0.7
VOLUMENES = {
    "ataqueprincipal": 0.6,
    "ataqueprincipal2": 0.6,
    "ataqueprincipal3": 0.6,
    "beberecuperarvida": 0.8,
    "gameover": 0.8,
    "revivir": 0.8,
    "muerteesqueleto": 0.7,
    "muertegoblin": 0.7,
    "muertehongo": 0.7,
    "muertemurcielago": 0.7,
    "murcielago": 0.5,
    "disparo": 0.55,
    "pistola": 0.55,
    "disparo_pistola": 0.55,
    "completadaVida": 0.9,
    "completadapistola": 0.9,
}

_sonidos = {}
_ultimo = {}
_activo = False

# frecuencias para fallback si falta una pista real
_FRECUENCIAS_FALLBACK = {
    "ataqueprincipal": 220,
    "ataqueprincipal2": 300,
    "ataqueprincipal3": 380,
    "beberecuperarvida": 660,
    "gameover": 120,
    "revivir": 420,
    "muerteesqueleto": 80,
    "muertegoblin": 110,
    "muertehongo": 90,
    "muertemurcielago": 140,
    "murcielago": 180,
    "disparo": 450,
    "pistola": 500,
    "disparo_pistola": 470,
    "completadaVida": 700,
    "completadapistola": 560,
}

_volumen_global = 1.0


def iniciar():
    """Se llama una sola vez después de pygame.init()."""
    global _activo

    try:
        if not pygame.mixer.get_init():
            pygame.mixer.init()
        pygame.mixer.set_num_channels(24)  # para que varios sonidos puedan sonar a la vez
        _activo = True
    except pygame.error as error:
        print(f"[SONIDO] No se pudo iniciar el audio: {error}")
        _activo = False
        return

    _cargar_todos()


def _tono(frecuencia_hz, duracion_ms, volumen=0.5):
    """Genera un sonido de prueba en memoria cuando no hay archivos reales."""
    sample_rate = 22050
    total_samples = int(sample_rate * duracion_ms / 1000)
    samples = array('h')
    for i in range(total_samples):
        t = i / sample_rate
        envelope = min(1.0, t * 12.0)
        if t > duracion_ms / 1000 * 0.9:
            envelope = max(0.0, 1.0 - (t - (duracion_ms / 1000 * 0.9)) / (duracion_ms / 1000 * 0.1))
        value = int(32767 * math.sin(2 * math.pi * frecuencia_hz * t) * envelope * volumen)
        samples.append(value)
    return samples.tobytes()


def _generar_sonidos_fallback(nombres=None):
    if nombres is None:
        nombres = list(_FRECUENCIAS_FALLBACK.keys())

    for nombre in nombres:
        if nombre in _sonidos:
            continue
        frecuencia = _FRECUENCIAS_FALLBACK.get(nombre, 220)
        duracion_ms = 180 if nombre.startswith("muerte") or nombre == "gameover" else 120
        try:
            sonido = pygame.mixer.Sound(buffer=_tono(frecuencia, duracion_ms, 0.55))
            sonido.set_volume(VOLUMENES.get(nombre, VOLUMEN_POR_DEFECTO) * _volumen_global)
            _sonidos[nombre] = sonido
        except pygame.error:
            pass


def _alias_sonidos(nombre):
    nombre_l = str(nombre).lower()
    aliases = {nombre_l}

    if nombre_l in {"disparo", "pistola", "disparo_pistola"}:
        aliases.update({"disparo", "disparo_pistola", "pistola"})
    elif nombre_l in {"completadavida", "completadaVida"}:
        aliases.update({"completadavida", "completadavida"})
    elif nombre_l in {"completadapistola", "completadaPistola"}:
        aliases.update({"completadapistola"})

    return {a.lower() for a in aliases}


def _cargar_todos():
    directorios = [d for d in SONIDOS_DIRS if d.exists()]
    if not directorios:
        print(f"[SONIDO] No existen carpetas de sonido en {SONIDOS_DIRS}")
        _generar_sonidos_fallback()
        return

    cargados = set()
    for directorio in directorios:
        # se busca por nombre sin importar la extensión ni las mayúsculas
        for archivo in sorted(directorio.iterdir()):
            if not archivo.is_file():
                continue

            nombre = archivo.stem.lower()
            if nombre in cargados:
                continue

            if archivo.suffix.lower() not in EXTENSIONES:
                if nombre in NOMBRES_ESPERADOS:
                    print(f"[SONIDO] {archivo.name}: formato no soportado, conviértelo a .wav u .ogg")
                continue

            try:
                sonido = pygame.mixer.Sound(str(archivo))
                sonido.set_volume(VOLUMENES.get(nombre, VOLUMEN_POR_DEFECTO))
                _sonidos[nombre] = sonido
                cargados.add(nombre)
            except pygame.error as error:
                print(f"[SONIDO] No se pudo cargar {archivo.name}: {error}")

    faltantes = []
    for nombre in NOMBRES_ESPERADOS:
        if any(alias in _sonidos for alias in _alias_sonidos(nombre)):
            continue
        faltantes.append(nombre)

    if faltantes:
        print(f"[SONIDO] Faltan sonidos: {', '.join(faltantes)}")
        _generar_sonidos_fallback(faltantes)


def reproducir(nombre, intervalo_ms=40):
    """Reproduce un sonido. intervalo_ms evita que el mismo sonido se repita demasiado seguido."""
    if not nombre:
        return

    if not pygame.mixer.get_init():
        try:
            pygame.mixer.init()
        except pygame.error:
            return

    global _activo
    _activo = True

    nombre_l = str(nombre).lower()
    aliases = list(_alias_sonidos(nombre_l))

    sonido = None
    for alias in aliases:
        sonido = _sonidos.get(alias)
        if sonido is not None:
            nombre_l = alias
            break

    if sonido is None:
        if nombre_l not in _FRECUENCIAS_FALLBACK:
            _FRECUENCIAS_FALLBACK[nombre_l] = 220
        _generar_sonidos_fallback([nombre_l])
        sonido = _sonidos.get(nombre_l)

    if sonido is None:
        return

    ahora = pygame.time.get_ticks()
    if ahora - _ultimo.get(nombre_l, -100000) < intervalo_ms:
        return

    _ultimo[nombre_l] = ahora
    sonido.play()


def establecer_volumen(volumen):
    global _volumen_global
    _volumen_global = max(0.0, min(1.0, float(volumen)))
    pygame.mixer.music.set_volume(_volumen_global)
    for sonido in _sonidos.values():
        try:
            nombre = next((n for n, s in _sonidos.items() if s is sonido), None)
            volumen_base = VOLUMENES.get(nombre, VOLUMEN_POR_DEFECTO) if nombre else VOLUMEN_POR_DEFECTO
            sonido.set_volume(volumen_base * _volumen_global)
        except pygame.error:
            pass