import json
import os
import re
import random
import tempfile
import bisect
from collections import deque
from pathlib import Path
import math
import xml.etree.ElementTree as ET
import pygame

# Volumen de los efectos (general x efectos). Se cambia desde el menú de volumen.
# Todos los Sound que se creen en el juego (también en sonidos.py y player.py)
# usan esta clase, así sus sonidos respetan el volumen sin tocar esos archivos.
_VOLUMEN_EFECTOS = [1.0]


class _SonidoConVolumen(pygame.mixer.Sound):
    def play(self, *args, **kwargs):
        canal = super().play(*args, **kwargs)

        if canal is not None:
            canal.set_volume(_VOLUMEN_EFECTOS[0])

        return canal


pygame.mixer.Sound = _SonidoConVolumen

from enemy_patrol import crear_enemy_por_ejercicio
import pytmx
import constantes as const
import sonidos
from player import Player


TILES_DIR = Path(__file__).resolve().parent / "assets" / "tiles"

MAPAS_DISPONIBLES = {
    "Mapa1": TILES_DIR / "mapa1.1.tmx",
    "Mapa2": TILES_DIR / "Mapa2.tmx",
    "MapaC": TILES_DIR / "MapaC.tmx",
    "MapaD": TILES_DIR / "mapaD.tmx",
    "Mapa3": TILES_DIR / "mapa3.tmx",
    "Mapa4": TILES_DIR / "mapa4.tmx",
    "MapaFinal": TILES_DIR / "mapafinal.tmx",
}
MAPA_ACTIVO = "Mapa1"

# Al pisar la capa "tp" de un mapa se carga el mapa indicado aquí.
# Cuando existan los demás mapas se agregan aquí y en MAPAS_DISPONIBLES,
# por ejemplo: {"Mapa1": "Mapa2", "Mapa2": "Mapa3", "Mapa3": "Mapa4"}
MAPA_SIGUIENTE = {
    "Mapa1": "Mapa2", "Mapa2": "Mapa3", "Mapa3": "Mapa4", "Mapa4": "MapaFinal"
}

TIPOS_ENEMIGOS = ["Flying eye", "Goblin", "Mushroom", "Skeleton"]
ENEMIGOS_POR_MARCADOR = 3
MAX_POR_MARCADOR = 8
MAX_ENEMIGOS = 25

# ------------------------------------------------------------------
# Criaturas: enemigos que salen de las hojas de sprites (Sheet.png) de la
# carpeta assets/sriptes/Assets/Creatures. Se generan solos en los mapas de
# CRIATURAS_POR_MAPA, no necesitan capas de enemigos en Tiled.
# ------------------------------------------------------------------
CRIATURAS_DIR = (
    Path(__file__).resolve().parent / "assets" / "sriptes" / "Assets" / "Creatures"
)
CRIATURAS_POR_MAPA = {"Mapa3": 32, "Mapa4": 15}   # nombre del mapa: cuántas criaturas

# Si un mapa no tiene capa de cofres, se toman de otro archivo .tmx (mismo
# tamaño de mapa). Mapa3 usa los cofres que están pintados en mapa5.tmx.
COFRES_DESDE = {"Mapa3": TILES_DIR / "mapa5.tmx"}

# Mapa4: las criaturas salen en grupos en ciertas zonas: (cuántos grupos,
# cuántas criaturas por grupo). Los pasillos son angostos, por eso en ese mapa
# las criaturas se hacen más chicas (CRIATURA_ESCALA_MAPA).
CRIATURAS_GRUPOS = {"Mapa4": (5, 3)}
CRIATURA_ESCALA_MAPA = {"Mapa4": 0.5}
CRIATURA_SEPARACION_GRUPOS = 260     # distancia mínima entre grupos
CRIATURA_RADIO_GRUPO = 110           # qué tan juntas nacen las de un grupo

# Bolas de fuego libres por mapa: (por sector, tope total). Los mapas que no
# estén aquí usan BOLAS_LIBRES_POR_SECTOR y BOLAS_LIBRES_MAX.
CONFIG_BOLAS_LIBRES = {"Mapa4": (1, 18)}

# Pinchos: trampas en el piso que se esconden, avisan, salen y se vuelven a
# esconder. Si el mapa tiene una capa llamada pinchos/spikes/trampa se usan
# sus tiles. Si no, se reparten solos: cuántos grupos por mapa.
PINCHOS_POR_MAPA = {"Mapa4": 14}

# ------------------------------------------------------------------
# Jefe final: Eldritch Entity. No ataca: invoca enemigos cada cierto tiempo.
# Mientras sus enemigos siguen vivos está PROTEGIDO (sprite "Dormant" y
# escudo). Cuando los matas a todos queda EXPUESTO un rato (sprite "Awaken")
# y ahí sí se le puede bajar vida. Después invoca otra oleada, más grande.
# Se mueve de izquierda a derecha en la parte de arriba del mapa.
# ------------------------------------------------------------------
JEFES_MAPAS = {"MapaFinal"}          # mapas que llevan jefe
JEFE_VIDA = 1000
JEFE_ALTURA = 190                    # alto del jefe en píxeles
JEFE_VELOCIDAD = 1.2                 # se acelera cuando le queda poca vida
JEFE_DANO_PROTEGIDO = 0.0            # 0 = no recibe daño protegido, 0.2 = recibe 20%
JEFE_PRIMERA_OLEADA_SEG = 2.5        # cuánto tarda en invocar al empezar
JEFE_INVOCAR_SEG = 1.3               # duración de la invocación
JEFE_VENTANA_SEG = 8                 # tiempo que queda expuesto
JEFE_INTERVALO_SEG = 20              # invoca más aunque sigan vivos los anteriores
JEFE_ESBIRROS_BASE = 4               # enemigos de la primera oleada
JEFE_ESBIRROS_POR_OLEADA = 1         # cuántos más en cada oleada nueva
JEFE_MAX_ESBIRROS = 12               # tope de enemigos vivos a la vez
JEFE_ESCALA_ESBIRROS = 0.9           # tamaño de los enemigos invocados
JEFE_FADE_FRAMES = 90
PUNTOS_JEFE = 1000

# Las hojas con estas palabras no salen como enemigos normales (son del jefe).
CRIATURAS_EXCLUIR = ("eldritch",)

# ------------------------------------------------------------------
# Niveles y progreso guardado
# ------------------------------------------------------------------
ARCHIVO_GUARDADO = Path(__file__).resolve().parent / "partida.json"

# (nombre del mapa en MAPAS_DISPONIBLES, título, descripción). Se desbloquean
# en este orden: el siguiente se abre al completar el anterior.
NIVELES = [
    ("Mapa1", "Nivel 1", "La mazmorra"),
    ("Mapa2", "Nivel 2", "Salón de fuego"),
    ("Mapa3", "Nivel 3", "Cueva de criaturas"),
    ("Mapa4", "Nivel 4", "Laberinto de pinchos"),
    ("MapaFinal", "Nivel 5", "El jefe final"),
]
ORDEN_NIVELES = [nivel[0] for nivel in NIVELES]

MENU_NIVELES = True        # False: el juego empieza directo en MAPA_ACTIVO
DESBLOQUEAR_TODOS = False  # True: todos los niveles abiertos (para probar)

# Volumen inicial (de 0.0 a 1.0) la primera vez que se juega.
VOLUMEN_INICIAL = {"general": 0.8, "musica": 0.6, "efectos": 0.8}
PINCHO_ESCONDIDO_SEG = 1.8
PINCHO_AVISO_SEG = 0.6
PINCHO_ACTIVO_SEG = 1.0
PINCHO_RETRASO_FRAMES = 15           # desfase entre celdas de un mismo grupo
PINCHO_SEPARACION = 96               # distancia mínima entre grupos
PINCHO_DIST_INICIO = 160             # no hay pinchos cerca del inicio
DANO_PINCHO = 12
PINCHO_COOLDOWN = 45                 # cuadros entre un daño y el siguiente
CRIATURA_ALTURA = 56                 # alto en píxeles al dibujarlas
CRIATURA_VIDA = 60
CRIATURA_DANO = 10                   # daño al tocar al jugador
CRIATURA_COOLDOWN_DANO = 50          # cuadros entre un golpe y otro
CRIATURA_RADIO_VISION = 220          # a esta distancia empiezan a perseguir
CRIATURA_RADIO_PERDIDA = 340         # a esta distancia lo pierden de vista
CRIATURA_FRAMES_POR_ANIM = 6         # cuadros del juego por cuadro de animación
# True: mezcla suavemente un cuadro con el siguiente, así no se nota el salto
# de imagen. Pon False si prefieres el estilo pixel art de cambio directo.
CRIATURA_SUAVIZAR = True
CRIATURA_FADE_FRAMES = 30            # cuánto tardan en desaparecer al morir
CRIATURA_SEPARACION = 110            # distancia mínima entre criaturas al nacer
CRIATURA_DIST_INICIO = 320           # no nacen cerca del inicio del jugador
DANO_GOLPE_CRIATURA = 25             # daño del ataque cuerpo a cuerpo del jugador

# Por si alguna hoja no es de una sola fila de cuadros iguales. Se escribe el
# nombre del archivo en minúsculas y sin .png: (columnas, filas).
# Ejemplo: {"eye 1 sheet": (6, 4)}. Se usa la fila CRIATURA_FILA.
CRIATURA_CUADRICULA = {}
CRIATURA_FILA = 0

# True: guarda en la carpeta debug_criaturas una imagen con los cuadros que se
# detectaron de cada hoja (útil para revisar cómo se cortó). Pon False para
# no crear esos archivos.
CRIATURA_GUARDAR_DEBUG = True

# Cada tipo de criatura tiene su propio ritmo. Se busca la palabra clave en
# el nombre de la hoja (por ejemplo "Tentacle 1 Sheet"):
#   vel    multiplica la velocidad (1.0 normal, menos es más lenta)
#   vida   vida máxima
#   dano   daño que hace al tocar al jugador
#   escala multiplica el tamaño (1.0 = CRIATURA_ALTURA)
#   suavizar  True/False: mezclar un cuadro con el siguiente (por defecto
#             CRIATURA_SUAVIZAR). Con False el cambio de imagen es directo
#   alinear   True/False: conservar el vaivén lateral de cada cuadro de la
#             hoja. Con False los cuadros siempre quedan centrados
#   ticks     cuadros del juego por cuadro de animación (más alto = más lenta)
#   principal True/False: en cada cuadro dejar solo la figura principal y
#             borrar dibujos sueltos lejanos (sirve si se ve algo duplicado)
# Cualquier dato que falte usa el valor normal. Cambia estos números a gusto.
CRIATURA_PERFILES = {
    "tentacle": {"vel": 0.55, "vida": 90, "dano": 14, "escala": 0.65},
    "amalgam": {"vel": 0.75, "vida": 120, "dano": 16, "escala": 1.2},
    "eldritch": {"vel": 0.9, "vida": 150, "dano": 20, "escala": 1.4},
    "mouth": {"vel": 1.2, "vida": 60, "dano": 10, "escala": 1.0},
    "eye": {
        "vel": 1.6, "vida": 35, "dano": 8, "escala": 0.8,
        "suavizar": False, "alinear": False, "ticks": 8,
        "principal": True,
    },
}


PREFIJOS_MARCADOR = ("enemigo", "enemy")

# Toda capa (o grupo de objetos) cuyo nombre contenga esto es de cofres.
PALABRAS_COFRE = ("cofre", "chest")

# Toda capa cuyo nombre empiece con estos prefijos cuenta como suelo pisable
# (suelo1, suelo2, ..., SUELO, caminar, caminar2, ...).
PREFIJOS_SUELO = ("suelo", "caminar")

# Capa donde aparece el jugador (se acepta también la forma "incio").
PREFIJOS_INICIO = ("inicio", "incio")

EJERCICIO_POR_CAPA = {
    1: 1,
    2: 2,
    3: 3,
    4: 3,
}

PUNTOS_RUTA_EJERCICIO_2 = 4
PUNTOS_RUTA_EJERCICIO_3 = 3

RADIO_MAX_RUTA = 200


# Configuración de los tres tipos de patrullaje

EJE_EJERCICIO_1 = "horizontal"
DISTANCIA_EJERCICIO_1 = 180

EJE_POR_CAPA = {}

# Tipo 2: patrulla por waypoints. Velocidad de recorrido.
VELOCIDAD_EJERCICIO_2 = 1.2

# Tipo 3: máquina de estados PATROL, CHASE y RETURN.
# El radio de pérdida debe ser mayor que el de detección (histéresis).
RADIO_VISION_EJERCICIO_3 = 160
RADIO_PERDIDA_EJERCICIO_3 = 260
VELOCIDAD_PATROL_EJERCICIO_3 = 1.2
VELOCIDAD_PERSECUCION_EJERCICIO_3 = 2.2

# El tp solo se activa cuando se derrotan todos los monstruos del mapa.
TP_REQUIERE_LIMPIAR = True

# True: lo único que bloquea el paso (jugador y enemigos) es la capa Prohibido.
SOLO_PROHIBIDO = True

# Inventario por cantidad (ya no depende del tiempo).
POCIONES_INICIALES = 1
MAX_POCIONES = 5
CURA_POCION_PORCENTAJE = 0.4   # fracción de la vida máxima que cura cada pócima
BALAS_INICIALES = 10
MAX_BALAS = 60

# Cofres: cada uno da balas o pócimas al azar, en estos rangos.
BALAS_COFRE = (8, 15)
POCIONES_COFRE = (1, 2)

# ------------------------------------------------------------------
# Bolas de fuego: salen de las capas ruta1, ruta2, ruta3...
# ------------------------------------------------------------------
# Solo los mapas de esta lista llevan las bolas extra (rutas más densas,
# dispersas, con sentidos alternados y bolas libres). Los demás mapas
# (Mapa1) usan las bolas de siempre: BOLAS_POR_RUTA por ruta, parejas.
MAPAS_FUEGO_EXTRA = {"Mapa2", "Mapa4"}
BOLAS_POR_RUTA = 3
TIEMPO_GIRO_BOLA_BASICO_SEG = 3.0   # giro por tiempo de los mapas normales

# (Lo de abajo aplica solo a los mapas de MAPAS_FUEGO_EXTRA)
# La cantidad de bolas depende del largo de cada ruta: una bola cada
# DISTANCIA_ENTRE_BOLAS píxeles, con un mínimo y un máximo por ruta.
# Así una ruta larga tiene más fuego y una corta no queda saturada.
DISTANCIA_ENTRE_BOLAS = 90      # píxeles de ruta que le tocan a cada bola
MIN_BOLAS_POR_RUTA = 3
MAX_BOLAS_POR_RUTA = 12

# Bolas de fuego libres: aparte de las de las rutas, se reparten por todo
# el mapa en zonas libres. Cada una se mueve en línea recta (horizontal,
# vertical o diagonal) y rebota al chocar con la capa Prohibido.
# El mapa se divide en sectores cuadrados y a cada sector le tocan bolas,
# así ninguna zona grande (como la de arriba) se queda vacía.
SECTOR_BOLAS_PX = 180           # tamaño de cada sector del mapa
BOLAS_LIBRES_POR_SECTOR = 2     # sube este número para más fuego en todo el mapa
BOLAS_LIBRES_MAX = 80           # tope total de bolas libres por mapa
SEPARACION_BOLAS_LIBRES = 100   # distancia mínima entre bolas al nacer

# Rebotes (solo mapas de MAPAS_FUEGO_EXTRA): las bolas libres rebotan en las
# paredes cambiando un poco de ángulo, y todas las bolas rebotan entre sí.
ANGULO_REBOTE_MAX = 25          # grados que se desvía al chocar con una pared
REBOTE_ENTRE_BOLAS = True       # las bolas chocan y cambian de dirección
FRAMES_ENTRE_CHOQUES = 12       # evita que dos bolas choquen cada cuadro
PROB_BOLA_DIAGONAL = 0.75       # la mayoría va en diagonal para abarcar todo el mapa
# (el resto se reparte entre horizontal y vertical)

# Qué tanto se corre cada bola de su punto "perfecto" (0 = en fila pareja,
# 0.4 = hasta 40% del espacio entre bolas). Las dispersa para que no se vean
# como un tren de bolas.
DISPERSION_BOLAS = 0.35

# Cada bola puede ir un poco más rápida o más lenta que la base.
VELOCIDAD_BOLA_FUEGO = 2.0       # píxeles por cuadro (velocidad base)
VARIACION_VELOCIDAD_BOLA = 0.3   # 0.3 = entre 70% y 130% de la base

# True: las bolas de una misma ruta alternan sentido (una va, otra viene),
# así se cruzan en el camino y hay que esquivarlas con timing.
ALTERNAR_DIRECCION_BOLAS = True

# Cada cuántos segundos cambian de dirección a la mitad de la ruta.
# None = solo dan la vuelta al llegar a los extremos (recorren toda la ruta,
# se ve más lógico). Pon por ejemplo 3.0 para volver al giro por tiempo.
TIEMPO_GIRO_BOLA_SEG = None

# No nacen bolas dentro de este radio del punto de inicio del jugador.
RADIO_SEGURO_INICIO = 140

DANO_BOLA_FUEGO = 15
# 1 = empieza hacia la derecha, -1 = empieza hacia la izquierda.
# ruta1 va a la derecha, ruta2 al contrario y ruta3 al contrario de ruta2.
DIRECCION_INICIAL_RUTA = {1: 1, 2: -1, 3: 1}

# HUD
VIDAS_HUD = 5              # cuántos corazones se muestran
PUNTOS_POR_ENEMIGO = 50
TIEMPO_LIMITE_SEG = None   # pon por ejemplo 180 para cuenta regresiva
SEGUNDOS_ALERTA = 10       # el reloj parpadea en rojo en los últimos segundos

_FUENTES = {}


def es_capa_marcador(nombre):
    """Indica si una capa de tiles sirve como marcador de enemigos."""
    texto = (nombre or "").lower()
    return any(prefijo in texto for prefijo in PREFIJOS_MARCADOR)


def es_nombre_cofre(nombre):
    """Indica si una capa o grupo de Tiled es de cofres."""
    texto = (nombre or "").lower()
    return any(palabra in texto for palabra in PALABRAS_COFRE)


PALABRAS_PINCHOS = ("pincho", "spike", "trampa")


def es_nombre_pinchos(nombre):
    """Indica si una capa de Tiled es de pinchos (pincho, spikes, trampa...)."""
    texto = (nombre or "").lower()
    return any(palabra in texto for palabra in PALABRAS_PINCHOS)


def obtener_fuente(tamano):
    if tamano not in _FUENTES:
        _FUENTES[tamano] = pygame.font.SysFont("arial", tamano, bold=True)
    return _FUENTES[tamano]


def dibujar_barra(pantalla, x, y, ancho, alto, vida, vida_max):
    """Dibuja una barra de vida cuyo color cambia según la vida restante."""
    proporcion = max(0, min(1, vida / vida_max)) if vida_max > 0 else 0

    if proporcion > 0.5:
        color = (60, 200, 80)
    elif proporcion > 0.25:
        color = (230, 190, 40)
    else:
        color = (220, 50, 50)

    pygame.draw.rect(
        pantalla, (30, 30, 30),
        (x - 1, y - 1, ancho + 2, alto + 2)
    )
    pygame.draw.rect(pantalla, (90, 20, 20), (x, y, ancho, alto))

    if proporcion > 0:
        pygame.draw.rect(
            pantalla,
            color,
            (x, y, max(1, int(ancho * proporcion)), alto)
        )


class Mapa:
    """Carga el mapa de Tiled, lo dibuja y administra colisiones y rutas."""

    def __init__(self, ruta_tmx):
        self.ruta_tmx = Path(ruta_tmx)
        self.tmx = self._cargar_tmx()

        self.tilewidth = self.tmx.tilewidth
        self.tileheight = self.tmx.tileheight
        self.width = self.tmx.width
        self.height = self.tmx.height

        self.ancho = self.width * self.tilewidth
        self.alto = self.height * self.tileheight

        self.bloqueados = set()
        # Solo las celdas de la capa Prohibido: es lo único que frena al fuego.
        self.prohibidos = set()
        self._pasables = {}
        self._campos = {}
        self.caminables = set()
        self.teletransportadores = {}

        # Celdas de la capa "inicio": ahí aparece el jugador.
        self.inicio = set()

        # Rutas sacadas de los tiles de las capas recorridoenemigosN.
        # La llena obtener_puntos_spawn.
        self.rutas_tiles = {}

        self._diagnostico_tilesets()
        self.offsets = self._leer_offsets()
        self._capas_avisadas = set()
        self.superficie = self._renderizar()

    def _diagnostico_tilesets(self):
        """Imprime cada tileset del TMX para detectar imágenes que no cuadran."""
        try:
            root = ET.parse(self.ruta_tmx).getroot()

            for ts in root.iter("tileset"):
                imagen = ts.find("image")
                ancho = imagen.get("width") if imagen is not None else "?"
                alto = imagen.get("height") if imagen is not None else "?"
                fuente_img = imagen.get("source") if imagen is not None else "?"

                print(
                    f"[TILESET] firstgid={ts.get('firstgid')} "
                    f"nombre='{ts.get('name')}' source={ts.get('source')} "
                    f"tile={ts.get('tilewidth')}x{ts.get('tileheight')} "
                    f"columnas={ts.get('columns')} cantidad={ts.get('tilecount')} "
                    f"imagen={fuente_img} ({ancho}x{alto})"
                )
        except (OSError, ET.ParseError) as error:
            print(f"[AVISO] No se pudo leer los tilesets: {error}")

    def _leer_offsets(self):
        """Lee el desplazamiento (offsetx/offsety) de cada capa desde el TMX.

        pytmx no los aplica al dibujar, así que se guardan aparte y se
        usan en _renderizar. Es lo que mantiene cada pieza en su lugar.
        """
        offsets = {}

        try:
            root = ET.parse(self.ruta_tmx).getroot()

            for capa in root.iter("layer"):
                offsets[capa.get("name", "")] = (
                    float(capa.get("offsetx", 0) or 0),
                    float(capa.get("offsety", 0) or 0),
                )
        except (OSError, ET.ParseError, ValueError) as error:
            print(f"[AVISO] No se pudieron leer los offsets de las capas: {error}")

        con_offset = {n: o for n, o in offsets.items() if o != (0.0, 0.0)}
        print(f"[MAPA] {len(offsets)} capas, {len(con_offset)} con offset")

        return offsets

    def _cargar_tmx(self):
        """Carga el TMX sin offsets de capas que puedan causar problemas."""
        raw_text = self.ruta_tmx.read_text(encoding="utf-8")
        raw_text = re.sub(r'offsetx="[^"]+"', 'offsetx="0"', raw_text)
        raw_text = re.sub(r'offsety="[^"]+"', 'offsety="0"', raw_text)

        with tempfile.NamedTemporaryFile(
            "w",
            suffix=".tmx",
            delete=False,
            encoding="utf-8",
            dir=str(self.ruta_tmx.parent)
        ) as tmp_file:
            tmp_file.write(raw_text)
            tmp_path = tmp_file.name

        try:
            return pytmx.load_pygame(tmp_path)
        finally:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass

    def _gid_original(self, x, y, capa):
        gid = self.tmx.get_tile_gid(x, y, capa)
        return self.tmx.tiledgidmap.get(gid, gid)

    def _renderizar(self):
        """Dibuja las capas visibles y guarda las celdas bloqueadas."""
        superficie = pygame.Surface(
            (self.ancho, self.alto),
            pygame.SRCALPHA
        )
        capas_bloqueo = {"bloquear", "prohibido"}

        for i, capa in enumerate(self.tmx.layers):
            if not isinstance(capa, pytmx.TiledTileLayer):
                continue

            nombre_capa = (capa.name or "").lower().strip()
            es_capa_enemigos = es_capa_marcador(nombre_capa)
            es_capa_suelo = nombre_capa.startswith(PREFIJOS_SUELO)
            es_capa_inicio = nombre_capa.startswith(PREFIJOS_INICIO)
            es_capa_cofre = es_nombre_cofre(nombre_capa)
            es_capa_pinchos = es_nombre_pinchos(nombre_capa)
            es_capa_ruta = nombre_capa.startswith("ruta")

            # Desplazamiento de la capa en píxeles y en celdas.
            ox, oy = self.offsets.get(capa.name or "", (0.0, 0.0))
            ox, oy = int(round(ox)), int(round(oy))
            dx = round(ox / self.tilewidth)
            dy = round(oy / self.tileheight)

            # Opacidad de la capa (las nubes suelen ser semitransparentes).
            opacidad = getattr(capa, "opacity", 1.0)
            if opacidad is None:
                opacidad = 1.0

            if opacidad < 1.0:
                destino = pygame.Surface(
                    (self.ancho, self.alto),
                    pygame.SRCALPHA
                )
            else:
                destino = superficie

            for x, y, imagen in capa.tiles():
                gid = self._gid_original(x, y, i)

                if es_capa_suelo and gid != 0:
                    self.caminables.add((x + dx, y + dy))

                if es_capa_inicio and gid != 0:
                    self.inicio.add((x + dx, y + dy))

                # "tp1" y "tp2" teletransportan dentro del mismo mapa.
                # "tp" manda al mapa siguiente (ver MAPA_SIGUIENTE).
                if nombre_capa in ("tp1", "tp2", "tp", "siguientemapa") and gid != 0:
                    if nombre_capa not in self.teletransportadores:
                        self.teletransportadores[nombre_capa] = set()
                    self.teletransportadores[nombre_capa].add((x + dx, y + dy))

                if nombre_capa in capas_bloqueo and gid != 0:
                    self.bloqueados.add((x + dx, y + dy))

                if nombre_capa == "prohibido" and gid != 0:
                    self.prohibidos.add((x + dx, y + dy))

                # Celdas vacías o tiles con imagen que no se pudo cargar.
                if imagen is None:
                    if gid != 0:
                        print(
                            f"[AVISO] Tile sin imagen en capa "
                            f"'{nombre_capa}' ({x}, {y}), gid {gid}"
                        )
                    continue

                # Las capas de enemigos e inicio son marcadores y no se dibujan.
                if (
                    capa.visible
                    and not es_capa_enemigos
                    and not es_capa_inicio
                    and not es_capa_cofre
                    and not es_capa_ruta
                    and not es_capa_pinchos
                ):
                    ancho_img, alto_img = imagen.get_size()

                    # Tiled apoya cada tile por su esquina inferior izquierda.
                    # Si el tile es más alto que la cuadrícula, crece hacia
                    # arriba. pytmx no lo hace solo, por eso se calcula aquí.
                    px = x * self.tilewidth + ox
                    py = (y + 1) * self.tileheight - alto_img + oy

                    if (
                        (ancho_img != self.tilewidth
                         or alto_img != self.tileheight)
                        and nombre_capa not in self._capas_avisadas
                    ):
                        self._capas_avisadas.add(nombre_capa)
                        print(
                            f"[MAPA] Capa '{nombre_capa}' usa tiles de "
                            f"{ancho_img}x{alto_img} sobre una cuadrícula de "
                            f"{self.tilewidth}x{self.tileheight}"
                        )

                    destino.blit(imagen, (px, py))

            if destino is not superficie:
                destino.set_alpha(int(opacidad * 255))
                superficie.blit(destino, (0, 0))

        return superficie

    def es_caminable(self, rect):
        """Comprueba si la hitbox puede ocupar esa zona del mapa.

        Se usa para los enemigos: no pueden salirse del suelo.
        """
        hitbox = rect.inflate(-26, -20)

        izq = max(0, hitbox.left // self.tilewidth)
        der = min(self.width - 1, (hitbox.right - 1) // self.tilewidth)
        arr = max(0, hitbox.top // self.tileheight)
        aba = min(self.height - 1, (hitbox.bottom - 1) // self.tileheight)

        for ty in range(arr, aba + 1):
            for tx in range(izq, der + 1):
                if (tx, ty) in self.bloqueados:
                    return False

                if (
                    not SOLO_PROHIBIDO
                    and self.caminables
                    and (tx, ty) not in self.caminables
                ):
                    return False

        return True

    def puede_moverse(self, rect):
        return self.es_caminable(rect)

    def pisa_bloqueo(self, rect):
        """True si la hitbox toca una capa de bloqueo (paredes)."""
        hitbox = rect.inflate(-26, -20)

        izq = max(0, hitbox.left // self.tilewidth)
        der = min(self.width - 1, (hitbox.right - 1) // self.tilewidth)
        arr = max(0, hitbox.top // self.tileheight)
        aba = min(self.height - 1, (hitbox.bottom - 1) // self.tileheight)

        for ty in range(arr, aba + 1):
            for tx in range(izq, der + 1):
                if (tx, ty) in self.bloqueados:
                    return True

        return False

    def pisa_bloqueo_pies(self, rect):
        """True si los pies del jugador tocan la capa Prohibido.

        Usa una hitbox pequeña en los pies para que el personaje no se
        atore con paredes que visualmente todavía están lejos.
        """
        pies = pygame.Rect(
            0, 0, max(8, rect.width // 3), max(8, rect.height // 6)
        )
        pies.midbottom = rect.midbottom

        izq = max(0, pies.left // self.tilewidth)
        der = min(self.width - 1, (pies.right - 1) // self.tilewidth)
        arr = max(0, pies.top // self.tileheight)
        aba = min(self.height - 1, (pies.bottom - 1) // self.tileheight)

        for ty in range(arr, aba + 1):
            for tx in range(izq, der + 1):
                if (tx, ty) in self.bloqueados:
                    return True

        return False

    def pisa_suelo(self, rect):
        """True si los pies del jugador están sobre alguna capa de suelo."""
        pie_x = rect.centerx // self.tilewidth
        pie_y = (rect.bottom - 4) // self.tileheight
        return (pie_x, pie_y) in self.caminables

    def pisa_tp(self, rect):
        """True si los pies del jugador están sobre la capa 'tp'."""
        # Si el mapa tiene capa "siguientemapa" esa es la salida,
        # si no, se usa la capa "tp".
        celdas = (
            self.teletransportadores.get("siguientemapa")
            or self.teletransportadores.get("tp")
        )

        if not celdas:
            return False

        pie_x = rect.centerx // self.tilewidth
        pie_y = (rect.bottom - 4) // self.tileheight
        return (pie_x, pie_y) in celdas

    def punto_bloqueado(self, x, y):
        """Indica si una bala chocaría con una pared o saldría del mapa."""
        if x < 0 or y < 0 or x >= self.ancho or y >= self.alto:
            return True

        return (
            int(x) // self.tilewidth,
            int(y) // self.tileheight
        ) in self.bloqueados

    def rect_libre(self, rect):
        """True si el rect cabe dentro del mapa sin tocar Prohibido ni bloqueos."""
        if (
            rect.left < 0 or rect.top < 0
            or rect.right > self.ancho or rect.bottom > self.alto
        ):
            return False

        izq = rect.left // self.tilewidth
        der = (rect.right - 1) // self.tilewidth
        arr = rect.top // self.tileheight
        aba = (rect.bottom - 1) // self.tileheight

        for ty in range(arr, aba + 1):
            for tx in range(izq, der + 1):
                if (tx, ty) in self.bloqueados:
                    return False

        return True

    def celdas_pasables(self, tam):
        """Celdas donde cabe, sin tocar paredes, un cuerpo del tamaño "tam"."""
        if tam in self._pasables:
            return self._pasables[tam]

        ancho, alto = tam
        celdas = set()

        for cx in range(self.width):
            for cy in range(self.height):
                zona = pygame.Rect(0, 0, ancho, alto)
                zona.center = (
                    int((cx + 0.5) * self.tilewidth),
                    int((cy + 0.5) * self.tileheight)
                )

                if self.rect_libre(zona):
                    celdas.add((cx, cy))

        self._pasables[tam] = celdas
        return celdas

    def linea_libre_caja(self, tam, a, b, paso=14):
        """True si un cuerpo del tamaño "tam" puede ir de a a b sin chocar."""
        ancho, alto = tam
        distancia = math.hypot(b[0] - a[0], b[1] - a[1])
        pasos = max(1, int(distancia // paso))

        for i in range(pasos + 1):
            t = i / pasos
            zona = pygame.Rect(0, 0, ancho, alto)
            zona.center = (
                int(a[0] + (b[0] - a[0]) * t),
                int(a[1] + (b[1] - a[1]) * t)
            )

            if not self.rect_libre(zona):
                return False

        return True

    def campo_distancias(self, tam, meta):
        """Distancia en celdas hasta "meta" desde cada celda por donde cabe un
        cuerpo del tamaño "tam". Sirve para rodear paredes. Se guarda el
        último cálculo y solo se repite cuando "meta" cambia de celda."""
        guardado = self._campos.get(tam)

        if guardado and guardado[0] == meta:
            return guardado[1]

        pasables = self.celdas_pasables(tam)
        semillas = [
            (meta[0] + dx, meta[1] + dy)
            for dx in (-1, 0, 1) for dy in (-1, 0, 1)
            if (meta[0] + dx, meta[1] + dy) in pasables
        ]

        distancias = {c: 0 for c in semillas}
        cola = deque(semillas)

        while cola:
            actual = cola.popleft()
            d = distancias[actual]

            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    if not dx and not dy:
                        continue

                    vecino = (actual[0] + dx, actual[1] + dy)

                    if vecino in distancias or vecino not in pasables:
                        continue

                    # No cortar esquinas en diagonal.
                    if dx and dy and (
                        (actual[0] + dx, actual[1]) not in pasables
                        or (actual[0], actual[1] + dy) not in pasables
                    ):
                        continue

                    distancias[vecino] = d + 1
                    cola.append(vecino)

        self._campos[tam] = (meta, distancias)
        return distancias

    def punto_prohibido(self, x, y):
        """True si el punto toca la capa Prohibido o sale del mapa.

        Las bolas de fuego pasan por cualquier otra capa de Tiled.
        """
        if x < 0 or y < 0 or x >= self.ancho or y >= self.alto:
            return True

        return (
            int(x) // self.tilewidth,
            int(y) // self.tileheight
        ) in self.prohibidos

    def obtener_posicion_inicial(self):
        """Devuelve el centro de la capa "inicio" (o un respaldo)."""
        if self.inicio:
            cx = sum(x for x, _ in self.inicio) / len(self.inicio)
            cy = sum(y for _, y in self.inicio) / len(self.inicio)
            x, y = min(
                self.inicio,
                key=lambda c: math.hypot(c[0] - cx, c[1] - cy)
            )
            return ((x + 0.5) * self.tilewidth, (y + 0.5) * self.tileheight)

        # También acepta un grupo de objetos llamado "inicio".
        for grupo in getattr(self.tmx, "objectgroups", []):
            if (getattr(grupo, "name", "") or "").lower().startswith("inicio"):
                for obj in grupo:
                    if getattr(obj, "x", None) is not None:
                        return (
                            obj.x + float(obj.width or 0) / 2,
                            obj.y + float(obj.height or 0) / 2
                        )

        print("[AVISO] El mapa no tiene capa 'inicio', se usa un respaldo.")

        candidatos = sorted(
            self.caminables,
            key=lambda p: math.hypot(p[0] * self.tilewidth - 0, p[1] * self.tileheight - 0)
        )
        if candidatos:
            x, y = candidatos[0]
            return ((x + 0.5) * self.tilewidth, (y + 0.5) * self.tileheight)
        # Sin capa de inicio ni suelo: abajo al centro (por donde suele ir la puerta).
        return (self.ancho / 2, self.alto - 3 * self.tileheight)

    def obtener_rutas_patrol(self):
        """
        Lee las rutas desde grupos de objetos de Tiled.
        El nombre del grupo debe contener 'patrulla' o 'patrol'.
        Cada objeto se interpreta como un waypoint.
        Conviene usar un grupo de objetos por ruta, por ejemplo
        'Patrulla Ejercicio 2' y 'Patrulla Ejercicio 3'.
        """
        rutas = {}

        capas = (
            list(getattr(self.tmx, "objectgroups", []))
            + list(getattr(self.tmx, "layers", []))
        )

        for capa in capas:
            nombre = getattr(capa, "name", "") or ""
            if not nombre:
                continue

            nombre_lower = nombre.lower()
            if "patrulla" not in nombre_lower and "patrol" not in nombre_lower:
                continue

            puntos = []
            objetos = getattr(capa, "objects", [])

            for obj in objetos:
                if getattr(obj, "x", None) is None:
                    continue

                ancho = float(getattr(obj, "width", 0) or 0)
                alto = float(getattr(obj, "height", 0) or 0)

                puntos.append((
                    float(obj.x + ancho / 2),
                    float(obj.y + alto / 2)
                ))

            if puntos:
                rutas[nombre] = puntos

        # Respaldo: leer directamente el archivo TMX si pytmx no devolvió rutas.
        if rutas:
            return rutas

        try:
            root = ET.parse(self.ruta_tmx).getroot()

            for capa in root.findall(".//objectgroup"):
                nombre = capa.get("name", "") or ""
                nombre_lower = nombre.lower()

                if (
                    "patrulla" not in nombre_lower
                    and "patrol" not in nombre_lower
                ):
                    continue

                puntos = []

                for obj in capa.findall("object"):
                    x = float(obj.get("x", 0) or 0)
                    y = float(obj.get("y", 0) or 0)
                    ancho = float(obj.get("width", 0) or 0)
                    alto = float(obj.get("height", 0) or 0)

                    puntos.append((x + ancho / 2, y + alto / 2))

                if puntos:
                    rutas[nombre] = puntos

        except (OSError, ET.ParseError, ValueError) as error:
            print(f"[AVISO] No se pudieron leer las rutas de patrulla: {error}")

        return rutas

    def _centro_capa(self, nombre_capa):
        celdas = self.teletransportadores.get(nombre_capa, set())
        if not celdas:
            return None

        cx = sum(x for x, _ in celdas) / len(celdas)
        cy = sum(y for _, y in celdas) / len(celdas)
        return (
            int((cx + 0.5) * self.tilewidth),
            int((cy + 0.5) * self.tileheight)
        )

    def actualizar_teletransportadores(self, rect):
        """Si el jugador pisa TP1, lo coloca en el centro de TP2."""
        centro_x = rect.centerx // self.tilewidth
        centro_y = rect.centery // self.tileheight

        if (centro_x, centro_y) in self.teletransportadores.get("tp1", set()):
            return self._centro_capa("tp2")

        return None


def tipo_enemigo_por_capa(nombre_capa):
    """Determina el tipo de enemigo por el nombre de la capa de Tiled."""
    texto = (nombre_capa or "").lower()

    for tipo in TIPOS_ENEMIGOS:
        if tipo.lower() in texto:
            return tipo

    match = re.search(r"(\d+)", texto)
    numero = int(match.group(1)) if match else 1

    return TIPOS_ENEMIGOS[(numero - 1) % len(TIPOS_ENEMIGOS)]


def obtener_ejercicio_por_nombre(nombre):
    """Obtiene el número de ejercicio indicado en el nombre de una capa."""
    texto = (
        (nombre or "")
        .lower()
        .replace(" ", "")
        .replace("_", "")
        .replace("-", "")
    )

    if "ejercicio3" in texto:
        return 3
    if "ejercicio2" in texto:
        return 2
    if "ejercicio1" in texto:
        return 1

    # Si el nombre es "recorridoenemigos N", el número decide el ejercicio.
    match = re.search(r"(\d+)", texto)

    if match:
        numero = int(match.group(1))
        return EJERCICIO_POR_CAPA.get(numero, (numero - 1) % 3 + 1)

    # Si el nombre no especifica ejercicio, se utiliza el ejercicio 1.
    return 1


def agrupar_tiles(posiciones):
    """Agrupa tiles enemigos conectados para tratarlos como un marcador."""
    pendientes = set(posiciones)
    grupos = []

    while pendientes:
        inicio = pendientes.pop()
        grupo = [inicio]
        pila = [inicio]

        while pila:
            cx, cy = pila.pop()

            for vecino in (
                (cx + 1, cy),
                (cx - 1, cy),
                (cx, cy + 1),
                (cx, cy - 1)
            ):
                if vecino in pendientes:
                    pendientes.remove(vecino)
                    grupo.append(vecino)
                    pila.append(vecino)

        grupos.append(grupo)

    return grupos


def ruta_desde_tiles(grupo, tw, th, cantidad):
    """Convierte los tiles de un recorrido en waypoints ordenados.

    Se ordenan a lo largo del eje más largo de la tira de tiles y se
    reparten "cantidad" puntos de forma pareja.
    """
    centros = [((x + 0.5) * tw, (y + 0.5) * th) for x, y in grupo]

    ancho = max(c[0] for c in centros) - min(c[0] for c in centros)
    alto = max(c[1] for c in centros) - min(c[1] for c in centros)
    eje = 0 if ancho >= alto else 1

    centros.sort(key=lambda c: c[eje])

    if len(centros) <= cantidad or cantidad < 2:
        return centros

    paso = (len(centros) - 1) / (cantidad - 1)
    return [centros[round(i * paso)] for i in range(cantidad)]


def obtener_puntos_spawn(mapa):
    """Lee marcadores de aparición de enemigos desde las capas de Tiled."""
    puntos = []

    for capa in mapa.tmx.layers:
        if not isinstance(capa, pytmx.TiledTileLayer):
            continue

        nombre = capa.name or ""
        nombre_lower = nombre.lower()

        if not es_capa_marcador(nombre_lower):
            continue

        posiciones = [
            (x, y)
            for x, y, gid in capa.iter_data()
            if gid != 0
        ]

        if not posiciones:
            continue

        tipo = tipo_enemigo_por_capa(nombre)
        ejercicio = obtener_ejercicio_por_nombre(nombre)

        for grupo in agrupar_tiles(posiciones):
            centro_x = sum(x for x, _ in grupo) / len(grupo)
            centro_y = sum(y for _, y in grupo) / len(grupo)

            x_px = (centro_x + 0.5) * mapa.tilewidth
            y_px = (centro_y + 0.5) * mapa.tileheight

            # Ruta formada por los mismos tiles pintados en la capa.
            cantidad = (
                PUNTOS_RUTA_EJERCICIO_2
                if ejercicio == 2
                else PUNTOS_RUTA_EJERCICIO_3
            )
            mapa.rutas_tiles[(round(x_px), round(y_px), nombre)] = (
                ruta_desde_tiles(
                    grupo, mapa.tilewidth, mapa.tileheight, cantidad
                )
            )

            puntos.append((
                x_px,
                y_px,
                tipo,
                nombre,
                ejercicio
            ))

    return puntos


def _normalizar(texto):
    return (
        (texto or "")
        .lower()
        .replace(" ", "")
        .replace("_", "")
        .replace("-", "")
    )


def linea_libre(mapa, a, b, paso=8):
    """Comprueba que entre dos puntos no haya paredes."""
    distancia = math.hypot(b[0] - a[0], b[1] - a[1])
    pasos = max(1, int(distancia // paso))

    for i in range(pasos + 1):
        t = i / pasos
        px = a[0] + (b[0] - a[0]) * t
        py = a[1] + (b[1] - a[1]) * t

        if mapa.punto_bloqueado(px, py):
            return False

    return True


def ruta_cercana(puntos, x, y, cantidad, mapa=None):
    """
    Cuando la capa "Patrulla" no está separada por ejercicio, toma los
    puntos de Tiled más cercanos al marcador y los ordena formando un
    recorrido. Si se recibe el mapa, solo encadena puntos que se pueden
    alcanzar en línea recta sin chocar con paredes.
    """
    # Solo se usan los puntos de la zona del marcador, si alcanzan.
    cercanos = [
        p for p in puntos
        if math.hypot(p[0] - x, p[1] - y) <= RADIO_MAX_RUTA
    ]

    if len(cercanos) >= min(3, len(puntos)):
        puntos = cercanos

    ordenados = sorted(
        puntos,
        key=lambda p: math.hypot(p[0] - x, p[1] - y)
    )

    simple = _encadenar(ordenados[:cantidad])

    if mapa is None or not ordenados:
        return simple

    # Primer punto: el más cercano al que se llega sin paredes.
    primero = next(
        (p for p in ordenados if linea_libre(mapa, (x, y), p)),
        ordenados[0]
    )

    ruta = [primero]
    restantes = [p for p in ordenados if p != primero]

    while len(ruta) < cantidad:
        ultimo = ruta[-1]
        visibles = [
            p for p in restantes
            if linea_libre(mapa, ultimo, p)
        ]

        if not visibles:
            break

        siguiente = min(
            visibles,
            key=lambda p: math.hypot(p[0] - ultimo[0], p[1] - ultimo[1])
        )
        restantes.remove(siguiente)
        ruta.append(siguiente)

    # Si no alcanzan los puntos, se usa la ruta simple.
    if len(ruta) < min(3, cantidad, len(puntos)):
        return simple

    return ruta


def _encadenar(pendientes):
    """Ordena los puntos formando un recorrido por vecino más cercano."""
    pendientes = list(pendientes)

    if not pendientes:
        return []

    ruta = [pendientes.pop(0)]

    while pendientes:
        ultimo = ruta[-1]
        siguiente = min(
            pendientes,
            key=lambda p: math.hypot(p[0] - ultimo[0], p[1] - ultimo[1])
        )
        pendientes.remove(siguiente)
        ruta.append(siguiente)

    return ruta


def buscar_ruta_patrol(rutas_patrol, ejercicio, nombre_capa, tipo, x, y, mapa=None):

    nombre_capa_normalizado = _normalizar(nombre_capa)

    candidatas = [
        puntos
        for nombre_ruta, puntos in rutas_patrol.items()
        if f"ejercicio{ejercicio}" in _normalizar(nombre_ruta)
    ]

    if candidatas:
        return min(
            candidatas,
            key=lambda ruta: min(
                math.hypot(px - x, py - y) for px, py in ruta
            )
        )

    # Después se busca una coincidencia con el nombre completo de la capa.
    for nombre_ruta, puntos in rutas_patrol.items():
        nombre_normalizado = _normalizar(nombre_ruta)

        if nombre_capa_normalizado and nombre_capa_normalizado in nombre_normalizado:
            return puntos

    # Luego se busca el nombre del tipo de enemigo.
    for nombre_ruta, puntos in rutas_patrol.items():
        if tipo.lower() in nombre_ruta.lower():
            return puntos

    # Por último, con una sola capa "Patrulla" general, se usan los puntos
    # dibujados en Tiled que queden más cerca del marcador.
    todos = [p for puntos in rutas_patrol.values() for p in puntos]

    if todos:
        cantidad = (
            PUNTOS_RUTA_EJERCICIO_2
            if ejercicio == 2
            else PUNTOS_RUTA_EJERCICIO_3
        )
        return ruta_cercana(todos, x, y, cantidad, mapa)

    return None


def generar_oleada(mapa, puntos, oleada, jugador=None):
    """Crea enemigos y configura el ejercicio de patrullaje correspondiente."""
    enemigos = []
    cantidad = min(ENEMIGOS_POR_MARCADOR + oleada, MAX_POR_MARCADOR)
    rutas_patrol = mapa.obtener_rutas_patrol()

    for x, y, tipo_base, nombre, ejercicio in puntos:
        for i in range(cantidad):
            if len(enemigos) >= MAX_ENEMIGOS:
                return enemigos

            tipo = tipo_base if i == 0 else random.choice(TIPOS_ENEMIGOS)

            # La fábrica crea la clase correcta desde enemy_patrol.py.
            enemigo = crear_enemy_por_ejercicio(
                ejercicio=ejercicio,
                x=x,
                y=y,
                tipo=tipo,
                nombre_capa=nombre,
                nivel=oleada
            )

            # Activa la búsqueda de camino para rodear paredes.
            enemigo.configurar_navegacion(
                mapa.tilewidth,
                (mapa.ancho, mapa.alto)
            )

            # Elegir una posición aleatoria válida antes de configurar la ruta.
            posicion_valida = False

            for _ in range(60):
                ex = x + random.randint(-80, 80)
                ey = y + random.randint(-80, 80)

                enemigo.colocar(ex, ey)

                if not mapa.es_caminable(enemigo.rect):
                    continue

                if jugador and math.hypot(
                    ex - jugador.rect.centerx,
                    ey - jugador.rect.centery
                ) < 150:
                    continue

                posicion_valida = True
                break

            if not posicion_valida:
                enemigo.colocar(x, y)

            ruta = buscar_ruta_patrol(
                rutas_patrol,
                ejercicio,
                nombre,
                tipo,
                x,
                y,
                mapa
            )

            # Si el mapa no trae objetos "Patrulla", se usa la ruta formada
            # por los tiles pintados en la capa recorridoenemigosN.
            if not ruta:
                ruta = mapa.rutas_tiles.get((round(x), round(y), nombre))

            if i == 0:
                print(
                    f"[RUTA] {nombre}: tipo {ejercicio}, "
                    f"{len(ruta) if ruta else 0} puntos de Tiled cerca"
                )

            if ejercicio == 1:
                # EJERCICIO 1: patrulla horizontal o vertical entre dos puntos.
                numero = re.search(r"(\d+)", nombre)
                numero = int(numero.group(1)) if numero else None

                if "vertical" in nombre.lower():
                    eje = "vertical"
                elif "horizontal" in nombre.lower():
                    eje = "horizontal"
                else:
                    eje = EJE_POR_CAPA.get(numero, EJE_EJERCICIO_1)

                enemigo.configurar_patrol_segmento(
                    axis=eje,
                    distance=DISTANCIA_EJERCICIO_1,
                    colision=mapa.es_caminable
                )

            elif ejercicio == 2:
                # EJERCICIO 2: recorre una ruta de tres o más puntos de Tiled.
                if ruta and len(ruta) >= 3:
                    enemigo.configurar_patrol_waypoints(ruta)
                    # Empieza por el waypoint más cercano a su posición.
                    enemigo.patrulla_index = enemigo._waypoint_mas_cercano()
                else:
                    print(
                        f"[AVISO] El marcador '{nombre}' es del ejercicio 2, "
                        "pero no se encontró una ruta de al menos 3 puntos. "
                        "Se usará una patrulla horizontal como respaldo."
                    )
                    enemigo.configurar_patrol_segmento(
                        axis="horizontal",
                        distance=DISTANCIA_EJERCICIO_1,
                        colision=mapa.es_caminable
                    )

                # La velocidad del recorrido es configurable.
                enemigo.velocidad_patrol = float(VELOCIDAD_EJERCICIO_2)

            elif ejercicio == 3:
                # EJERCICIO 3: patrulla, persigue y regresa a su ruta.
                if ruta and len(ruta) >= 2:
                    enemigo.configurar_patrol_waypoints(ruta)
                    # Empieza por el waypoint más cercano a su posición.
                    enemigo.patrulla_index = enemigo._waypoint_mas_cercano()
                else:
                    print(
                        f"[AVISO] No se encontró una ruta para el ejercicio 3 "
                        f"en el marcador '{nombre}'. Se usará una ruta local."
                    )
                    enemigo.configurar_patrol_segmento(
                        axis="horizontal",
                        distance=DISTANCIA_EJERCICIO_1,
                        colision=mapa.es_caminable
                    )

                indice_inicial = enemigo.patrulla_index

                enemigo.configurar_patrol_estado(
                    radio_vision=RADIO_VISION_EJERCICIO_3,
                    radio_perdida=RADIO_PERDIDA_EJERCICIO_3,
                    velocidad_patrol=VELOCIDAD_PATROL_EJERCICIO_3,
                    velocidad_persecucion=VELOCIDAD_PERSECUCION_EJERCICIO_3
                )

                # configurar_patrol_estado reinicia el índice, se vuelve a poner.
                enemigo.patrulla_index = indice_inicial

            enemigos.append(enemigo)

    return enemigos


def separar_enemigos(enemigos, mapa):
    """Evita que los enemigos vivos se amontonen en el mismo punto."""
    vivos = [e for e in enemigos if not e.muerto and not isinstance(e, Jefe)]

    for i, a in enumerate(vivos):
        for b in vivos[i + 1:]:
            dx = b.pos_x - a.pos_x
            dy = b.pos_y - a.pos_y
            distancia = math.hypot(dx, dy)

            if distancia >= 30:
                continue

            if distancia == 0:
                dx, dy, distancia = random.choice([-1, 1]), random.choice([-1, 1]), 1.4

            empuje = (30 - distancia) / 2 * 0.5
            ux, uy = dx / distancia, dy / distancia

            for enemigo, signo in ((a, -1), (b, 1)):
                nx = enemigo.pos_x + ux * empuje * signo
                ny = enemigo.pos_y + uy * empuje * signo

                rect = enemigo.rect.copy()
                rect.center = (round(nx), round(ny))

                if isinstance(enemigo, Criatura):
                    cabe = mapa.rect_libre(Criatura.hitbox_de(rect))
                else:
                    cabe = mapa.es_caminable(rect)

                if cabe:
                    enemigo.pos_x = nx
                    enemigo.pos_y = ny
                    enemigo.rect.center = (round(nx), round(ny))


def mover_balas(balas, enemigos, mapa):
    """Mueve las balas en pasos pequeños para detectar paredes y enemigos."""
    for bala in balas:
        for _ in range(3):
            if not bala.viva:
                break

            bala.avanzar(1 / 3)

            if mapa.punto_bloqueado(bala.x, bala.y):
                bala.viva = False
                break

            for enemigo in enemigos:
                if enemigo.muerto:
                    continue

                if bala.rect.colliderect(enemigo.hitbox):
                    enemigo.recibir_dano(bala.dano)
                    bala.viva = False
                    break

    return [bala for bala in balas if bala.viva]


def rect_pies(rect):
    """Rectángulo pequeño en los pies del jugador."""
    pies = pygame.Rect(
        0, 0, max(8, rect.width // 3), max(8, rect.height // 6)
    )
    pies.midbottom = rect.midbottom
    return pies


def rect_cuerpo(rect):
    """Zona del cuerpo del jugador que recibe daño de las bolas de fuego."""
    cuerpo = pygame.Rect(
        0, 0, max(12, rect.width // 3), max(12, rect.height // 2)
    )
    cuerpo.midbottom = rect.midbottom
    return cuerpo


def camino_de_tiles(grupo):
    """Ordena los tiles de una ruta pintada en Tiled formando un camino.

    Busca los dos extremos más alejados del grupo de tiles conectados y
    devuelve el camino entre ellos, de izquierda a derecha.
    """
    celdas = set(grupo)

    def recorrer(inicio):
        padres = {inicio: None}
        cola = deque([inicio])
        ultimo = inicio

        while cola:
            actual = cola.popleft()
            ultimo = actual
            x, y = actual

            for vecino in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if vecino in celdas and vecino not in padres:
                    padres[vecino] = actual
                    cola.append(vecino)

        return ultimo, padres

    extremo, _ = recorrer(min(celdas))
    otro, padres = recorrer(extremo)

    camino = []
    actual = otro

    while actual is not None:
        camino.append(actual)
        actual = padres[actual]

    # El inicio queda del lado izquierdo (o arriba si están alineados).
    if (camino[0][0], camino[0][1]) > (camino[-1][0], camino[-1][1]):
        camino.reverse()

    return camino


class BolaFuego:
    """Bola de fuego que recorre una ruta de ida y vuelta y daña al tocar."""

    def __init__(self, puntos, acumulado, s, direccion, velocidad=None,
                 giro_seg=None):
        self.puntos = puntos
        self.acum = acumulado
        self.largo = acumulado[-1]
        self.s = float(s)          # distancia recorrida sobre la ruta
        self.dir = direccion       # 1 hacia el final (derecha), -1 al inicio
        self.velocidad = (
            float(velocidad) if velocidad is not None else VELOCIDAD_BOLA_FUEGO
        )
        self.giro_seg = giro_seg
        self.choque_cd = 0
        self.radio = 10
        self.contador = 0
        self.ux, self.uy = float(direccion), 0.0
        self.x = 0.0
        self.y = 0.0
        self.rect = pygame.Rect(0, 0, self.radio * 2, self.radio * 2)
        self._colocar()

    def _colocar(self):
        if len(self.puntos) == 1:
            self.x, self.y = self.puntos[0]
        else:
            i = bisect.bisect_right(self.acum, self.s) - 1
            i = max(0, min(i, len(self.puntos) - 2))
            tramo = self.acum[i + 1] - self.acum[i]
            t = (self.s - self.acum[i]) / tramo if tramo > 0 else 0.0
            x0, y0 = self.puntos[i]
            x1, y1 = self.puntos[i + 1]
            self.x = x0 + (x1 - x0) * t
            self.y = y0 + (y1 - y0) * t

        self.rect.center = (round(self.x), round(self.y))

    def actualizar(self):
        antes_x, antes_y = self.x, self.y

        self.s += self.dir * self.velocidad
        self.contador += 1

        # Giro por tiempo (opcional): si giro_seg es None, la bola
        # solo da la vuelta al llegar a un extremo de la ruta.
        if (
            self.giro_seg
            and self.contador >= int(self.giro_seg * const.FPS)
        ):
            self.dir = -self.dir
            self.contador = 0

        # Al llegar a un extremo de la ruta, también da la vuelta.
        if self.s <= 0:
            self.s = 0.0
            self.dir = 1
            self.contador = 0
        elif self.s >= self.largo:
            self.s = self.largo
            self.dir = -1
            self.contador = 0

        self._colocar()

        # Dirección real del movimiento, para dibujar la cola.
        dx, dy = self.x - antes_x, self.y - antes_y
        largo = math.hypot(dx, dy)

        if largo > 0.01:
            self.ux, self.uy = dx / largo, dy / largo

    def dibujar(self, pantalla, camara_x, camara_y):
        px = int(self.x - camara_x)
        py = int(self.y - camara_y)
        parpadeo = (pygame.time.get_ticks() // 80) % 3
        r = self.radio + parpadeo

        # Cola de fuego hacia atrás.
        for k in range(1, 4):
            pygame.draw.circle(
                pantalla,
                (255, 110 + k * 20, 20),
                (int(px - self.ux * k * 8), int(py - self.uy * k * 8)),
                max(2, r - k * 3)
            )

        pygame.draw.circle(pantalla, (255, 90, 20), (px, py), r)
        pygame.draw.circle(pantalla, (255, 180, 40), (px, py), int(r * 0.7))
        pygame.draw.circle(pantalla, (255, 240, 160), (px, py), int(r * 0.35))


def obtener_bolas_fuego(mapa, evitar=None, nombre_mapa=""):
    """Crea las bolas de fuego de las capas que empiezan con 'ruta'.

    Cada bola sigue el camino que pintaste con tiles en la capa. La
    cantidad depende del largo de la ruta (una bola cada
    DISTANCIA_ENTRE_BOLAS píxeles), se reparten con algo de dispersión,
    cada una con su propia velocidad, y alternan sentido para cruzarse.

    "evitar" es un punto (x, y), normalmente el inicio del jugador: no
    nacen bolas dentro de RADIO_SEGURO_INICIO de ese punto.
    """
    bolas = []
    extra = nombre_mapa in MAPAS_FUEGO_EXTRA
    tw, th = mapa.tilewidth, mapa.tileheight

    for capa in mapa.tmx.layers:
        if not isinstance(capa, pytmx.TiledTileLayer):
            continue

        nombre = (capa.name or "").lower().strip()

        if not nombre.startswith("ruta"):
            continue

        posiciones = [
            (x, y) for x, y, gid in capa.iter_data() if gid != 0
        ]

        if not posiciones:
            continue

        match = re.search(r"(\d+)", nombre)
        numero = int(match.group(1)) if match else 1
        direccion = DIRECCION_INICIAL_RUTA.get(
            numero, 1 if numero % 2 else -1
        )

        for grupo in agrupar_tiles(posiciones):
            camino = camino_de_tiles(grupo)
            puntos = [((x + 0.5) * tw, (y + 0.5) * th) for x, y in camino]

            acumulado = [0.0]
            for a, b in zip(puntos, puntos[1:]):
                acumulado.append(
                    acumulado[-1] + math.hypot(b[0] - a[0], b[1] - a[1])
                )

            largo = acumulado[-1]

            if not extra:
                # Mapas normales: bolas parejas y giro por tiempo, como antes.
                for k in range(BOLAS_POR_RUTA):
                    s = largo * (k + 0.5) / BOLAS_POR_RUTA
                    bolas.append(BolaFuego(
                        puntos, acumulado, s, direccion,
                        giro_seg=TIEMPO_GIRO_BOLA_BASICO_SEG
                    ))
                continue

            # Más ruta, más bolas (con mínimo y máximo).
            cantidad = max(
                MIN_BOLAS_POR_RUTA,
                min(MAX_BOLAS_POR_RUTA, round(largo / DISTANCIA_ENTRE_BOLAS))
            )
            espacio = largo / cantidad if cantidad else largo

            for k in range(cantidad):
                # Punto base repartido parejo y luego movido al azar un poco.
                base = espacio * (k + 0.5)
                desvio = random.uniform(-1, 1) * DISPERSION_BOLAS * espacio
                s = max(0.0, min(largo, base + desvio))

                # Si nace muy cerca del inicio del jugador, se omite.
                bola_x, bola_y = puntos[0]
                if len(puntos) > 1:
                    probe = BolaFuego(puntos, acumulado, s, direccion)
                    bola_x, bola_y = probe.x, probe.y

                if evitar is not None and math.hypot(
                    bola_x - evitar[0], bola_y - evitar[1]
                ) < RADIO_SEGURO_INICIO:
                    continue

                # Sentido: alterna para que las bolas se crucen en la ruta.
                if ALTERNAR_DIRECCION_BOLAS and k % 2 == 1:
                    sentido = -direccion
                else:
                    sentido = direccion

                # Velocidad propia de cada bola.
                factor = 1 + random.uniform(
                    -VARIACION_VELOCIDAD_BOLA, VARIACION_VELOCIDAD_BOLA
                )
                velocidad = VELOCIDAD_BOLA_FUEGO * factor

                bolas.append(
                    BolaFuego(
                        puntos, acumulado, s, sentido, velocidad,
                        giro_seg=TIEMPO_GIRO_BOLA_SEG
                    )
                )

    de_ruta = len(bolas)
    if extra:
        bolas.extend(obtener_bolas_libres(mapa, evitar, bolas, nombre_mapa))

    print(
        f"[FUEGO] {len(bolas)} bolas de fuego en el mapa "
        f"({de_ruta} en rutas, {len(bolas) - de_ruta} libres)"
    )

    # Aviso por filas de sectores (de arriba hacia abajo) para comprobar que
    # ninguna zona del mapa se queda sin fuego.
    if extra:
        filas = {}
        for bola in bolas[de_ruta:]:
            fila = int(bola.y) // SECTOR_BOLAS_PX
            filas[fila] = filas.get(fila, 0) + 1
        print(f"[FUEGO] libres por fila de sectores: {dict(sorted(filas.items()))}")
    return bolas


class BolaFuegoLibre(BolaFuego):
    """Bola de fuego que va en línea recta y rebota con las paredes."""

    def __init__(self, mapa, x, y, vx, vy):
        self.mapa = mapa
        self.x = float(x)
        self.y = float(y)
        self.vx = float(vx)
        self.vy = float(vy)
        self.radio = 10
        self.contador = 0
        self.choque_cd = 0

        largo = math.hypot(self.vx, self.vy) or 1.0
        self.ux, self.uy = self.vx / largo, self.vy / largo

        self.rect = pygame.Rect(0, 0, self.radio * 2, self.radio * 2)
        self.rect.center = (round(self.x), round(self.y))

    def _desviar(self, bloq_x, bloq_y):
        """Gira un poco la dirección después de rebotar en una pared.

        bloq_x y bloq_y son el sentido (-1, 0 o 1) en el que estaba la pared
        que se tocó. Después de girar se comprueba que la bola no quede
        apuntando de nuevo hacia esa pared.
        """
        ang = math.radians(random.uniform(-ANGULO_REBOTE_MAX, ANGULO_REBOTE_MAX))
        c, s = math.cos(ang), math.sin(ang)
        self.vx, self.vy = self.vx * c - self.vy * s, self.vx * s + self.vy * c

        if bloq_x and self.vx * bloq_x > 0:
            self.vx = -self.vx
        if bloq_y and self.vy * bloq_y > 0:
            self.vy = -self.vy

    def actualizar(self):
        # Cada eje por separado: si el borde delantero toca una pared,
        # ese eje se invierte y la bola rebota con un ángulo distinto.
        bloq_x = bloq_y = 0

        if self.vx:
            borde = self.radio if self.vx > 0 else -self.radio
            nx = self.x + self.vx

            if self.mapa.punto_prohibido(nx + borde, self.y):
                bloq_x = 1 if self.vx > 0 else -1
                self.vx = -self.vx
            else:
                self.x = nx

        if self.vy:
            borde = self.radio if self.vy > 0 else -self.radio
            ny = self.y + self.vy

            if self.mapa.punto_prohibido(self.x, ny + borde):
                bloq_y = 1 if self.vy > 0 else -1
                self.vy = -self.vy
            else:
                self.y = ny

        if bloq_x or bloq_y:
            self._desviar(bloq_x, bloq_y)

        largo = math.hypot(self.vx, self.vy)
        if largo > 0.01:
            self.ux, self.uy = self.vx / largo, self.vy / largo

        self.rect.center = (round(self.x), round(self.y))


def rebotar_bolas(bolas):
    """Hace que las bolas de fuego choquen entre sí y cambien de dirección.

    Libre contra libre: intercambian su velocidad en la línea del choque.
    Libre contra bola de ruta: la libre rebota y la de ruta da la vuelta.
    Ruta contra ruta: las dos dan la vuelta sobre su camino.
    """
    for bola in bolas:
        if bola.choque_cd > 0:
            bola.choque_cd -= 1

    for i, a in enumerate(bolas):
        for b in bolas[i + 1:]:
            distancia_min = a.radio + b.radio + 2

            dx = b.x - a.x
            dy = b.y - a.y

            if abs(dx) >= distancia_min or abs(dy) >= distancia_min:
                continue

            d = math.hypot(dx, dy)

            if d >= distancia_min or a.choque_cd or b.choque_cd:
                continue

            nx, ny = (dx / d, dy / d) if d > 0 else (1.0, 0.0)
            libre_a = isinstance(a, BolaFuegoLibre)
            libre_b = isinstance(b, BolaFuegoLibre)

            if libre_a and libre_b:
                va = a.vx * nx + a.vy * ny
                vb = b.vx * nx + b.vy * ny

                if va - vb <= 0:
                    continue  # ya se están separando

                a.vx += (vb - va) * nx
                a.vy += (vb - va) * ny
                b.vx += (va - vb) * nx
                b.vy += (va - vb) * ny

            elif libre_a:
                va = a.vx * nx + a.vy * ny

                if va <= 0:
                    continue

                a.vx -= 2 * va * nx
                a.vy -= 2 * va * ny
                b.dir = -b.dir

            elif libre_b:
                vb = -(b.vx * nx + b.vy * ny)

                if vb <= 0:
                    continue

                b.vx += 2 * vb * nx
                b.vy += 2 * vb * ny
                a.dir = -a.dir

            else:
                a.dir = -a.dir
                b.dir = -b.dir

            a.choque_cd = FRAMES_ENTRE_CHOQUES
            b.choque_cd = FRAMES_ENTRE_CHOQUES


def obtener_bolas_libres(mapa, evitar=None, existentes=(), nombre_mapa=""):
    """Reparte bolas de fuego libres por sectores del mapa.

    Usa cualquier celda donde haya algo dibujado y que no sea Prohibido (no
    depende de las capas de suelo), con espacio alrededor, lejos del inicio
    del jugador, de la salida (tp) y de las demás bolas.
    """
    tw, th = mapa.tilewidth, mapa.tileheight
    por_sector_max, total_max = CONFIG_BOLAS_LIBRES.get(
        nombre_mapa, (BOLAS_LIBRES_POR_SECTOR, BOLAS_LIBRES_MAX)
    )

    celdas_tp = set()
    for celdas in mapa.teletransportadores.values():
        celdas_tp |= celdas

    # Agrupa las celdas válidas por sector.
    por_sector = {}

    for cx in range(mapa.width):
        for cy in range(mapa.height):
            if (cx, cy) in mapa.prohibidos or (cx, cy) in celdas_tp:
                continue

            x = (cx + 0.5) * tw
            y = (cy + 0.5) * th

            # Solo donde hay algo dibujado (evita zonas vacías del mapa).
            if mapa.superficie.get_at((int(x), int(y))).a == 0:
                continue

            # La bola completa (su radio) debe caber sin tocar Prohibido.
            # Se revisa solo el área de la bola y no las celdas vecinas, así
            # también nacen en franjas angostas pegadas a una pared.
            r = 10
            if any(
                mapa.punto_prohibido(x + ox, y + oy)
                for ox in (-r, 0, r) for oy in (-r, 0, r)
            ):
                continue

            clave = (int(x) // SECTOR_BOLAS_PX, int(y) // SECTOR_BOLAS_PX)
            por_sector.setdefault(clave, []).append((x, y))

    posiciones = [(b.x, b.y) for b in existentes]
    libres = []

    sectores = list(por_sector.keys())
    random.shuffle(sectores)

    for clave in sectores:
        candidatos = por_sector[clave]
        random.shuffle(candidatos)
        puestas = 0

        for x, y in candidatos:
            if puestas >= por_sector_max:
                break

            if len(libres) >= total_max:
                return libres

            if evitar is not None and math.hypot(
                x - evitar[0], y - evitar[1]
            ) < RADIO_SEGURO_INICIO:
                continue

            if any(
                math.hypot(x - px, y - py) < SEPARACION_BOLAS_LIBRES
                for px, py in posiciones
            ):
                continue

            # Dirección: horizontal, vertical o diagonal, con velocidad propia.
            velocidad = VELOCIDAD_BOLA_FUEGO * (
                1 + random.uniform(
                    -VARIACION_VELOCIDAD_BOLA, VARIACION_VELOCIDAD_BOLA
                )
            )
            signo_x = random.choice((-1, 1))
            signo_y = random.choice((-1, 1))

            if random.random() < PROB_BOLA_DIAGONAL:
                # Ángulo distinto en cada bola (entre 25° y 65°) para que no
                # todas sigan la misma línea y cubran más zonas.
                ang = math.radians(random.uniform(25, 65))
                vx = signo_x * velocidad * math.cos(ang)
                vy = signo_y * velocidad * math.sin(ang)
            elif random.random() < 0.5:
                vx, vy = signo_x * velocidad, 0.0
            else:
                vx, vy = 0.0, signo_y * velocidad

            libres.append(BolaFuegoLibre(mapa, x, y, vx, vy))
            posiciones.append((x, y))
            puestas += 1

    return libres


class Cofre:
    """Cofre del mapa: al tocarlo da balas o pócimas al azar."""

    def __init__(self, piezas, rect):
        self.piezas = piezas
        self.rect = rect
        self.abierto = False

    def dibujar(self, pantalla, camara_x, camara_y):
        for imagen, px, py in self.piezas:
            pantalla.blit(imagen, (px - camara_x, py - camara_y))


def iterar_capas(capas):
    """Recorre las capas del mapa, también las que están dentro de grupos."""
    grupo = getattr(pytmx, "TiledGroupLayer", None)

    for capa in capas:
        yield capa

        if grupo is not None and isinstance(capa, grupo):
            yield from iterar_capas(capa)


def imagen_cofre_respaldo(ancho, alto):
    """Cofre dibujado con formas, por si la imagen del tile no carga."""
    imagen = pygame.Surface((ancho, alto), pygame.SRCALPHA)
    pygame.draw.rect(imagen, (140, 90, 40), (2, 8, ancho - 4, alto - 12))
    pygame.draw.rect(imagen, (90, 55, 25), (2, 8, ancho - 4, alto - 12), 2)
    pygame.draw.rect(imagen, (230, 190, 70), (ancho // 2 - 3, 14, 6, 8))
    return imagen


def obtener_cofres(mapa):
    """Crea un cofre por cada grupo de tiles de las capas de cofres.

    Sirve cualquier capa cuyo nombre tenga "cofre" o "chest" (cofre, Cofres,
    cofres2...), aunque esté dentro de un grupo de capas.
    """
    cofres = []

    for capa in iterar_capas(mapa.tmx.layers):
        if not isinstance(capa, pytmx.TiledTileLayer):
            continue

        if not es_nombre_cofre(capa.name):
            continue

        ox, oy = mapa.offsets.get(capa.name or "", (0.0, 0.0))
        ox, oy = int(round(ox)), int(round(oy))

        celdas = [
            (x, y) for x, y, gid in capa.iter_data() if gid != 0
        ]

        imagenes = {
            (x, y): imagen
            for x, y, imagen in capa.tiles()
            if imagen is not None
        }

        # Si un tile no tiene imagen, se dibuja un cofre de respaldo para
        # que el cofre exista y se pueda abrir.
        faltan = [c for c in celdas if c not in imagenes]

        for celda in faltan:
            imagenes[celda] = imagen_cofre_respaldo(
                mapa.tilewidth, mapa.tileheight
            )

        print(
            f"[COFRES] capa '{capa.name}': {len(celdas)} tiles"
            + (f", {len(faltan)} sin imagen" if faltan else "")
        )

        for grupo in agrupar_tiles(list(imagenes.keys())):
            piezas = []
            rect = None

            for x, y in grupo:
                imagen = imagenes[(x, y)]
                ancho, alto = imagen.get_size()
                px = x * mapa.tilewidth + ox
                py = (y + 1) * mapa.tileheight - alto + oy
                piezas.append((imagen, px, py))

                zona = pygame.Rect(px, py, ancho, alto)
                rect = zona if rect is None else rect.union(zona)

            cofres.append(Cofre(piezas, rect))

    # También acepta un grupo de objetos de cofres (objetos con imagen).
    for grupo in getattr(mapa.tmx, "objectgroups", []):
        if not es_nombre_cofre(getattr(grupo, "name", "")):
            continue

        for obj in grupo:
            imagen = getattr(obj, "image", None)

            if imagen is None or getattr(obj, "x", None) is None:
                continue

            ancho, alto = imagen.get_size()
            px = int(obj.x)
            py = int(obj.y) - alto   # los objetos con imagen se apoyan por abajo
            cofres.append(
                Cofre([(imagen, px, py)], pygame.Rect(px, py, ancho, alto))
            )

    if not cofres:
        print(
            "[COFRES] No se encontró ninguna capa de cofres con tiles. "
            "Capas del mapa: "
            f"{[c.name for c in iterar_capas(mapa.tmx.layers)]}"
        )

    print(f"[COFRES] {len(cofres)} cofres en el mapa")
    return cofres


class Jugador(Player):
    """Jugador con pócimas y balas por cantidad en vez de por tiempo."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.resetear_inventario()

    def resetear_inventario(self):
        self.pociones = POCIONES_INICIALES
        self.municion = BALAS_INICIALES

    def movimiento(self, delta_x, delta_y, colision=None):
        """Igual que en Player, pero también deja moverse y girar mientras
        el personaje está en la animación de golpe (hurt). Así no se queda
        trabado cuando los monstruos lo golpean sin parar."""
        if self.muerto or self.vida <= 0:
            return

        if self.animacion_actual not in ("walking", "idle", "hurt"):
            return

        if delta_x < 0:
            self.direccion = "Izquierda"
        elif delta_x > 0:
            self.direccion = "Derecha"

        # Cada eje por separado para poder deslizarse por las paredes.
        if delta_x != 0:
            nueva_rect = self.rect.move(delta_x, 0)
            if colision is None or colision(nueva_rect):
                self.rect = nueva_rect

        if delta_y != 0:
            nueva_rect = self.rect.move(0, delta_y)
            if colision is None or colision(nueva_rect):
                self.rect = nueva_rect

        self._render_animacion()

    def beber(self):
        if self.muerto or self.vida <= 0:
            return None

        if self.animacion_actual in ("drinking", "falling"):
            return None

        if self.vida >= self.vida_max:
            return "llena"

        if self.pociones <= 0:
            return "sin_pociones"

        # Gasta una pócima y usa la animación y el sonido de beber de
        # Player. La cura se aplica a la mitad de la animación.
        self.pociones -= 1
        self.curacion_pocion = math.ceil(
            self.vida_max * CURA_POCION_PORCENTAJE
        )
        self.cura_pendiente = True
        self.cambiar_animacion("drinking")
        sonidos.reproducir("beberecuperarvida")
        return "ok"

    def activar_arma(self):
        if self.muerto or self.vida <= 0:
            return None

        if self.animacion_actual in ("drinking", "falling"):
            return None

        # Q saca o guarda la pistola mientras haya balas.
        if self.arma_activa:
            self.arma_activa = False
            return "guardada"

        if self.municion <= 0:
            return "sin_balas"

        self.arma_activa = True
        return "ok"

    def actualizar_arma(self):
        # Ya no hay duración: se guarda sola solo cuando se acaban las balas.
        if self.arma_activa and self.municion <= 0:
            self.arma_activa = False
            return True

        return False

    def disparar(self, x, y):
        if self.municion <= 0:
            return None

        bala = super().disparar(x, y)

        if bala:
            self.municion -= 1

        return bala


def abrir_cofre(jugador, avisos):
    """Premio al azar: balas o pócimas."""
    if random.random() < 0.5:
        ganadas = random.randint(*BALAS_COFRE)
        antes = jugador.municion
        jugador.municion = min(MAX_BALAS, antes + ganadas)
        real = jugador.municion - antes

        if real > 0:
            mostrar_aviso(avisos, f"¡Cofre! +{real} balas", 2000)
        else:
            mostrar_aviso(avisos, "Cofre: ya llevas el máximo de balas", 2000)
    else:
        ganadas = random.randint(*POCIONES_COFRE)
        antes = jugador.pociones
        jugador.pociones = min(MAX_POCIONES, antes + ganadas)
        real = jugador.pociones - antes

        if real > 0:
            texto = "pócima" if real == 1 else "pócimas"
            mostrar_aviso(avisos, f"¡Cofre! +{real} {texto}", 2000)
        else:
            mostrar_aviso(avisos, "Cofre: ya llevas el máximo de pócimas", 2000)


_FRAMES_CRIATURA = {}
_FRAMES_CRIATURA_IZQ = {}


def frames_volteados(ruta, frames):
    """Cuadros mirando a la izquierda (se calculan una sola vez por hoja)."""
    clave = (Path(ruta), frames[0].get_size())

    if clave not in _FRAMES_CRIATURA_IZQ:
        _FRAMES_CRIATURA_IZQ[clave] = [
            pygame.transform.flip(frame, True, False) for frame in frames
        ]

    return _FRAMES_CRIATURA_IZQ[clave]


_CARPETA_CRIATURAS = None


def carpeta_criaturas():
    """Carpeta Creatures. Si la ruta de CRIATURAS_DIR no existe, la busca
    dentro de assets por si el nombre de alguna carpeta es distinto."""
    global _CARPETA_CRIATURAS

    if _CARPETA_CRIATURAS is not None:
        return _CARPETA_CRIATURAS

    if CRIATURAS_DIR.exists():
        _CARPETA_CRIATURAS = CRIATURAS_DIR
        return _CARPETA_CRIATURAS

    base = Path(__file__).resolve().parent / "assets"

    if base.exists():
        for ruta in base.rglob("*"):
            if ruta.is_dir() and ruta.name.lower() == "creatures":
                print(f"[CRIATURAS] Carpeta encontrada en {ruta}")
                _CARPETA_CRIATURAS = ruta
                return ruta

    print(f"[AVISO] No se encontró la carpeta Creatures (se buscó {CRIATURAS_DIR})")
    return None


def listar_hojas_criaturas():
    """Devuelve las hojas de sprites (*Sheet*.png) de la carpeta Creatures."""
    carpeta = carpeta_criaturas()

    if carpeta is None:
        return []

    return sorted(
        archivo for archivo in carpeta.iterdir()
        if archivo.suffix.lower() == ".png"
        and "sheet" in archivo.name.lower()
        and not any(x in archivo.name.lower() for x in CRIATURAS_EXCLUIR)
    )


def buscar_imagen_criatura(*palabras):
    """Busca en Creatures un .png o .gif cuyo nombre tenga todas las palabras."""
    carpeta = carpeta_criaturas()

    if carpeta is None:
        return None

    candidatas = [
        archivo for archivo in carpeta.iterdir()
        if archivo.suffix.lower() in (".png", ".gif")
        and all(p in archivo.name.lower() for p in palabras)
    ]

    # Se prefiere un .png (y si es hoja, mejor) porque trae la animación.
    candidatas.sort(
        key=lambda a: (a.suffix.lower() != ".png", "sheet" not in a.name.lower(), a.name)
    )
    return candidatas[0] if candidatas else None


def perfil_criatura(nombre):
    """Datos de la criatura según la palabra clave que tenga su nombre."""
    perfil = {
        "vel": 1.0,
        "vida": CRIATURA_VIDA,
        "dano": CRIATURA_DANO,
        "escala": 1.0,
        "suavizar": CRIATURA_SUAVIZAR,
        "alinear": True,
        "ticks": CRIATURA_FRAMES_POR_ANIM,
        "principal": False,
    }
    texto = (nombre or "").lower()

    for clave, datos in CRIATURA_PERFILES.items():
        if clave in texto:
            perfil.update(datos)
            break

    return perfil


def quedarse_con_figura_principal(frame, cerca=0.25):
    """Deja solo la figura más grande del cuadro y lo que está pegado a ella.

    Borra los dibujos sueltos que estén lejos (por ejemplo un segundo ojo o
    un reflejo). "cerca" es qué tan lejos puede estar una pieza, como
    fracción del tamaño de la figura principal.
    """
    mascara = pygame.mask.from_surface(frame, 20)
    partes = mascara.connected_components()

    if len(partes) <= 1:
        return frame

    principal = max(partes, key=lambda m: m.count())
    caja = principal.get_bounding_rects()[0]
    margen = max(2, int(max(caja.width, caja.height) * cerca))
    zona = caja.inflate(margen * 2, margen * 2)

    limpio = pygame.Surface(frame.get_size(), pygame.SRCALPHA)

    for parte in partes:
        rects = parte.get_bounding_rects()

        if parte is principal or (rects and zona.colliderect(rects[0])):
            parte.to_surface(limpio, setsurface=frame, unsetcolor=None)

    return limpio


def recortar_comun(frames):
    """Recorta el mismo margen vacío a todos los cuadros."""
    caja = None

    for frame in frames:
        zona = frame.get_bounding_rect()
        caja = zona if caja is None else caja.union(zona)

    if caja is None or caja.width <= 0 or caja.height <= 0:
        return frames

    return [frame.subsurface(caja).copy() for frame in frames]


def detectar_cuadricula(hoja):
    """Busca si la hoja es una cuadrícula regular de cuadros del mismo tamaño.

    Prueba cuántas columnas y filas dividen la hoja de forma exacta y se
    queda con la cuadrícula más fina donde ningún dibujo cruza el borde de
    una celda y casi todas las celdas tienen algo. Devuelve
    (columnas, filas, celdas_con_dibujo) o None si no hay una así.
    """
    mascara = pygame.mask.from_surface(hoja, 20)
    piezas = [
        r for r in mascara.get_bounding_rects() if r.width * r.height >= 16
    ]

    if not piezas:
        return None

    ancho, alto = hoja.get_size()
    mejor = None

    for cols in range(1, 25):
        if ancho % cols or ancho // cols < 8:
            continue

        cw = ancho // cols

        for filas in range(1, 9):
            if alto % filas or alto // filas < 8:
                continue

            ch = alto // filas
            ocupadas = set()
            valida = True

            for r in piezas:
                c0, c1 = r.left // cw, (r.right - 1) // cw
                f0, f1 = r.top // ch, (r.bottom - 1) // ch

                if c0 != c1 or f0 != f1:
                    valida = False
                    break

                ocupadas.add((c0, f0))

            if not valida:
                continue

            total = cols * filas

            if len(ocupadas) < total * 0.8:
                continue

            if mejor is None or total > mejor[0]:
                mejor = (total, cols, filas, ocupadas)

    if mejor is None:
        return None

    return mejor[1], mejor[2], mejor[3]


def detectar_cuadros(hoja):
    """Encuentra los cuadros de una hoja por sus píxeles, sin adivinar tamaños.

    Busca las zonas con dibujo, las agrupa en filas y dentro de cada fila las
    une en cuadros de izquierda a derecha. Devuelve una lista de filas, cada
    una como (arriba, abajo, [rects de cada cuadro]).
    """
    mascara = pygame.mask.from_surface(hoja, 20)
    rects = [
        r for r in mascara.get_bounding_rects() if r.width * r.height >= 4
    ]

    if not rects:
        return []

    # Agrupa por filas según se traslapen verticalmente.
    filas = []

    for r in sorted(rects, key=lambda r: r.top):
        for fila in filas:
            if r.top < fila[1] and r.bottom > fila[0]:
                fila[0] = min(fila[0], r.top)
                fila[1] = max(fila[1], r.bottom)
                fila[2].append(r)
                break
        else:
            filas.append([r.top, r.bottom, [r]])

    # Une filas que quedaron traslapadas después de crecer.
    unido = True
    while unido:
        unido = False

        for i in range(len(filas)):
            for j in range(i + 1, len(filas)):
                if filas[j][0] < filas[i][1] and filas[j][1] > filas[i][0]:
                    filas[i][0] = min(filas[i][0], filas[j][0])
                    filas[i][1] = max(filas[i][1], filas[j][1])
                    filas[i][2] += filas[j][2]
                    del filas[j]
                    unido = True
                    break

            if unido:
                break

    filas.sort(key=lambda f: f[0])
    resultado = []

    for arriba, abajo, partes in filas:
        cuadros = []

        for r in sorted(partes, key=lambda r: r.left):
            if cuadros and r.left <= cuadros[-1].right + 2:
                cuadros[-1] = cuadros[-1].union(r)
            else:
                cuadros.append(r.copy())

        # Piezas chicas sueltas (chispas, partes separadas del cuerpo) se
        # pegan al cuadro que tengan más cerca en vez de contar como cuadro.
        while len(cuadros) > 1:
            maximo = max(c.width for c in cuadros)
            chico = min(range(len(cuadros)), key=lambda k: cuadros[k].width)

            if cuadros[chico].width >= maximo * 0.35:
                break

            vecinos = [k for k in (chico - 1, chico + 1) if 0 <= k < len(cuadros)]
            cerca = min(
                vecinos,
                key=lambda k: abs(cuadros[k].centerx - cuadros[chico].centerx)
            )
            cuadros[cerca] = cuadros[cerca].union(cuadros[chico])
            del cuadros[chico]

        # Un solo cuadro muy ancho: seguramente son cuadros pegados.
        alto = abajo - arriba

        if len(cuadros) == 1 and alto > 0 and cuadros[0].width > alto * 2.2:
            caja = cuadros[0]
            n = max(2, round(caja.width / alto))
            ancho = caja.width / n
            cuadros = [
                pygame.Rect(caja.left + int(i * ancho), arriba, int(ancho), alto)
                for i in range(n)
            ]

        resultado.append((arriba, abajo, cuadros))

    return resultado


def cargar_frames_criatura(ruta, escala_extra=1.0, altura_fija=None):
    """Corta una hoja de sprites en cuadros completos y los escala.

    Los cuadros se detectan solos (ver detectar_cuadros), así que no importa
    el tamaño de la hoja. Si alguna hoja sale mal se puede forzar su
    cuadrícula en CRIATURA_CUADRICULA.
    """
    ruta = Path(ruta)
    clave = (ruta, round(escala_extra, 2), altura_fija)

    if clave in _FRAMES_CRIATURA:
        return _FRAMES_CRIATURA[clave]

    perfil = perfil_criatura(ruta.stem)
    hoja = pygame.image.load(str(ruta)).convert_alpha()
    ancho, alto = hoja.get_size()
    cuadricula = CRIATURA_CUADRICULA.get(ruta.stem.lower())
    frames = []
    metodo = "manual"

    if cuadricula:
        # Cuadrícula indicada a mano: (columnas, filas).
        cols, filas = cuadricula
        fw, fh = ancho // cols, alto // filas
        fila = min(CRIATURA_FILA, filas - 1)

        for col in range(cols):
            frames.append(hoja.subsurface((col * fw, fila * fh, fw, fh)).copy())
    else:
        grilla = detectar_cuadricula(hoja)
        filas = [] if grilla else detectar_cuadros(hoja)

        if grilla:
            cols_g, filas_g, ocupadas = grilla
            cw, ch = ancho // cols_g, alto // filas_g
            metodo = f"cuadrícula {cols_g}x{filas_g} de {cw}x{ch}"
            filas_con_dibujo = sorted({f for _, f in ocupadas})

            def celdas_de(fila):
                return sorted(c for c, f in ocupadas if f == fila)

            fila = filas_con_dibujo[min(CRIATURA_FILA, len(filas_con_dibujo) - 1)]

            # Si esa fila tiene un solo cuadro, se busca otra con animación.
            if len(celdas_de(fila)) < 2:
                fila = next(
                    (f for f in filas_con_dibujo if len(celdas_de(f)) >= 2),
                    fila
                )

            frames = [
                hoja.subsurface((c * cw, fila * ch, cw, ch)).copy()
                for c in celdas_de(fila)
            ]

            # Recorta el mismo margen vacío a todos los cuadros para que no
            # se muevan unos respecto a otros.
            caja = None
            for frame in frames:
                zona = frame.get_bounding_rect()
                caja = zona if caja is None else caja.union(zona)

            if caja is not None and caja.width > 0 and caja.height > 0:
                frames = [frame.subsurface(caja).copy() for frame in frames]

        elif filas:
            metodo = "piezas"
            elegida = filas[min(CRIATURA_FILA, len(filas) - 1)]

            # Si esa fila tiene un solo cuadro, se busca otra con animación.
            if len(elegida[2]) < 2:
                elegida = next(
                    (f for f in filas if len(f[2]) >= 2), elegida
                )

            arriba, abajo, cuadros = elegida
            alto_banda = max(1, abajo - arriba)
            ancho_max = max(c.width for c in cuadros)
            n = len(cuadros)

            # Si los cuadros están parejos en la hoja, se conserva el pequeño
            # movimiento lateral que trae cada uno (así la animación no
            # "tiembla"). Si no, simplemente se centran.
            desfases = [0.0] * n

            if n >= 3 and perfil["alinear"]:
                centros = [c.centerx for c in cuadros]
                paso = (centros[-1] - centros[0]) / (n - 1)
                base = sum(centros[k] - k * paso for k in range(n)) / n
                dif = [centros[k] - (base + k * paso) for k in range(n)]

                if paso >= ancho_max * 0.9 and max(abs(d) for d in dif) < ancho_max * 0.35:
                    desfases = dif

            margen = int(math.ceil(max(abs(d) for d in desfases)))
            ancho_lienzo = ancho_max + 2 * margen

            for c, desfase in zip(cuadros, desfases):
                recorte = hoja.subsurface(
                    pygame.Rect(c.left, arriba, c.width, alto_banda)
                ).copy()
                celda = pygame.Surface((ancho_lienzo, alto_banda), pygame.SRCALPHA)
                celda.blit(
                    recorte,
                    ((ancho_lienzo - c.width) // 2 + round(desfase), 0)
                )
                frames.append(celda)

    if not frames:
        frames = [hoja.copy()]

    if perfil["principal"]:
        frames = recortar_comun(
            [quedarse_con_figura_principal(frame) for frame in frames]
        )

    print(
        f"[CRIATURAS] {ruta.name}: hoja {ancho}x{alto}, "
        f"{len(frames)} cuadros de {frames[0].get_width()}x{frames[0].get_height()} "
        f"({metodo})"
    )

    altura = altura_fija or max(
        8, int(CRIATURA_ALTURA * perfil["escala"] * escala_extra)
    )
    escala = altura / frames[0].get_height()
    tam = (max(1, int(frames[0].get_width() * escala)), max(1, altura))
    frames = [pygame.transform.scale(frame, tam) for frame in frames]

    # Guarda una tira con los cuadros detectados para poder revisarlos.
    if CRIATURA_GUARDAR_DEBUG and escala_extra == 1.0:
        try:
            carpeta = Path(__file__).resolve().parent / "debug_criaturas"
            carpeta.mkdir(exist_ok=True)
            tira = pygame.Surface(
                (sum(f.get_width() + 4 for f in frames), tam[1]), pygame.SRCALPHA
            )
            tira.fill((60, 60, 70, 255))
            x_tira = 0

            for frame in frames:
                tira.blit(frame, (x_tira, 0))
                x_tira += frame.get_width() + 4

            pygame.image.save(tira, str(carpeta / f"{ruta.stem}.png"))
        except (OSError, pygame.error) as error:
            print(f"[AVISO] No se pudo guardar la imagen de revisión: {error}")

    _FRAMES_CRIATURA[clave] = frames
    return frames


class Criatura:
    """Enemigo hecho con una hoja de sprites de la carpeta Creatures.

    Camina sin rumbo por zonas libres, persigue al jugador si lo ve (rodeando
    las paredes) y le quita vida al tocarlo. No puede tocar ni pasar la capa
    Prohibido. Tiene los mismos datos que usa el resto del juego con los
    enemigos (rect, hitbox, vida, muerto, eliminar, recibir_dano, actualizar,
    dibujar).
    """

    def __init__(self, mapa, x, y, ruta_hoja, escala=1.0):
        self.mapa = mapa
        self.tipo = Path(ruta_hoja).stem.replace(" Sheet", "")
        perfil = perfil_criatura(self.tipo)
        self.frames = cargar_frames_criatura(ruta_hoja, escala)
        self.frames_izq = frames_volteados(ruta_hoja, self.frames)
        # Posición dentro de la animación (con decimales para mezclar cuadros).
        self.anim = random.uniform(0, len(self.frames))
        self.ticks_anim = perfil["ticks"]
        self.suavizar = perfil["suavizar"]

        ancho, alto = self.frames[0].get_size()
        self.rect = pygame.Rect(0, 0, ancho, alto)
        self.rect.center = (round(x), round(y))
        self.pos_x = float(x)
        self.pos_y = float(y)

        self.vida_max = perfil["vida"]
        self.vida = perfil["vida"]
        self.dano = perfil["dano"]
        self.muerto = False
        self.eliminar = False
        self.fade = 0
        self.flash = 0
        self.cd_dano = 0
        self._contado = False

        # Cada criatura es un poco distinta de las demás de su mismo tipo.
        variacion = random.uniform(0.85, 1.15)
        self.vel_patrol = 0.9 * perfil["vel"] * variacion
        self.vel_persecucion = 1.7 * perfil["vel"] * variacion
        self.mira_izq = False

        # Movimiento: destino al vagar, camino al perseguir y control de
        # atascos.
        self.destino = None
        self.cambio = 0
        self.chk = 0
        self.directo = True
        self.pos_ref = (self.pos_x, self.pos_y)
        self.ref_tick = random.randint(0, 29)
        self.escape = 0
        self.escape_ang = 0.0
        self.dist_jugador = 9999.0
        self.siempre_persigue = False   # los enemigos del jefe nunca pierden al jugador
        self.chk_pared = random.randint(0, 29)

        # Datos que usa el modo debug (F3).
        self.patrulla_tipo = "estado"
        self.estado_patrol = "PATROL"
        self.ruta_patrol = []
        self.patrulla_index = 0

        self._nuevo_rumbo()

    @staticmethod
    def hitbox_de(rect):
        """Zona que recibe golpes y balas, y la que no puede tocar paredes."""
        return rect.inflate(-int(rect.width * 0.35), -int(rect.height * 0.35))

    @property
    def hitbox(self):
        return self.hitbox_de(self.rect)

    def _tam_hit(self):
        return self.hitbox.size

    # ------------------------------------------------------------------
    # Movimiento
    # ------------------------------------------------------------------
    def _mover(self, dx, dy):
        """Mueve cada eje por separado. Devuelve True si chocó con algo."""
        choco = False

        if dx:
            nx = self.pos_x + dx
            prueba = self.rect.copy()
            prueba.centerx = round(nx)

            if self.mapa.rect_libre(self.hitbox_de(prueba)):
                self.pos_x = nx
                self.rect.centerx = round(nx)
            else:
                choco = True

        if dy:
            ny = self.pos_y + dy
            prueba = self.rect.copy()
            prueba.centery = round(ny)

            if self.mapa.rect_libre(self.hitbox_de(prueba)):
                self.pos_y = ny
                self.rect.centery = round(ny)
            else:
                choco = True

        if dx < 0:
            self.mira_izq = True
        elif dx > 0:
            self.mira_izq = False

        return choco

    def _ir_a(self, x, y, vel):
        """Avanza hacia un punto. Devuelve True si chocó con algo."""
        dx = x - self.pos_x
        dy = y - self.pos_y
        d = math.hypot(dx, dy)

        if d < 0.5:
            return False

        paso = min(vel, d)
        return self._mover(dx / d * paso, dy / d * paso)

    def _nuevo_rumbo(self):
        """Elige un destino cercano al que se pueda llegar en línea recta."""
        self.destino = None

        # A veces se queda quieta un momento.
        if random.random() < 0.2:
            self.cambio = random.randint(30, 90)
            return

        tam = self._tam_hit()
        origen = (self.pos_x, self.pos_y)

        for _ in range(14):
            ang = random.uniform(0, 2 * math.pi)
            largo = random.uniform(70, 240)
            punto = (
                origen[0] + math.cos(ang) * largo,
                origen[1] + math.sin(ang) * largo
            )

            if self.mapa.linea_libre_caja(tam, origen, punto):
                self.destino = punto
                self.cambio = random.randint(120, 300)
                return

        self.cambio = 20

    def _vagar(self):
        self.cambio -= 1

        if self.destino is None:
            if self.cambio <= 0:
                self._nuevo_rumbo()
            return

        choco = self._ir_a(self.destino[0], self.destino[1], self.vel_patrol)
        llego = math.hypot(
            self.destino[0] - self.pos_x, self.destino[1] - self.pos_y
        ) < 6

        if choco or llego or self.cambio <= 0:
            self._nuevo_rumbo()

    def _paso_camino(self, jx, jy):
        """Siguiente punto de un camino que rodea las paredes hacia el jugador."""
        tw, th = self.mapa.tilewidth, self.mapa.tileheight
        campo = self.mapa.campo_distancias(
            self._tam_hit(), (int(jx) // tw, int(jy) // th)
        )

        if not campo:
            return None

        celda = (int(self.pos_x) // tw, int(self.pos_y) // th)

        if celda not in campo:
            cerca = [
                (cx, cy)
                for cx in range(celda[0] - 2, celda[0] + 3)
                for cy in range(celda[1] - 2, celda[1] + 3)
                if (cx, cy) in campo
            ]

            if not cerca:
                return None

            celda = min(
                cerca,
                key=lambda c: abs(c[0] - celda[0]) + abs(c[1] - celda[1])
            )

        if campo[celda] == 0:
            return None

        pasables = self.mapa.celdas_pasables(self._tam_hit())
        mejor = None

        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                if not dx and not dy:
                    continue

                vecino = (celda[0] + dx, celda[1] + dy)

                if vecino not in campo or campo[vecino] >= campo[celda]:
                    continue

                if dx and dy and (
                    (celda[0] + dx, celda[1]) not in pasables
                    or (celda[0], celda[1] + dy) not in pasables
                ):
                    continue

                if mejor is None or campo[vecino] < campo[mejor]:
                    mejor = vecino

        if mejor is None:
            return None

        return ((mejor[0] + 0.5) * tw, (mejor[1] + 0.5) * th)

    def _perseguir(self, jx, jy):
        # Cada pocos cuadros se revisa si hay camino recto hasta el jugador.
        if self.chk <= 0:
            self.directo = self.mapa.linea_libre_caja(
                self._tam_hit(), (self.pos_x, self.pos_y), (jx, jy)
            )
            self.chk = 6

        self.chk -= 1
        objetivo = (jx, jy)

        if not self.directo:
            paso = self._paso_camino(jx, jy)

            if paso:
                objetivo = paso

        self._ir_a(objetivo[0], objetivo[1], self.vel_persecucion)

    def _revisar_atasco(self):
        """Si casi no se movió en un rato queriendo moverse, se aparta."""
        self.ref_tick += 1

        if self.ref_tick < 30:
            return

        movio = math.hypot(
            self.pos_x - self.pos_ref[0], self.pos_y - self.pos_ref[1]
        )
        self.pos_ref = (self.pos_x, self.pos_y)
        self.ref_tick = 0

        quiere_moverse = (
            (self.estado_patrol == "CHASE" and self.dist_jugador > self.rect.width)
            or self.destino is not None
        )

        if not quiere_moverse or movio >= 4 or self.escape > 0:
            return

        # Busca la dirección donde más lejos puede avanzar.
        tam = self._tam_hit()
        origen = (self.pos_x, self.pos_y)
        mejor = (-1, random.uniform(0, 2 * math.pi))

        for _ in range(12):
            ang = random.uniform(0, 2 * math.pi)
            largo = 0

            for distancia in (30, 60, 90):
                punto = (
                    origen[0] + math.cos(ang) * distancia,
                    origen[1] + math.sin(ang) * distancia
                )

                if self.mapa.linea_libre_caja(tam, origen, punto):
                    largo = distancia
                else:
                    break

            if largo > mejor[0]:
                mejor = (largo, ang)

        self.escape_ang = mejor[1]
        self.escape = random.randint(25, 45)
        self.destino = None
        self.cambio = 1
        self.chk = 0

    def _sacar_de_pared(self):
        """Si por algún empujón quedó dentro de una pared, va a la celda libre
        más cercana."""
        if self.mapa.rect_libre(self.hitbox):
            return

        celdas = self.mapa.celdas_pasables(self._tam_hit())

        if not celdas:
            return

        tw, th = self.mapa.tilewidth, self.mapa.tileheight
        cx, cy = min(
            celdas,
            key=lambda c: math.hypot(
                (c[0] + 0.5) * tw - self.pos_x, (c[1] + 0.5) * th - self.pos_y
            )
        )
        self.pos_x = (cx + 0.5) * tw
        self.pos_y = (cy + 0.5) * th
        self.rect.center = (round(self.pos_x), round(self.pos_y))
        self.destino = None
        self.cambio = 1

    # ------------------------------------------------------------------
    def recibir_dano(self, dano):
        if self.muerto:
            return

        self.vida -= dano
        self.flash = 6

        if self.vida <= 0:
            self.vida = 0
            self.muerto = True
            self.fade = 0

    def actualizar(self, jugador, colision=None):
        if self.muerto:
            self.fade += 1

            if self.fade >= CRIATURA_FADE_FRAMES:
                self.eliminar = True

            return

        if self.cd_dano > 0:
            self.cd_dano -= 1

        if self.flash > 0:
            self.flash -= 1

        self.anim = (self.anim + 1 / self.ticks_anim) % len(self.frames)

        # Cada medio segundo se comprueba que no esté metida en una pared.
        self.chk_pared += 1
        if self.chk_pared >= 30:
            self.chk_pared = 0
            self._sacar_de_pared()

        vivo = not jugador.muerto and jugador.vida > 0
        jx, jy = jugador.rect.centerx, jugador.rect.centery
        distancia = math.hypot(jx - self.pos_x, jy - self.pos_y)
        self.dist_jugador = distancia

        # Estados: PATROL camina sin rumbo y CHASE persigue al jugador. El
        # radio de pérdida es mayor que el de visión para que no parpadee.
        if not vivo:
            self.estado_patrol = "PATROL"
        elif self.estado_patrol == "PATROL" and (
            distancia <= CRIATURA_RADIO_VISION or self.siempre_persigue
        ):
            self.estado_patrol = "CHASE"
        elif (
            self.estado_patrol == "CHASE"
            and distancia > CRIATURA_RADIO_PERDIDA
            and not self.siempre_persigue
        ):
            self.estado_patrol = "PATROL"
            self._nuevo_rumbo()

        if self.escape > 0:
            # Atascada: se aparta un momento hacia un lado libre.
            self.escape -= 1
            self._mover(
                math.cos(self.escape_ang) * self.vel_patrol * 1.5,
                math.sin(self.escape_ang) * self.vel_patrol * 1.5
            )
        elif self.estado_patrol == "CHASE" and distancia > 0:
            self._perseguir(jx, jy)
        else:
            self._vagar()

        self._revisar_atasco()

        # Daño por contacto.
        if (
            vivo
            and self.cd_dano == 0
            and self.hitbox.colliderect(rect_cuerpo(jugador.rect))
        ):
            jugador.recibir_dano(self.dano)
            self.cd_dano = CRIATURA_COOLDOWN_DANO

    def dibujar(self, pantalla, camara_x, camara_y):
        frames = self.frames_izq if self.mira_izq else self.frames
        total = len(frames)
        i = int(self.anim) % total
        fraccion = self.anim - int(self.anim)
        imagen = frames[i]

        # Mezcla el cuadro actual con el siguiente para que el cambio de
        # imagen no se note.
        if self.suavizar and total > 1 and fraccion > 0.02:
            imagen = imagen.copy()
            siguiente = frames[(i + 1) % total]
            siguiente.set_alpha(int(fraccion * 255))
            imagen.blit(siguiente, (0, 0))
            siguiente.set_alpha(255)

        if self.flash > 0:
            imagen = imagen.copy()
            imagen.fill((140, 140, 140, 0), special_flags=pygame.BLEND_RGB_ADD)

        if self.muerto:
            imagen = imagen.copy()
            imagen.set_alpha(
                max(0, 255 - int(255 * self.fade / CRIATURA_FADE_FRAMES))
            )

        pantalla.blit(imagen, (self.rect.x - camara_x, self.rect.y - camara_y))

        if not self.muerto and self.vida < self.vida_max:
            dibujar_barra(
                pantalla,
                self.rect.centerx - 18 - camara_x,
                self.rect.top - 8 - camara_y,
                36, 5, self.vida, self.vida_max
            )


def cargar_cofres(mapa, nombre_mapa):
    """Cofres del mapa. Si no tiene ninguno, usa el archivo de COFRES_DESDE."""
    cofres = obtener_cofres(mapa)

    origen = COFRES_DESDE.get(nombre_mapa)

    if not cofres and origen is not None and Path(origen).exists():
        print(f"[COFRES] {nombre_mapa} no tiene cofres, se toman de {Path(origen).name}")
        cofres = obtener_cofres(Mapa(origen))

    return cofres


def criaturas_en_grupos(mapa, nombre_mapa, candidatos, hojas, inicio,
                        base_inicio, grupos, escala_mapa):
    """Pone las criaturas en grupos (de un mismo tipo) en ciertas zonas."""
    cantidad_grupos, por_grupo = grupos
    centros = []

    # Elige los centros de los grupos lejos del inicio y entre sí, relajando
    # las distancias si el mapa no alcanza.
    for factor in (1.0, 0.7, 0.45, 0.25, 0.1, 0.0):
        for x, y in candidatos:
            if len(centros) >= cantidad_grupos:
                break

            if (x, y) in centros:
                continue

            if math.hypot(x - inicio[0], y - inicio[1]) < base_inicio * factor:
                continue

            if any(
                math.hypot(x - cx, y - cy) < CRIATURA_SEPARACION_GRUPOS * factor
                for cx, cy in centros
            ):
                continue

            centros.append((x, y))

        if len(centros) >= cantidad_grupos:
            break

    criaturas = []

    for k, (cx, cy) in enumerate(centros):
        hoja = hojas[k % len(hojas)]
        cercanos = sorted(
            (
                c for c in candidatos
                if math.hypot(c[0] - cx, c[1] - cy) <= CRIATURA_RADIO_GRUPO
            ),
            key=lambda c: math.hypot(c[0] - cx, c[1] - cy)
        )
        puestas = []

        for x, y in cercanos:
            if len(puestas) >= por_grupo:
                break

            if any(math.hypot(x - px, y - py) < 40 for px, py in puestas):
                continue

            try:
                criatura = Criatura(mapa, x, y, hoja, escala_mapa)
            except (pygame.error, OSError, ValueError) as error:
                print(f"[AVISO] No se pudo cargar {hoja.name}: {error}")
                break

            if not mapa.rect_libre(criatura.hitbox):
                continue

            criaturas.append(criatura)
            puestas.append((x, y))

    print(
        f"[CRIATURAS] {len(criaturas)} criaturas en {len(centros)} grupos "
        f"en {nombre_mapa}"
    )
    return criaturas


def generar_criaturas(mapa, nombre_mapa, jugador):
    """Reparte criaturas por el mapa.

    Primero intenta ponerlas lejos del jugador y separadas entre sí. Si el
    mapa es chico y no alcanza, va relajando esas distancias poco a poco
    hasta completar la cantidad pedida.
    """
    cantidad = CRIATURAS_POR_MAPA.get(nombre_mapa, 0)

    if cantidad <= 0:
        return []

    hojas = listar_hojas_criaturas()

    if not hojas:
        print("[AVISO] No se encontraron hojas *Sheet*.png en la carpeta Creatures.")
        return []

    tw, th = mapa.tilewidth, mapa.tileheight
    inicio = jugador.rect.center
    escala_mapa = CRIATURA_ESCALA_MAPA.get(nombre_mapa, 1.0)

    # Cualquier celda sin Prohibido/bloqueo donde quepa la criatura. Si no
    # sale ninguna, se prueba con requisitos más suaves.
    candidatos = []

    for solo_dibujado, escala in ((True, 0.65), (False, 0.65), (False, 0.3)):
        zona_tam = max(8, int(CRIATURA_ALTURA * escala * escala_mapa))

        for cx in range(mapa.width):
            for cy in range(mapa.height):
                if (cx, cy) in mapa.bloqueados:
                    continue

                x = (cx + 0.5) * tw
                y = (cy + 0.5) * th

                if solo_dibujado and mapa.superficie.get_at(
                    (int(x), int(y))
                ).a == 0:
                    continue

                zona = pygame.Rect(0, 0, zona_tam, zona_tam)
                zona.center = (int(x), int(y))

                if mapa.rect_libre(zona):
                    candidatos.append((x, y))

        if candidatos:
            break

    print(
        f"[CRIATURAS] {len(hojas)} hojas, {len(candidatos)} posiciones libres "
        f"en {nombre_mapa}"
    )

    random.shuffle(candidatos)
    random.shuffle(hojas)

    # La distancia al inicio no puede ser mayor a la mitad del mapa.
    base_inicio = min(CRIATURA_DIST_INICIO, max(mapa.ancho, mapa.alto) * 0.4)

    # Mapas con grupos: las criaturas salen juntas en ciertas zonas.
    if nombre_mapa in CRIATURAS_GRUPOS:
        return criaturas_en_grupos(
            mapa, nombre_mapa, candidatos, hojas, inicio, base_inicio,
            CRIATURAS_GRUPOS[nombre_mapa], escala_mapa
        )

    criaturas = []
    puestas = []

    for factor in (1.0, 0.7, 0.45, 0.25, 0.1, 0.0):
        dist_inicio = base_inicio * factor
        separacion = CRIATURA_SEPARACION * factor

        for x, y in candidatos:
            if len(criaturas) >= cantidad:
                break

            if (x, y) in puestas:
                continue

            if math.hypot(x - inicio[0], y - inicio[1]) < dist_inicio:
                continue

            if any(
                math.hypot(x - px, y - py) < separacion
                for px, py in puestas
            ):
                continue

            hoja = hojas[len(criaturas) % len(hojas)]

            try:
                criatura = Criatura(mapa, x, y, hoja, escala_mapa)
            except (pygame.error, OSError, ValueError) as error:
                print(f"[AVISO] No se pudo cargar {hoja.name}: {error}")
                hojas.remove(hoja)

                if not hojas:
                    return criaturas

                continue

            # El cuerpo real de esta criatura tiene que caber en ese lugar.
            if not mapa.rect_libre(criatura.hitbox):
                continue

            criaturas.append(criatura)
            puestas.append((x, y))

        if len(criaturas) >= cantidad:
            break

    print(f"[CRIATURAS] {len(criaturas)} criaturas creadas en {nombre_mapa}")
    return criaturas


class Jefe(Criatura):
    """Jefe final. No ataca: invoca enemigos y se mueve de lado a lado.

    Estados:
      INVOCANDO  prepara una oleada (sprite despierto, aura morada)
      PROTEGIDO  sus enemigos siguen vivos: escudo y sprite dormido
      EXPUESTO   mataste a todos sus enemigos: ahora sí recibe daño
    """

    def __init__(self, mapa, ruta_despierto, ruta_dormido, hojas_esbirros):
        self.mapa = mapa
        self.tipo = "Eldritch Entity"
        self.frames_despierto = cargar_frames_criatura(
            ruta_despierto, 1.0, JEFE_ALTURA
        )
        self.frames_dormido = cargar_frames_criatura(
            ruta_dormido, 1.0, JEFE_ALTURA
        )
        self.hojas = list(hojas_esbirros)

        ancho = max(self.frames_despierto[0].get_width(),
                    self.frames_dormido[0].get_width())
        alto = max(self.frames_despierto[0].get_height(),
                   self.frames_dormido[0].get_height())
        self.rect = pygame.Rect(0, 0, ancho, alto)
        self.pos_x = mapa.ancho / 2
        self.pos_y = alto / 2 + 4
        self._colocar_arriba()

        self.vida_max = JEFE_VIDA
        self.vida = JEFE_VIDA
        self.dano = 0
        self.puntos = PUNTOS_JEFE
        self.muerto = False
        self.eliminar = False
        self.fade = 0
        self.flash = 0
        self.escudo_flash = 0
        self.cd_dano = 0
        self._contado = False
        self.mira_izq = False

        self.estado = "INVOCANDO"
        self.t = int(JEFE_PRIMERA_OLEADA_SEG * const.FPS)
        self.espera = 0
        self.oleada = 0
        self.esbirros = []
        self.nuevos = []
        self.mensajes = ["¡El jefe despierta!"]
        self.efectos = []
        self.reloj = 0
        self.anim = 0.0
        self.dir = random.choice((-1, 1))

        # Datos que usa el modo debug (F3).
        self.patrulla_tipo = "estado"
        self.estado_patrol = self.estado
        self.ruta_patrol = []
        self.patrulla_index = 0

    def _colocar_arriba(self):
        """Lo pone arriba y al centro, en el primer lugar donde quepa."""
        for desplaz in (0, 80, -80, 160, -160, 240, -240, 320, -320):
            x = self.mapa.ancho / 2 + desplaz

            for y in range(self.rect.height // 2 + 4, int(self.mapa.alto), 8):
                prueba = self.rect.copy()
                prueba.center = (int(x), y)

                if self.mapa.rect_libre(self.hitbox_de(prueba)):
                    self.pos_x = float(x)
                    self.pos_y = float(y)
                    self.rect.center = (int(x), y)
                    return

        self.rect.center = (int(self.pos_x), int(self.pos_y))

    @property
    def protegido(self):
        return self.estado != "EXPUESTO"

    def _hay_esbirros(self):
        return any(not e.muerto for e in self.esbirros)

    def _invocar(self, jugador, cantidad=None):
        """Crea enemigos alrededor del jefe, más abajo de él."""
        self.esbirros = [e for e in self.esbirros if not e.eliminar]
        vivos = sum(1 for e in self.esbirros if not e.muerto)

        if cantidad is None:
            cantidad = JEFE_ESBIRROS_BASE + self.oleada * JEFE_ESBIRROS_POR_OLEADA

        cantidad = min(cantidad, JEFE_MAX_ESBIRROS - vivos)

        if cantidad <= 0 or not self.hojas:
            return 0

        jx, jy = jugador.rect.center
        creadas = 0

        for _ in range(cantidad):
            for _ in range(40):
                ang = random.uniform(0.1 * math.pi, 0.9 * math.pi)
                radio = random.uniform(90, 280)
                x = self.pos_x + math.cos(ang) * radio * 1.6
                y = self.pos_y + math.sin(ang) * radio

                if math.hypot(x - jx, y - jy) < 120:
                    continue

                try:
                    esbirro = Criatura(
                        self.mapa, x, y, random.choice(self.hojas),
                        JEFE_ESCALA_ESBIRROS
                    )
                except (pygame.error, OSError, ValueError):
                    continue

                if not self.mapa.rect_libre(esbirro.hitbox):
                    continue

                esbirro.siempre_persigue = True
                esbirro.estado_patrol = "CHASE"
                self.nuevos.append(esbirro)
                self.esbirros.append(esbirro)
                self.efectos.append([x, y, 0])
                creadas += 1
                break

        return creadas

    def recibir_dano(self, dano):
        if self.muerto:
            return

        if self.protegido:
            dano = dano * JEFE_DANO_PROTEGIDO
            self.escudo_flash = 10

            if dano <= 0:
                return

        self.vida -= dano
        self.flash = 6

        if self.vida <= 0:
            self.vida = 0
            self.muerto = True
            self.fade = 0
            self.mensajes.append("¡Derrotaste al jefe final!")

    def _mover_lado_a_lado(self):
        proporcion = self.vida / self.vida_max if self.vida_max else 1
        vel = JEFE_VELOCIDAD * (1 + (1 - proporcion))

        if self.estado == "EXPUESTO":
            vel *= 0.5

        nx = self.pos_x + self.dir * vel
        prueba = self.rect.copy()
        prueba.centerx = round(nx)

        if self.mapa.rect_libre(self.hitbox_de(prueba)):
            self.pos_x = nx
            self.rect.centerx = round(nx)
        else:
            self.dir = -self.dir

        # De vez en cuando cambia de sentido para no ser tan predecible.
        if random.random() < 0.002:
            self.dir = -self.dir

    def actualizar(self, jugador, colision=None):
        self.reloj += 1
        self.anim += 1 / 8

        for efecto in self.efectos:
            efecto[2] += 1
        self.efectos = [e for e in self.efectos if e[2] < 24]

        if self.flash > 0:
            self.flash -= 1

        if self.escudo_flash > 0:
            self.escudo_flash -= 1

        if self.muerto:
            self.fade += 1

            if self.fade >= JEFE_FADE_FRAMES:
                self.eliminar = True

            return

        self._mover_lado_a_lado()
        self.estado_patrol = self.estado

        if self.estado == "INVOCANDO":
            self.t -= 1

            if self.t <= 0:
                self._invocar(jugador)
                self.oleada += 1
                self.estado = "PROTEGIDO"
                self.espera = int(JEFE_INTERVALO_SEG * const.FPS)

        elif self.estado == "PROTEGIDO":
            self.espera -= 1

            if not self._hay_esbirros():
                self.estado = "EXPUESTO"
                self.t = int(JEFE_VENTANA_SEG * const.FPS)
                self.mensajes.append("¡Ahora! Atácalo antes de que invoque más")
            elif self.espera <= 0:
                self._invocar(jugador, cantidad=3)
                self.espera = int(JEFE_INTERVALO_SEG * const.FPS)

        elif self.estado == "EXPUESTO":
            self.t -= 1

            if self.t <= 0:
                self.estado = "INVOCANDO"
                self.t = int(JEFE_INVOCAR_SEG * const.FPS)
                self.mensajes.append("El jefe invoca más enemigos")

    def dibujar(self, pantalla, camara_x, camara_y):
        despierto = self.estado in ("INVOCANDO", "EXPUESTO") or self.muerto
        frames = self.frames_despierto if despierto else self.frames_dormido
        imagen = frames[int(self.anim) % len(frames)]

        # Sube y baja un poco para que se vea vivo.
        flota = int(math.sin(self.reloj / 25) * 5)
        x = self.rect.x - camara_x
        y = self.rect.y - camara_y + flota

        # Efectos de las invocaciones (anillos morados).
        for ex, ey, et in self.efectos:
            radio = 8 + et * 2
            pygame.draw.circle(
                pantalla, (190, 90, 255),
                (int(ex - camara_x), int(ey - camara_y)), radio, 3
            )

        centro = (self.rect.centerx - camara_x, self.rect.centery - camara_y + flota)
        pulso = (math.sin(self.reloj / 8) + 1) / 2

        if not self.muerto:
            tam = (self.rect.width + 60, self.rect.height + 60)
            aura = pygame.Surface(tam, pygame.SRCALPHA)
            caja = aura.get_rect()

            if self.estado == "INVOCANDO":
                pygame.draw.ellipse(aura, (170, 60, 230, 60 + int(pulso * 70)), caja)
            elif self.estado == "PROTEGIDO":
                alfa = 150 if self.escudo_flash else 55 + int(pulso * 25)
                pygame.draw.ellipse(aura, (90, 150, 255, alfa), caja)
                pygame.draw.ellipse(aura, (170, 210, 255, 190), caja, 3)
            else:
                pygame.draw.ellipse(aura, (255, 140, 60, 40 + int(pulso * 50)), caja)

            pantalla.blit(aura, aura.get_rect(center=centro))

        if self.flash > 0:
            imagen = imagen.copy()
            imagen.fill((140, 140, 140, 0), special_flags=pygame.BLEND_RGB_ADD)

        if self.muerto:
            imagen = imagen.copy()
            imagen.set_alpha(max(0, 255 - int(255 * self.fade / JEFE_FADE_FRAMES)))
            x += random.randint(-3, 3)

        pantalla.blit(imagen, (x, y))


def crear_jefe(mapa):
    """Crea al jefe con las imágenes Awaken y Dormant de la carpeta Creatures."""
    despierto = buscar_imagen_criatura("eldritch", "awak")
    dormido = buscar_imagen_criatura("eldritch", "dorm")

    if despierto is None and dormido is None:
        print("[AVISO] No se encontraron las imágenes Eldritch Entity (Awaken/Dormant).")
        return None

    despierto = despierto or dormido
    dormido = dormido or despierto

    try:
        jefe = Jefe(mapa, despierto, dormido, listar_hojas_criaturas())
    except (pygame.error, OSError, ValueError) as error:
        print(f"[AVISO] No se pudo crear al jefe: {error}")
        return None

    print(f"[JEFE] {despierto.name} / {dormido.name}, {len(jefe.hojas)} tipos de esbirros")
    return jefe


def procesar_jefes(enemigos, stats, avisos):
    """Suma los enemigos que invoca el jefe y muestra sus mensajes."""
    for enemigo in list(enemigos):
        nuevos = getattr(enemigo, "nuevos", None)

        if nuevos:
            enemigos.extend(nuevos)
            stats["total"] += len(nuevos)
            enemigo.nuevos = []

        mensajes = getattr(enemigo, "mensajes", None)

        if mensajes:
            mostrar_aviso(avisos, mensajes[-1], 2500)
            enemigo.mensajes = []


def generar_enemigos(mapa, puntos, nombre_mapa, jugador):
    """Enemigos de las capas de Tiled más las criaturas del mapa."""
    enemigos = generar_oleada(mapa, puntos, 0, jugador)
    enemigos.extend(generar_criaturas(mapa, nombre_mapa, jugador))

    if nombre_mapa in JEFES_MAPAS:
        jefe = crear_jefe(mapa)

        if jefe is not None:
            enemigos.insert(0, jefe)

    return enemigos


def golpear_todos(jugador, enemigos):
    """Ataque cuerpo a cuerpo: golpea a los enemigos normales y a las criaturas."""
    normales = [e for e in enemigos if not isinstance(e, Criatura)]
    jugador.golpear_enemigos(normales)

    criaturas = [
        e for e in enemigos if isinstance(e, Criatura) and not e.muerto
    ]

    if not criaturas:
        return

    # Zona de golpe delante del jugador, según hacia dónde mira.
    sentido = -1 if getattr(jugador, "direccion", "Derecha") == "Izquierda" else 1
    zona = rect_cuerpo(jugador.rect).inflate(70, 30)
    zona.x += sentido * 25

    for criatura in criaturas:
        if zona.colliderect(criatura.hitbox):
            criatura.recibir_dano(DANO_GOLPE_CRIATURA)


class Pincho:
    """Trampa de pinchos: se esconde, avisa, sale y se vuelve a esconder."""

    def __init__(self, cx, cy, tw, th, fase=0.0):
        self.rect = pygame.Rect(cx * tw, cy * th, tw, th)
        self.t_escondido = int(PINCHO_ESCONDIDO_SEG * const.FPS)
        self.t_aviso = int(PINCHO_AVISO_SEG * const.FPS)
        self.t_activo = int(PINCHO_ACTIVO_SEG * const.FPS)
        self.ciclo = max(1, self.t_escondido + self.t_aviso + self.t_activo)
        self.t = int(fase) % self.ciclo
        self.cd = 0

    @property
    def estado(self):
        if self.t < self.t_escondido:
            return "escondido"

        if self.t < self.t_escondido + self.t_aviso:
            return "aviso"

        return "activo"

    def altura(self):
        """Qué tan salidos están los pinchos: de 0 (escondidos) a 1 (afuera)."""
        estado = self.estado

        if estado == "escondido":
            return 0.0

        if estado == "aviso":
            return 0.3

        k = self.t - self.t_escondido - self.t_aviso
        sube = min(1.0, k / 6)
        baja = min(1.0, (self.t_activo - k) / 6)
        return max(0.0, min(sube, baja))

    def actualizar(self, jugador):
        self.t = (self.t + 1) % self.ciclo

        if self.cd > 0:
            self.cd -= 1

        if (
            self.cd == 0
            and not jugador.muerto
            and jugador.vida > 0
            and self.altura() > 0.6
            and rect_pies(jugador.rect).colliderect(self.rect.inflate(-8, -8))
        ):
            jugador.recibir_dano(DANO_PINCHO)
            self.cd = PINCHO_COOLDOWN

    def dibujar(self, pantalla, camara_x, camara_y):
        r = self.rect.move(-camara_x, -camara_y)
        placa = r.inflate(-6, -6)
        pygame.draw.rect(pantalla, (28, 26, 32), placa)
        pygame.draw.rect(pantalla, (80, 76, 88), placa, 1)

        altura = self.altura()
        estado = self.estado

        # En el aviso la punta parpadea para que se note que ya va a salir.
        if estado == "aviso" and (self.t // 5) % 2:
            color = (255, 200, 80)
        elif estado == "aviso":
            color = (220, 110, 60)
        else:
            color = (215, 220, 230)

        for i in range(3):
            for j in range(3):
                hx = r.x + 7 + i * 9
                hy = r.y + 10 + j * 8
                pygame.draw.circle(pantalla, (10, 8, 12), (hx, hy), 2)

                if altura > 0:
                    punta = 2 + int(altura * 8)
                    pygame.draw.polygon(
                        pantalla, color,
                        [(hx - 3, hy + 2), (hx + 3, hy + 2), (hx, hy + 2 - punta)]
                    )
                    pygame.draw.polygon(
                        pantalla, (110, 112, 126),
                        [(hx - 3, hy + 2), (hx + 3, hy + 2), (hx, hy + 2 - punta)],
                        1
                    )


def obtener_pinchos(mapa, nombre_mapa, evitar=None):
    """Crea las trampas de pinchos del mapa.

    Si el mapa tiene una capa de pinchos (nombre con pincho, spike o trampa)
    se usan sus tiles. Si no, se reparten solos por el piso (en PINCHOS_POR_MAPA)
    en grupos de 1 a 3 celdas seguidas que salen una tras otra, como una ola.
    """
    tw, th = mapa.tilewidth, mapa.tileheight
    ciclo = int(
        (PINCHO_ESCONDIDO_SEG + PINCHO_AVISO_SEG + PINCHO_ACTIVO_SEG) * const.FPS
    )
    pinchos = []

    # 1) Capa pintada en Tiled.
    for capa in iterar_capas(mapa.tmx.layers):
        if not isinstance(capa, pytmx.TiledTileLayer):
            continue

        if not es_nombre_pinchos(capa.name):
            continue

        ox, oy = mapa.offsets.get(capa.name or "", (0.0, 0.0))
        dx, dy = round(ox / tw), round(oy / th)
        celdas = [(x + dx, y + dy) for x, y, gid in capa.iter_data() if gid != 0]

        for grupo in agrupar_tiles(celdas):
            fase = random.uniform(0, ciclo)

            for k, (x, y) in enumerate(sorted(grupo)):
                pinchos.append(
                    Pincho(x, y, tw, th, fase + k * PINCHO_RETRASO_FRAMES)
                )

    if pinchos:
        print(f"[PINCHOS] {len(pinchos)} pinchos desde la capa del mapa")
        return pinchos

    # 2) Reparto automático.
    cantidad = PINCHOS_POR_MAPA.get(nombre_mapa, 0)

    if cantidad <= 0:
        return []

    celdas_tp = set()
    for celdas in mapa.teletransportadores.values():
        celdas_tp |= celdas

    centros_tp = [((x + 0.5) * tw, (y + 0.5) * th) for x, y in celdas_tp]
    candidatas = {}

    for cx in range(mapa.width):
        for cy in range(mapa.height):
            if (cx, cy) in mapa.bloqueados or (cx, cy) in celdas_tp:
                continue

            x = (cx + 0.5) * tw
            y = (cy + 0.5) * th

            if mapa.superficie.get_at((int(x), int(y))).a == 0:
                continue

            # Solo en pasillos: con paso libre a los dos lados en algún eje.
            libre_h = (
                (cx - 1, cy) not in mapa.bloqueados
                and (cx + 1, cy) not in mapa.bloqueados
            )
            libre_v = (
                (cx, cy - 1) not in mapa.bloqueados
                and (cx, cy + 1) not in mapa.bloqueados
            )

            if not (libre_h or libre_v):
                continue

            if evitar is not None and math.hypot(
                x - evitar[0], y - evitar[1]
            ) < PINCHO_DIST_INICIO:
                continue

            if any(math.hypot(x - tx, y - ty) < 64 for tx, ty in centros_tp):
                continue

            candidatas[(cx, cy)] = (libre_h, libre_v)

    orden = list(candidatas.keys())
    random.shuffle(orden)
    usadas = set()
    centros = []
    grupos = 0

    for cx, cy in orden:
        if grupos >= cantidad:
            break

        if (cx, cy) in usadas:
            continue

        x = (cx + 0.5) * tw
        y = (cy + 0.5) * th

        if any(math.hypot(x - px, y - py) < PINCHO_SEPARACION for px, py in centros):
            continue

        libre_h, libre_v = candidatas[(cx, cy)]
        paso = (1, 0) if libre_h else (0, 1)
        largo = random.randint(1, 3)
        celdas = [(cx, cy)]

        for k in range(1, largo):
            siguiente = (cx + paso[0] * k, cy + paso[1] * k)

            if siguiente in candidatas and siguiente not in usadas:
                celdas.append(siguiente)
            else:
                break

        fase = random.uniform(0, ciclo)

        for k, (x2, y2) in enumerate(celdas):
            pinchos.append(Pincho(x2, y2, tw, th, fase + k * PINCHO_RETRASO_FRAMES))
            usadas.add((x2, y2))

        centros.append((x, y))
        grupos += 1

    print(f"[PINCHOS] {len(pinchos)} pinchos en {grupos} grupos en {nombre_mapa}")
    return pinchos


def cargar_nivel(nombre_mapa):
    """Carga un mapa y devuelve el mapa, su posición inicial y sus marcadores."""
    mapa = Mapa(MAPAS_DISPONIBLES[nombre_mapa])
    spawn = mapa.obtener_posicion_inicial()
    puntos = obtener_puntos_spawn(mapa)
    return mapa, spawn, puntos


def colocar_jugador(jugador, mapa, x, y):
    """Coloca al jugador en (x, y) o en el punto libre más cercano.

    Evita que aparezca dentro de una zona Prohibido y no pueda moverse.
    """
    rect = jugador.rect.copy()

    for radio in range(0, 400, 8):
        pasos = 1 if radio == 0 else 16

        for k in range(pasos):
            ang = 2 * math.pi * k / pasos
            rect.center = (
                int(x + math.cos(ang) * radio),
                int(y + math.sin(ang) * radio)
            )

            if not mapa.pisa_bloqueo_pies(rect):
                jugador.rect.center = rect.center
                return

    jugador.rect.center = (int(x), int(y))


# ------------------------------------------------------------------
# HUD y avisos
# ------------------------------------------------------------------

def mostrar_aviso(avisos, texto, ms=1500):
    avisos["texto"] = texto
    avisos["hasta"] = pygame.time.get_ticks() + ms


def beber_con_aviso(jugador, avisos):
    resultado = jugador.beber()

    if resultado == "llena":
        mostrar_aviso(avisos, "Tu vida ya está llena")
    elif resultado == "sin_pociones":
        mostrar_aviso(avisos, "No tienes pócimas, busca un cofre")


def activar_arma_con_aviso(jugador, avisos):
    resultado = jugador.activar_arma()

    if resultado == "ok":
        mostrar_aviso(avisos, "¡Pistola activada!", 1200)
    elif resultado == "guardada":
        mostrar_aviso(avisos, "Pistola guardada", 1000)
    elif resultado == "sin_balas":
        mostrar_aviso(avisos, "No tienes balas, busca un cofre")


def dibujar_aviso(pantalla, avisos):
    if pygame.time.get_ticks() >= avisos["hasta"]:
        return

    fuente = obtener_fuente(22)
    sombra = fuente.render(avisos["texto"], True, (0, 0, 0))
    texto = fuente.render(avisos["texto"], True, (255, 235, 130))
    x = const.WIDTH_WINDOW // 2 - texto.get_width() // 2

    pantalla.blit(sombra, (x + 2, 72))
    pantalla.blit(texto, (x, 70))


def dibujar_mira(pantalla):
    """Dibuja una mirilla cuando la pistola está activa."""
    mx, my = pygame.mouse.get_pos()
    color = (255, 80, 60)

    pygame.draw.circle(pantalla, color, (mx, my), 9, 2)
    pygame.draw.line(pantalla, color, (mx - 15, my), (mx - 5, my), 2)
    pygame.draw.line(pantalla, color, (mx + 5, my), (mx + 15, my), 2)
    pygame.draw.line(pantalla, color, (mx, my - 15), (mx, my - 5), 2)
    pygame.draw.line(pantalla, color, (mx, my + 5), (mx, my + 15), 2)


def dibujar_efecto_cura(pantalla, jugador, camara_x, camara_y):
    """Muestra el número de vida recuperada sobre el jugador."""
    ahora = pygame.time.get_ticks()

    if ahora >= jugador.cura_texto_hasta or jugador.ultima_cura <= 0:
        return

    restante = jugador.cura_texto_hasta - ahora
    subida = int((1200 - restante) / 1200 * 30)

    texto = obtener_fuente(20).render(
        f"+{jugador.ultima_cura}",
        True,
        (90, 255, 120)
    )

    x = jugador.rect.centerx - texto.get_width() // 2 - camara_x
    y = jugador.rect.top - 8 - subida - camara_y

    pantalla.blit(texto, (x, y))


def dibujar_corazon(pantalla, x, y, tam, lleno):
    """Corazón lleno o solo contorno, así no depende solo del color."""
    puntos = []
    for i in range(40):
        t = i / 40 * 2 * math.pi
        px = 16 * math.sin(t) ** 3
        py = -(13 * math.cos(t) - 5 * math.cos(2 * t)
               - 2 * math.cos(3 * t) - math.cos(4 * t))
        puntos.append((x + px * tam / 32, y + py * tam / 32))

    color = (230, 60, 80)
    if lleno:
        pygame.draw.polygon(pantalla, color, puntos)
    else:
        pygame.draw.polygon(pantalla, (200, 200, 200), puntos, 2)


def formato_tiempo(ms):
    total = max(0, int(ms // 1000))
    return f"{total // 60:02d}:{total % 60:02d}"


def dibujar_barra_hud(pantalla, x, y, progreso, color, etiqueta, color_texto):
    ancho, alto = 120, 12
    pygame.draw.rect(pantalla, (20, 20, 20), (x - 1, y - 1, ancho + 2, alto + 2))
    pygame.draw.rect(pantalla, (60, 60, 60), (x, y, ancho, alto))
    if progreso > 0:
        pygame.draw.rect(
            pantalla, color, (x, y, max(1, int(ancho * progreso)), alto)
        )
    texto = obtener_fuente(14).render(etiqueta, True, color_texto)
    pantalla.blit(texto, (x + ancho + 10, y - 3))


def dibujar_hud_jugador(pantalla, jugador, stats, nombre_mapa="", restantes=0, total=0):
    """HUD arriba a la derecha: vidas, tiempo, puntaje, muertes, mapa y enemigos."""
    ahora = pygame.time.get_ticks()
    px, pw, ph = const.WIDTH_WINDOW - 400 - 10, 400, 70
    py = 10  # arriba a la derecha

    # Panel semitransparente para que se lea sobre cualquier fondo.
    panel = pygame.Surface((pw, ph), pygame.SRCALPHA)
    panel.fill((0, 0, 0, 150))
    pantalla.blit(panel, (px, py))
    pygame.draw.rect(pantalla, (220, 220, 220), (px, py, pw, ph), 1)

    # Vidas a la izquierda (la vida del jugador se reparte en corazones).
    if jugador.vida > 0 and jugador.vida_max > 0:
        llenos = math.ceil(jugador.vida / jugador.vida_max * VIDAS_HUD)
    else:
        llenos = 0

    for i in range(VIDAS_HUD):
        dibujar_corazon(pantalla, px + 26 + i * 28, py + 22, 22, i < llenos)

    # Tiempo al centro (el reloj se congela cuando el jugador muere).
    fin = stats["fin"] if stats["fin"] is not None else ahora
    transcurrido = fin - stats["inicio"]
    color_tiempo = (255, 255, 255)

    if TIEMPO_LIMITE_SEG:
        restante_ms = TIEMPO_LIMITE_SEG * 1000 - transcurrido
        mostrado = restante_ms
        if 0 < restante_ms <= SEGUNDOS_ALERTA * 1000 and (ahora // 300) % 2:
            color_tiempo = (255, 60, 60)
    else:
        mostrado = transcurrido

    t = obtener_fuente(22).render(formato_tiempo(mostrado), True, color_tiempo)
    pantalla.blit(t, (px + pw // 2 - t.get_width() // 2, py + 8))

    # Puntaje a la derecha.
    p = obtener_fuente(22).render(f"{stats['puntaje']:06d}", True, (255, 255, 255))
    pantalla.blit(p, (px + pw - p.get_width() - 14, py + 8))

    # Fila secundaria, más pequeña.
    fuente = obtener_fuente(14)
    muertes = fuente.render(f"Muertes: {stats['muertes']}", True, (210, 210, 210))
    pantalla.blit(muertes, (px + 14, py + 42))

    ole = fuente.render(str(nombre_mapa), True, (255, 230, 120))
    pantalla.blit(ole, (px + pw // 2 - ole.get_width() // 2, py + 42))

    ene = fuente.render(f"Enemigos: {restantes}/{total}", True, (210, 210, 210))
    pantalla.blit(ene, (px + pw - ene.get_width() - 14, py + 42))

    if jugador.muerto:
        aviso = obtener_fuente(22).render(
            "Moriste, presiona R para revivir y reiniciar el mapa",
            True, (255, 80, 80)
        )
        pantalla.blit(
            aviso,
            (const.WIDTH_WINDOW // 2 - aviso.get_width() // 2,
             const.HEIGHT_WINDOW // 2 - 60)
        )


def dibujar_barras_superiores(pantalla, jugador):
    """Pócimas y balas disponibles, arriba a la izquierda."""
    px, py = 10, 10

    panel = pygame.Surface((290, 52), pygame.SRCALPHA)
    panel.fill((0, 0, 0, 150))
    pantalla.blit(panel, (px, py))
    pygame.draw.rect(pantalla, (220, 220, 220), (px, py, 290, 52), 1)

    # Pócimas.
    col_p = (120, 255, 120) if jugador.pociones > 0 else (200, 200, 200)
    dibujar_barra_hud(
        pantalla, px + 8, py + 8,
        jugador.pociones / MAX_POCIONES, (235, 60, 90),
        f"pócimas {jugador.pociones}/{MAX_POCIONES} (E)", col_p
    )

    # Balas.
    if jugador.arma_activa:
        col_a = (255, 140, 60)
        et_a = f"balas {jugador.municion}/{MAX_BALAS} activa"
    elif jugador.municion > 0:
        col_a = (255, 220, 100)
        et_a = f"balas {jugador.municion}/{MAX_BALAS} (Q)"
    else:
        col_a = (200, 200, 200)
        et_a = f"balas 0/{MAX_BALAS}"

    dibujar_barra_hud(
        pantalla, px + 8, py + 30,
        jugador.municion / MAX_BALAS, (255, 190, 50), et_a, col_a
    )


def dibujar_debug(pantalla, enemigos, camara_x, camara_y):
    """Muestra rutas, destino y estado de cada enemigo (tecla F3)."""
    colores = {
        "segmento": (255, 220, 60),
        "waypoints": (80, 220, 255),
        "estado": (255, 90, 220),
    }
    nombres = {"segmento": "T1", "waypoints": "T2", "estado": "T3"}

    for enemigo in enemigos:
        if enemigo.muerto:
            continue

        color = colores.get(enemigo.patrulla_tipo, (255, 255, 255))
        ruta = [
            (px - camara_x, py - camara_y)
            for px, py in enemigo.ruta_patrol
        ]

        if len(ruta) >= 2:
            pygame.draw.lines(pantalla, color, True, ruta, 1)

        for punto in ruta:
            pygame.draw.circle(
                pantalla, color, (int(punto[0]), int(punto[1])), 4
            )

        if enemigo.ruta_patrol:
            destino = enemigo.ruta_patrol[
                min(enemigo.patrulla_index, len(enemigo.ruta_patrol) - 1)
            ]
            pygame.draw.line(
                pantalla,
                (255, 255, 255),
                (enemigo.rect.centerx - camara_x,
                 enemigo.rect.centery - camara_y),
                (destino[0] - camara_x, destino[1] - camara_y),
                1
            )

        etiqueta = nombres.get(enemigo.patrulla_tipo, "?")

        if enemigo.patrulla_tipo == "estado":
            etiqueta += f" {enemigo.estado_patrol}"

        texto = obtener_fuente(12).render(etiqueta, True, color)
        pantalla.blit(
            texto,
            (
                enemigo.rect.centerx - texto.get_width() // 2 - camara_x,
                enemigo.rect.top - 22 - camara_y
            )
        )


# ------------------------------------------------------------------
# Volumen, progreso guardado y menús
# ------------------------------------------------------------------

def aplicar_volumen(ajustes):
    """Aplica el volumen general, de música y de efectos.

    Se llama en cada cuadro: así también se respeta si alguna música o
    sonido se vuelve a cargar con el volumen al máximo.
    """
    general = ajustes.get("general", 1.0)
    musica = max(0.0, min(1.0, general * ajustes.get("musica", 1.0)))
    efectos = max(0.0, min(1.0, general * ajustes.get("efectos", 1.0)))
    _VOLUMEN_EFECTOS[0] = efectos

    if not pygame.mixer.get_init():
        return

    try:
        pygame.mixer.music.set_volume(musica)

        for i in range(pygame.mixer.get_num_channels()):
            pygame.mixer.Channel(i).set_volume(efectos)
    except pygame.error:
        pass


def probar_sonido(clave):
    """Reproduce un sonido corto para escuchar cómo quedó el volumen."""
    if clave not in ("general", "efectos"):
        return

    try:
        sonidos.reproducir("beberecuperarvida")
    except Exception:
        pass


class Guardado:
    """Progreso del jugador. Se guarda solo en partida.json.

    Guarda qué niveles ya se completaron, el mejor tiempo y puntaje de cada
    uno y el volumen elegido. Se escribe cada vez que cambia algo.
    """

    def __init__(self, ruta=ARCHIVO_GUARDADO):
        self.ruta = Path(ruta)
        self.completados = set()
        self.mejores = {}
        self.volumen = dict(VOLUMEN_INICIAL)
        self.cargar()

    def cargar(self):
        try:
            datos = json.loads(self.ruta.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return

        try:
            completados = datos.get("completados", [])
            self.completados = {n for n in completados if n in ORDEN_NIVELES}

            for nombre, dato in datos.get("mejores", {}).items():
                if nombre in ORDEN_NIVELES:
                    self.mejores[nombre] = {
                        "tiempo_ms": int(dato.get("tiempo_ms", 0)),
                        "puntaje": int(dato.get("puntaje", 0)),
                    }

            for clave in VOLUMEN_INICIAL:
                valor = datos.get("volumen", {}).get(clave)

                if isinstance(valor, (int, float)):
                    self.volumen[clave] = max(0.0, min(1.0, float(valor)))
        except (AttributeError, TypeError, ValueError):
            print("[AVISO] El archivo de partida tiene datos raros; se ignoran.")

    def guardar(self):
        datos = {
            "completados": [n for n in ORDEN_NIVELES if n in self.completados],
            "mejores": self.mejores,
            "volumen": {k: round(v, 2) for k, v in self.volumen.items()},
        }

        try:
            temporal = self.ruta.with_suffix(".tmp")
            temporal.write_text(
                json.dumps(datos, indent=2, ensure_ascii=False), encoding="utf-8"
            )
            os.replace(temporal, self.ruta)
        except OSError as error:
            print(f"[AVISO] No se pudo guardar la partida: {error}")

    def desbloqueado(self, nombre):
        """El primer nivel siempre está abierto; los demás, al completar el anterior."""
        if DESBLOQUEAR_TODOS:
            return True

        if nombre not in ORDEN_NIVELES:
            return False

        i = ORDEN_NIVELES.index(nombre)
        return i == 0 or ORDEN_NIVELES[i - 1] in self.completados

    def completar(self, nombre, tiempo_ms, puntaje):
        """Marca un nivel como completado y guarda de inmediato."""
        if nombre not in ORDEN_NIVELES:
            return

        self.completados.add(nombre)
        anterior = self.mejores.get(nombre, {})
        mejor_tiempo = anterior.get("tiempo_ms") or tiempo_ms
        self.mejores[nombre] = {
            "tiempo_ms": int(min(mejor_tiempo, tiempo_ms)),
            "puntaje": int(max(anterior.get("puntaje", 0), puntaje)),
        }
        self.guardar()
        print(f"[GUARDADO] {nombre} completado")

    def indice_pendiente(self):
        """Índice del primer nivel disponible que aún no se completa."""
        for i, (nombre, _, _) in enumerate(NIVELES):
            if self.desbloqueado(nombre) and nombre not in self.completados:
                return i

        return len(NIVELES) - 1


class Boton:
    def __init__(self, texto, rect, color=(70, 60, 120)):
        self.texto = texto
        self.rect = pygame.Rect(rect)
        self.color = color

    def clic(self, pos):
        return self.rect.collidepoint(pos)

    def dibujar(self, pantalla, resaltado=False):
        fondo = tuple(min(255, c + 45) for c in self.color) if resaltado else self.color
        borde = (240, 240, 250) if resaltado else (150, 150, 170)
        pygame.draw.rect(pantalla, fondo, self.rect, border_radius=8)
        pygame.draw.rect(pantalla, borde, self.rect, 2, border_radius=8)

        texto = obtener_fuente(20).render(self.texto, True, (255, 255, 255))
        pantalla.blit(texto, texto.get_rect(center=self.rect.center))


class Deslizador:
    """Barra para elegir un valor de 0 a 100% con el mouse."""

    def __init__(self, etiqueta, clave, x, y, ancho):
        self.etiqueta = etiqueta
        self.clave = clave
        self.x = x
        self.y = y
        self.barra = pygame.Rect(x, y + 26, ancho, 10)
        self.arrastrando = False

    def _valor_en(self, x):
        return round(max(0.0, min(1.0, (x - self.barra.left) / self.barra.width)), 2)

    def evento(self, ev, ajustes):
        """Devuelve (cambio, suelta): si cambió el valor y si se soltó el mouse."""
        if (
            ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1
            and self.barra.inflate(16, 28).collidepoint(ev.pos)
        ):
            self.arrastrando = True
            ajustes[self.clave] = self._valor_en(ev.pos[0])
            return True, False

        if ev.type == pygame.MOUSEMOTION and self.arrastrando:
            ajustes[self.clave] = self._valor_en(ev.pos[0])
            return True, False

        if ev.type == pygame.MOUSEBUTTONUP and ev.button == 1 and self.arrastrando:
            self.arrastrando = False
            return False, True

        return False, False

    def dibujar(self, pantalla, ajustes, activo=False):
        valor = ajustes.get(self.clave, 0.0)
        color_texto = (255, 230, 120) if activo else (225, 225, 235)

        etiqueta = obtener_fuente(18).render(self.etiqueta, True, color_texto)
        porcentaje = obtener_fuente(18).render(f"{int(round(valor * 100))}%", True, color_texto)
        pantalla.blit(etiqueta, (self.x, self.y))
        pantalla.blit(porcentaje, (self.barra.right - porcentaje.get_width(), self.y))

        pygame.draw.rect(pantalla, (20, 20, 28), self.barra.inflate(2, 2), border_radius=5)
        pygame.draw.rect(pantalla, (65, 65, 80), self.barra, border_radius=5)

        if valor > 0:
            relleno = self.barra.copy()
            relleno.width = max(4, int(self.barra.width * valor))
            pygame.draw.rect(pantalla, (130, 110, 255), relleno, border_radius=5)

        perilla = (self.barra.left + int(self.barra.width * valor), self.barra.centery)
        pygame.draw.circle(pantalla, (245, 245, 255), perilla, 10)
        pygame.draw.circle(
            pantalla, (255, 230, 120) if activo else (130, 110, 255), perilla, 10, 2
        )


class PanelVolumen:
    """Tres barras: volumen general, música y efectos.

    Con el mouse se arrastran. Con el teclado, flechas arriba y abajo para
    elegir la barra e izquierda y derecha para cambiarla.
    """

    BARRAS = (
        ("general", "Volumen general"),
        ("musica", "Música"),
        ("efectos", "Efectos"),
    )

    def __init__(self, x, y, ancho, separacion=52):
        self.deslizadores = [
            Deslizador(etiqueta, clave, x, y + i * separacion, ancho)
            for i, (clave, etiqueta) in enumerate(self.BARRAS)
        ]
        self.sel = 0

    def evento(self, ev, guardado):
        ajustes = guardado.volumen

        if ev.type == pygame.KEYDOWN:
            if ev.key == pygame.K_UP:
                self.sel = (self.sel - 1) % len(self.deslizadores)
            elif ev.key == pygame.K_DOWN:
                self.sel = (self.sel + 1) % len(self.deslizadores)
            elif ev.key in (pygame.K_LEFT, pygame.K_RIGHT):
                clave = self.deslizadores[self.sel].clave
                paso = -0.05 if ev.key == pygame.K_LEFT else 0.05
                ajustes[clave] = round(max(0.0, min(1.0, ajustes[clave] + paso)), 2)
                aplicar_volumen(ajustes)
                guardado.guardar()
                probar_sonido(clave)

        for i, deslizador in enumerate(self.deslizadores):
            cambio, suelta = deslizador.evento(ev, ajustes)

            if cambio:
                self.sel = i
                aplicar_volumen(ajustes)

            if suelta:
                guardado.guardar()
                probar_sonido(deslizador.clave)

    def dibujar(self, pantalla, ajustes):
        for i, deslizador in enumerate(self.deslizadores):
            deslizador.dibujar(pantalla, ajustes, activo=(i == self.sel))


class MenuPausa:
    """Pausa con resumen de la partida, volumen y botones."""

    ANCHO = 460
    ALTO = 480

    def __init__(self):
        self.rect = pygame.Rect(0, 0, self.ANCHO, self.ALTO)
        self.rect.center = (const.WIDTH_WINDOW // 2, const.HEIGHT_WINDOW // 2)
        x, y = self.rect.topleft

        self.panel = PanelVolumen(x + 40, y + 222, self.ANCHO - 80, 46)
        self.continuar = Boton("Continuar", (x + 40, y + self.ALTO - 84, 180, 42))
        self.niveles = Boton(
            "Niveles", (x + self.ANCHO - 220, y + self.ALTO - 84, 180, 42),
            color=(110, 60, 70)
        )

    def evento(self, ev, guardado):
        """Devuelve "continuar", "niveles" o None."""
        self.panel.evento(ev, guardado)

        if ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            if self.continuar.clic(ev.pos):
                return "continuar"

            if self.niveles.clic(ev.pos):
                return "niveles"

        return None

    def dibujar(self, pantalla, stats, tiempo_ms, nombre_mapa, vivos, ajustes):
        velo = pygame.Surface(pantalla.get_size(), pygame.SRCALPHA)
        velo.fill((0, 0, 0, 170))
        pantalla.blit(velo, (0, 0))

        x, y = self.rect.topleft
        panel = pygame.Surface(self.rect.size, pygame.SRCALPHA)
        panel.fill((15, 15, 20, 235))
        pantalla.blit(panel, self.rect)
        pygame.draw.rect(pantalla, (220, 220, 220), self.rect, 2)

        titulo = obtener_fuente(30).render("PAUSA", True, (255, 255, 255))
        pantalla.blit(titulo, (self.rect.centerx - titulo.get_width() // 2, y + 14))

        filas = [
            ("Tiempo", formato_tiempo(tiempo_ms)),
            ("Puntaje", f"{stats['puntaje']:06d}"),
            ("Muertes", str(stats["muertes"])),
            ("Mapa", str(nombre_mapa)),
            ("Enemigos", f"{vivos}/{stats['total']}"),
        ]
        fuente = obtener_fuente(18)

        for i, (etiqueta, valor) in enumerate(filas):
            fy = y + 62 + i * 28
            et = fuente.render(etiqueta, True, (200, 200, 200))
            va = fuente.render(valor, True, (255, 255, 255))
            pantalla.blit(et, (x + 40, fy))
            pantalla.blit(va, (x + self.ANCHO - 40 - va.get_width(), fy))

        pygame.draw.line(
            pantalla, (90, 90, 110), (x + 40, y + 208), (x + self.ANCHO - 40, y + 208)
        )
        self.panel.dibujar(pantalla, ajustes)

        pos = pygame.mouse.get_pos()
        self.continuar.dibujar(pantalla, self.continuar.clic(pos))
        self.niveles.dibujar(pantalla, self.niveles.clic(pos))

        ayuda = obtener_fuente(14).render(
            "P o ESC para continuar. El progreso se guarda solo.",
            True, (255, 230, 120)
        )
        pantalla.blit(ayuda, (self.rect.centerx - ayuda.get_width() // 2, y + self.ALTO - 28))


_FONDO_MENU = {}


def dibujar_fondo_menu(pantalla):
    """Fondo oscuro con degradado para los menús."""
    tam = pantalla.get_size()

    if tam not in _FONDO_MENU:
        fondo = pygame.Surface(tam)

        for y in range(tam[1]):
            t = y / max(1, tam[1] - 1)
            pygame.draw.line(
                fondo,
                (int(14 + 18 * t), int(12 + 10 * t), int(28 + 34 * t)),
                (0, y), (tam[0], y)
            )

        _FONDO_MENU[tam] = fondo

    pantalla.blit(_FONDO_MENU[tam], (0, 0))


def dibujar_candado(pantalla, cx, cy, color):
    pygame.draw.arc(pantalla, color, (cx - 7, cy - 17, 14, 20), 0, math.pi, 3)
    pygame.draw.rect(pantalla, color, (cx - 11, cy - 3, 22, 16), border_radius=3)
    pygame.draw.circle(pantalla, (30, 30, 36), (cx, cy + 5), 2)


def dibujar_palomita(pantalla, cx, cy, color):
    pygame.draw.lines(
        pantalla, color, False,
        [(cx - 10, cy), (cx - 3, cy + 8), (cx + 11, cy - 9)], 4
    )


def pantalla_volumen(window, reloj, guardado):
    """Pantalla para subir o bajar el volumen. Devuelve "salir" o None."""
    ancho, alto = const.WIDTH_WINDOW, const.HEIGHT_WINDOW
    panel = PanelVolumen(ancho // 2 - 200, alto // 2 - 70, 400, 56)
    volver = Boton("Volver", (ancho // 2 - 90, alto // 2 + 130, 180, 44))
    pygame.mouse.set_visible(True)

    while True:
        reloj.tick(const.FPS)
        aplicar_volumen(guardado.volumen)

        for ev in pygame.event.get():
            if ev.type == pygame.QUIT:
                return "salir"

            if ev.type == pygame.KEYDOWN and ev.key in (
                pygame.K_ESCAPE, pygame.K_RETURN, pygame.K_KP_ENTER
            ):
                return None

            if ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1 and volver.clic(ev.pos):
                return None

            panel.evento(ev, guardado)

        dibujar_fondo_menu(window)
        titulo = obtener_fuente(38).render("VOLUMEN", True, (255, 230, 120))
        window.blit(titulo, (ancho // 2 - titulo.get_width() // 2, alto // 2 - 160))
        panel.dibujar(window, guardado.volumen)
        volver.dibujar(window, volver.clic(pygame.mouse.get_pos()))

        ayuda = obtener_fuente(14).render(
            "Arrastra las barras, o usa las flechas del teclado",
            True, (190, 190, 210)
        )
        window.blit(ayuda, (ancho // 2 - ayuda.get_width() // 2, alto // 2 + 190))
        pygame.display.update()


def pantalla_niveles(window, reloj, guardado):
    """Pantalla con todos los niveles.

    Devuelve ("jugar", nombre_del_mapa) o ("salir", None).
    """
    ancho, alto = const.WIDTH_WINDOW, const.HEIGHT_WINDOW
    cantidad = len(NIVELES)
    columnas = cantidad if ancho >= 900 else 3
    filas = math.ceil(cantidad / columnas)
    margen, sep = 40, 16

    ancho_t = (ancho - 2 * margen - sep * (columnas - 1)) // columnas
    alto_t = 220 if filas == 1 else 160
    y0 = 125

    tarjetas = []
    for i in range(cantidad):
        col, fila = i % columnas, i // columnas
        # Centra la última fila si no está completa.
        en_fila = min(columnas, cantidad - fila * columnas)
        ancho_fila = en_fila * ancho_t + (en_fila - 1) * sep
        x_inicio = (ancho - ancho_fila) // 2
        tarjetas.append(
            pygame.Rect(
                x_inicio + col * (ancho_t + sep), y0 + fila * (alto_t + sep),
                ancho_t, alto_t
            )
        )

    boton_volumen = Boton("Volumen", (ancho // 2 - 170, alto - 70, 150, 42))
    boton_salir = Boton("Salir", (ancho // 2 + 20, alto - 70, 150, 42), color=(110, 60, 70))

    sel = guardado.indice_pendiente()
    mensaje = ""
    mensaje_hasta = 0
    pygame.mouse.set_visible(True)

    while True:
        reloj.tick(const.FPS)
        aplicar_volumen(guardado.volumen)
        ahora = pygame.time.get_ticks()
        pos = pygame.mouse.get_pos()
        intentar = False

        for ev in pygame.event.get():
            if ev.type == pygame.QUIT:
                return ("salir", None)

            if ev.type == pygame.KEYDOWN:
                if ev.key == pygame.K_RIGHT:
                    sel = min(sel + 1, cantidad - 1)
                elif ev.key == pygame.K_LEFT:
                    sel = max(sel - 1, 0)
                elif ev.key == pygame.K_DOWN:
                    sel = min(sel + columnas, cantidad - 1)
                elif ev.key == pygame.K_UP:
                    sel = max(sel - columnas, 0)
                elif ev.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                    intentar = True
                elif ev.key == pygame.K_v:
                    if pantalla_volumen(window, reloj, guardado) == "salir":
                        return ("salir", None)
                    pygame.mouse.set_visible(True)

            if ev.type == pygame.MOUSEMOTION:
                for i, rect in enumerate(tarjetas):
                    if rect.collidepoint(ev.pos):
                        sel = i

            if ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
                if boton_volumen.clic(ev.pos):
                    if pantalla_volumen(window, reloj, guardado) == "salir":
                        return ("salir", None)
                    pygame.mouse.set_visible(True)
                elif boton_salir.clic(ev.pos):
                    return ("salir", None)
                else:
                    for i, rect in enumerate(tarjetas):
                        if rect.collidepoint(ev.pos):
                            sel = i
                            intentar = True

        if intentar:
            nombre = NIVELES[sel][0]

            if guardado.desbloqueado(nombre):
                return ("jugar", nombre)

            mensaje = "Completa el nivel anterior para desbloquear este"
            mensaje_hasta = ahora + 2200

        # ----- dibujo
        dibujar_fondo_menu(window)

        titulo = obtener_fuente(40).render("PRIMER VIDEOJUEGO", True, (255, 230, 120))
        window.blit(titulo, (ancho // 2 - titulo.get_width() // 2, 30))
        sub = obtener_fuente(20).render("Elige un nivel", True, (210, 210, 230))
        window.blit(sub, (ancho // 2 - sub.get_width() // 2, 82))

        for i, (nombre, nombre_nivel, descripcion) in enumerate(NIVELES):
            rect = tarjetas[i]
            completado = nombre in guardado.completados
            libre = guardado.desbloqueado(nombre)

            if completado:
                fondo, borde, texto = (28, 66, 44), (90, 200, 120), (235, 255, 240)
            elif libre:
                fondo, borde, texto = (52, 44, 96), (170, 140, 255), (255, 255, 255)
            else:
                fondo, borde, texto = (30, 30, 36), (70, 70, 80), (120, 120, 130)

            pygame.draw.rect(window, fondo, rect, border_radius=12)

            if i == sel:
                pygame.draw.rect(
                    window, (255, 230, 120) if libre else (160, 160, 170),
                    rect.inflate(6, 6), 4, border_radius=14
                )
            else:
                pygame.draw.rect(window, borde, rect, 2, border_radius=12)

            numero = obtener_fuente(56).render(str(i + 1), True, texto)
            window.blit(numero, (rect.centerx - numero.get_width() // 2, rect.y + 14))

            nom = obtener_fuente(20).render(nombre_nivel, True, texto)
            window.blit(nom, (rect.centerx - nom.get_width() // 2, rect.y + 86))

            desc = obtener_fuente(13).render(descripcion, True, texto)
            window.blit(desc, (rect.centerx - desc.get_width() // 2, rect.y + 112))

            if filas == 1:
                icono_y = rect.y + 152
                texto_y = rect.y + 172
            else:
                icono_y = rect.y + 128
                texto_y = rect.bottom - 22

            if completado:
                dibujar_palomita(window, rect.centerx, icono_y, (110, 230, 140))
                mejor = guardado.mejores.get(nombre)

                if mejor and filas == 1:
                    datos = obtener_fuente(13).render(
                        f"{formato_tiempo(mejor['tiempo_ms'])}  |  {mejor['puntaje']:06d}",
                        True, (190, 235, 200)
                    )
                    window.blit(datos, (rect.centerx - datos.get_width() // 2, texto_y))
                    estado = obtener_fuente(13).render("Completado", True, (110, 230, 140))
                    window.blit(estado, (rect.centerx - estado.get_width() // 2, texto_y + 18))
            elif libre:
                estado = obtener_fuente(15).render("¡Disponible!", True, (255, 230, 120))
                window.blit(estado, (rect.centerx - estado.get_width() // 2, icono_y - 8))
            else:
                dibujar_candado(window, rect.centerx, icono_y, (120, 120, 130))
                if filas == 1:
                    estado = obtener_fuente(13).render("Bloqueado", True, (120, 120, 130))
                    window.blit(estado, (rect.centerx - estado.get_width() // 2, texto_y))

        if ahora < mensaje_hasta:
            aviso = obtener_fuente(18).render(mensaje, True, (255, 150, 130))
            window.blit(aviso, (ancho // 2 - aviso.get_width() // 2, alto - 112))
        else:
            ayuda = obtener_fuente(14).render(
                "Flechas y Enter, o clic para elegir. V: volumen. "
                "Tu progreso se guarda solo.",
                True, (180, 180, 205)
            )
            window.blit(ayuda, (ancho // 2 - ayuda.get_width() // 2, alto - 108))

        boton_volumen.dibujar(window, boton_volumen.clic(pos))
        boton_salir.dibujar(window, boton_salir.clic(pos))
        pygame.display.update()


def dibujar_barra_jefe(pantalla, jefe):
    """Barra de vida del jefe, abajo al centro."""
    ancho = min(540, const.WIDTH_WINDOW - 60)
    alto = 18
    x = (const.WIDTH_WINDOW - ancho) // 2
    y = const.HEIGHT_WINDOW - 48

    panel = pygame.Surface((ancho + 24, alto + 38), pygame.SRCALPHA)
    panel.fill((0, 0, 0, 160))
    pantalla.blit(panel, (x - 12, y - 24))

    nombre = obtener_fuente(16).render("ELDRITCH ENTITY", True, (235, 220, 255))
    pantalla.blit(nombre, (x, y - 21))

    if jefe.estado == "EXPUESTO":
        texto, color_texto, color = "¡VULNERABLE!", (255, 190, 90), (240, 90, 60)
    elif jefe.estado == "INVOCANDO":
        texto, color_texto, color = "Invocando...", (210, 150, 255), (170, 70, 220)
    else:
        texto, color_texto, color = "Protegido", (150, 200, 255), (80, 130, 230)

    estado = obtener_fuente(14).render(texto, True, color_texto)
    pantalla.blit(estado, (x + ancho - estado.get_width(), y - 19))

    pygame.draw.rect(pantalla, (20, 20, 20), (x - 1, y - 1, ancho + 2, alto + 2))
    pygame.draw.rect(pantalla, (60, 40, 40), (x, y, ancho, alto))

    proporcion = max(0.0, min(1.0, jefe.vida / jefe.vida_max))

    if proporcion > 0:
        pygame.draw.rect(pantalla, color, (x, y, max(1, int(ancho * proporcion)), alto))


def dibujar_victoria(pantalla, stats):
    """Pantalla de victoria cuando cae el jefe final."""
    velo = pygame.Surface(pantalla.get_size(), pygame.SRCALPHA)
    velo.fill((0, 0, 0, 150))
    pantalla.blit(velo, (0, 0))

    cx = const.WIDTH_WINDOW // 2
    cy = const.HEIGHT_WINDOW // 2
    fin = stats["fin"] if stats["fin"] is not None else pygame.time.get_ticks()

    titulo = obtener_fuente(46).render("¡VICTORIA!", True, (255, 230, 120))
    pantalla.blit(titulo, (cx - titulo.get_width() // 2, cy - 90))

    lineas = [
        f"Puntaje: {stats['puntaje']:06d}",
        f"Tiempo: {formato_tiempo(fin - stats['inicio'])}",
        f"Muertes: {stats['muertes']}",
    ]

    for i, linea in enumerate(lineas):
        texto = obtener_fuente(24).render(linea, True, (255, 255, 255))
        pantalla.blit(texto, (cx - texto.get_width() // 2, cy - 20 + i * 34))

    ayuda = obtener_fuente(18).render(
        "Enter: volver al menú de niveles", True, (255, 230, 120)
    )
    pantalla.blit(ayuda, (cx - ayuda.get_width() // 2, cy + 100))


def jugar_nivel(window, reloj, nombre_mapa, guardado):
    """Partida que empieza en un mapa. Devuelve "niveles" o "salir"."""
    mapa_actual = nombre_mapa
    menu_pausa = MenuPausa()
    salida = "salir"
    mapa, (spawn_x, spawn_y), puntos_spawn = cargar_nivel(mapa_actual)
    player1 = Jugador(x=spawn_x, y=spawn_y)
    colocar_jugador(player1, mapa, spawn_x, spawn_y)

    # Un solo grupo de monstruos por mapa: no hay más oleadas.
    enemigos = generar_enemigos(mapa, puntos_spawn, mapa_actual, player1)
    cofres = cargar_cofres(mapa, mapa_actual)
    bolas_fuego = obtener_bolas_fuego(mapa, (spawn_x, spawn_y), mapa_actual)
    pinchos = obtener_pinchos(mapa, mapa_actual, (spawn_x, spawn_y))
    balas = []
    mapa_limpio_avisado = False

    avisos = {"texto": "", "hasta": 0}
    pocion_estaba_lista = True
    arma_estaba_lista = True

    # Datos del HUD: tiempo, puntaje, muertes y total de enemigos de la oleada.
    stats = {
        "inicio": pygame.time.get_ticks(),
        "inicio_nivel": pygame.time.get_ticks(),
        "puntaje_nivel": 0,
        "fin": None,
        "puntaje": 0,
        "muertes": 0,
        "total": len(enemigos),
    }
    jugador_estaba_muerto = False
    victoria = False
    victoria_guardada = False

    # Pausa
    pausado = False
    pausa_inicio = 0
    fondo_pausa = None

    run = True
    camera_x = 0
    camera_y = 0
    debug = False

    for x, y, tipo, nombre, ejercicio in puntos_spawn:
        print(
            f"[SPAWN] capa '{nombre}': tipo {ejercicio}, "
            f"{tipo}, posición ({x:.0f}, {y:.0f})"
        )

    while run:
        reloj.tick(const.FPS)
        aplicar_volumen(guardado.volumen)

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                run = False

            # P o ESC: pausa y reanuda la partida.
            if event.type == pygame.KEYDOWN and event.key in (
                pygame.K_p, pygame.K_ESCAPE
            ):
                ahora = pygame.time.get_ticks()

                if not pausado:
                    pausado = True
                    pausa_inicio = ahora
                    fondo_pausa = window.copy()
                    pygame.mouse.set_visible(True)
                else:
                    pausado = False
                    # Se descuenta el tiempo en pausa para que no corra.
                    pausa_total = ahora - pausa_inicio
                    stats["inicio"] += pausa_total
                    stats["inicio_nivel"] += pausa_total
                    if stats["fin"] is not None:
                        stats["fin"] += pausa_total
                    avisos["hasta"] += pausa_total

                continue

            # Mientras está en pausa solo funciona el menú de pausa.
            if pausado:
                accion = menu_pausa.evento(event, guardado)

                if accion == "continuar":
                    pygame.event.post(
                        pygame.event.Event(pygame.KEYDOWN, key=pygame.K_p)
                    )
                elif accion == "niveles":
                    salida = "niveles"
                    run = False

                continue

            # Tras vencer al jefe, Enter regresa al menú de niveles.
            if victoria and event.type == pygame.KEYDOWN and event.key in (
                pygame.K_RETURN, pygame.K_KP_ENTER
            ):
                salida = "niveles"
                run = False

            # F3: muestra u oculta las rutas y estados de los enemigos.
            if event.type == pygame.KEYDOWN and event.key == pygame.K_F3:
                debug = not debug

            # R: revive y vuelve a poner los monstruos del mapa actual.
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_r and player1.muerto:
                    if player1.revivir():
                        colocar_jugador(player1, mapa, spawn_x, spawn_y)
                        enemigos = generar_enemigos(
                            mapa, puntos_spawn, mapa_actual, player1
                        )
                        balas = []
                        cofres = cargar_cofres(mapa, mapa_actual)
                        bolas_fuego = obtener_bolas_fuego(
                            mapa, (spawn_x, spawn_y), mapa_actual
                        )
                        pinchos = obtener_pinchos(mapa, mapa_actual, (spawn_x, spawn_y))
                        player1.resetear_inventario()
                        mapa_limpio_avisado = False
                        pocion_estaba_lista = True
                        arma_estaba_lista = True
                        stats["inicio"] = pygame.time.get_ticks()
                        stats["inicio_nivel"] = stats["inicio"]
                        stats["puntaje_nivel"] = 0
                        stats["fin"] = None
                        stats["puntaje"] = 0
                        victoria_guardada = False
                        stats["total"] = len(enemigos)
                        jugador_estaba_muerto = False
                        victoria = False
                        mostrar_aviso(avisos, "Mapa reiniciado", 2000)

            # Si el jugador murió, no puede atacar, beber ni usar escudo.
            if player1.muerto or player1.vida <= 0:
                continue

            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_e:
                    beber_con_aviso(player1, avisos)
                elif event.key == pygame.K_q:
                    activar_arma_con_aviso(player1, avisos)

            if event.type == pygame.MOUSEBUTTONDOWN:
                if event.button == 1:
                    # Si la pistola no está activa, el clic ataca cuerpo a cuerpo.
                    if not player1.arma_activa:
                        player1.atacar()
                        golpear_todos(player1, enemigos)

                elif event.button == 2:
                    player1.escudo()

                elif event.button == 3:
                    beber_con_aviso(player1, avisos)

                elif event.button == 4:
                    player1.atacar1()
                    golpear_todos(player1, enemigos)

                elif event.button == 6:
                    player1.atacar3()
                    golpear_todos(player1, enemigos)

                elif event.button == 7:
                    player1.atacar4()
                    golpear_todos(player1, enemigos)

            if event.type == pygame.MOUSEWHEEL and event.y > 0:
                player1.atacar2()
                golpear_todos(player1, enemigos)

        # En pausa se muestra el último cuadro con el resumen encima.
        if pausado:
            fin_pausa = stats["fin"] if stats["fin"] is not None else pausa_inicio
            vivos_pausa = sum(1 for e in enemigos if not e.muerto)
            window.blit(fondo_pausa, (0, 0))
            menu_pausa.dibujar(
                window, stats, fin_pausa - stats["inicio"], mapa_actual,
                vivos_pausa, guardado.volumen
            )
            pygame.display.update()
            continue

        # Movimiento del jugador.
        keys = pygame.key.get_pressed()
        movimiento = False
        delta_x = 0
        delta_y = 0

        if keys[pygame.K_a]:
            delta_x -= const.VELOCIDAD
            movimiento = True

        if keys[pygame.K_d]:
            delta_x += const.VELOCIDAD
            movimiento = True

        if keys[pygame.K_w]:
            delta_y -= const.VELOCIDAD
            movimiento = True

        if keys[pygame.K_s]:
            delta_y += const.VELOCIDAD
            movimiento = True

        # Al jugador solo lo detiene la capa Prohibido.
        if delta_x or delta_y:
            # Si quedó dentro de un bloqueo, se saca al punto libre más cercano
            # para que nunca pueda atravesar la capa Prohibido.
            if mapa.pisa_bloqueo_pies(player1.rect):
                colocar_jugador(
                    player1, mapa, player1.rect.centerx, player1.rect.centery
                )

            def libre(r):
                return not mapa.pisa_bloqueo_pies(r)

            # Se avanza en pasos pequeños para no saltarse paredes delgadas.
            resto_x, resto_y = delta_x, delta_y

            while resto_x or resto_y:
                paso_x = max(-4, min(4, resto_x))
                paso_y = max(-4, min(4, resto_y))
                player1.movimiento(paso_x, paso_y, libre)
                resto_x -= paso_x
                resto_y -= paso_y

        destino_tp = mapa.actualizar_teletransportadores(player1.rect)
        if destino_tp:
            player1.rect.center = destino_tp

        # Límites del mapa.
        # Se limitan los pies, no todo el sprite, para poder llegar hasta
        # las esquinas aunque la imagen tenga márgenes transparentes.
        mitad_pies = max(8, player1.rect.width // 3) // 2
        alto_pies = max(8, player1.rect.height // 6)

        player1.rect.centerx = max(
            mitad_pies, min(player1.rect.centerx, mapa.ancho - mitad_pies)
        )
        player1.rect.bottom = max(
            alto_pies, min(player1.rect.bottom, mapa.alto)
        )

        # Cofres: se abren al tocarlos con los pies.
        if not player1.muerto:
            pies = rect_pies(player1.rect)

            for cofre in cofres:
                if not cofre.abierto and cofre.rect.inflate(10, 10).colliderect(pies):
                    cofre.abierto = True
                    abrir_cofre(player1, avisos)

            cofres = [c for c in cofres if not c.abierto]

        # TP: al pisar la capa "tp" se carga el siguiente mapa, pero solo
        # si ya se derrotaron todos los monstruos del mapa actual.
        siguiente = MAPA_SIGUIENTE.get(mapa_actual)

        if siguiente and not player1.muerto and mapa.pisa_tp(player1.rect):
            quedan = any(not e.muerto for e in enemigos)

            if TP_REQUIERE_LIMPIAR and quedan:
                mostrar_aviso(
                    avisos, "Derrota a todos los monstruos para avanzar", 1000
                )
            else:
                # Pasar el tp completa este nivel: se guarda al instante y
                # se desbloquea el siguiente.
                ahora_tp = pygame.time.get_ticks()
                guardado.completar(
                    mapa_actual,
                    ahora_tp - stats["inicio_nivel"],
                    stats["puntaje"] - stats["puntaje_nivel"]
                )
                stats["inicio_nivel"] = ahora_tp
                stats["puntaje_nivel"] = stats["puntaje"]

                mapa_actual = siguiente
                mapa, (spawn_x, spawn_y), puntos_spawn = cargar_nivel(
                    mapa_actual
                )
                colocar_jugador(player1, mapa, spawn_x, spawn_y)
                enemigos = generar_enemigos(mapa, puntos_spawn, mapa_actual, player1)
                balas = []
                cofres = cargar_cofres(mapa, mapa_actual)
                bolas_fuego = obtener_bolas_fuego(mapa, (spawn_x, spawn_y), mapa_actual)
                pinchos = obtener_pinchos(mapa, mapa_actual, (spawn_x, spawn_y))
                stats["total"] = len(enemigos)
                mapa_limpio_avisado = False
                mostrar_aviso(avisos, f"Entraste a {mapa_actual}", 2000)
                continue

        # Cámara centrada en el jugador, limitada a los bordes del mapa.
        camera_x = max(
            0,
            min(
                player1.rect.x - const.WIDTH_WINDOW // 2
                + player1.rect.width // 2,
                max(mapa.ancho - const.WIDTH_WINDOW, 0)
            )
        )
        camera_y = max(
            0,
            min(
                player1.rect.y - const.HEIGHT_WINDOW // 2
                + player1.rect.height // 2,
                max(mapa.alto - const.HEIGHT_WINDOW, 0)
            )
        )

        if not movimiento and player1.animacion_actual == "walking":
            player1.cambiar_animacion("idle")
        elif movimiento and player1.animacion_actual == "idle":
            player1.cambiar_animacion("walking")

        player1.actualizar_animacion()

        # La pistola se desactiva sola al terminar su duración.
        if player1.actualizar_arma():
            mostrar_aviso(avisos, "Se acabaron las balas", 1500)

        # Apuntar y disparar mientras se mantiene pulsado el clic izquierdo.
        if player1.arma_activa and not player1.muerto and player1.vida > 0:
            mx, my = pygame.mouse.get_pos()
            objetivo_x = mx + camera_x
            objetivo_y = my + camera_y

            player1.apuntar(objetivo_x, objetivo_y)

            if pygame.mouse.get_pressed()[0]:
                bala = player1.disparar(objetivo_x, objetivo_y)
                if bala:
                    balas.append(bala)

        pygame.mouse.set_visible(
            not (player1.arma_activa and not player1.muerto)
        )

        # Actualizar enemigos y retirar los que terminaron su animación de muerte.
        for enemigo in enemigos:
            enemigo.actualizar(player1, mapa.es_caminable)

        # Enemigos que invoca el jefe y sus mensajes.
        procesar_jefes(enemigos, stats, avisos)

        # Al caer el jefe final: victoria y desaparecen sus enemigos.
        if not victoria and any(
            isinstance(e, Jefe) and e.muerto for e in enemigos
        ):
            victoria = True
            stats["fin"] = pygame.time.get_ticks()

            for e in enemigos:
                if isinstance(e, Criatura) and not isinstance(e, Jefe) and not e.muerto:
                    e.recibir_dano(10 ** 6)

        # Bolas de fuego: se mueven y dañan al jugador si lo tocan.
        for bola in bolas_fuego:
            bola.actualizar()

        # Pinchos: salen y se esconden solos y dañan si el jugador los pisa.
        for pincho in pinchos:
            pincho.actualizar(player1)

        # En los mapas con fuego extra, las bolas rebotan entre sí.
        if REBOTE_ENTRE_BOLAS and mapa_actual in MAPAS_FUEGO_EXTRA:
            rebotar_bolas(bolas_fuego)

        if not player1.muerto and player1.vida > 0:
            cuerpo = rect_cuerpo(player1.rect)

            for bola in bolas_fuego:
                if bola.rect.colliderect(cuerpo):
                    player1.recibir_dano(DANO_BOLA_FUEGO)
                    break

        # Suma puntos por cada enemigo derrotado (una sola vez por enemigo).
        for enemigo in enemigos:
            if enemigo.muerto and not getattr(enemigo, "_contado", False):
                enemigo._contado = True
                stats["puntaje"] += getattr(enemigo, "puntos", PUNTOS_POR_ENEMIGO)

        # Vencer al jefe completa el último nivel.
        if victoria and not victoria_guardada:
            victoria_guardada = True
            guardado.completar(
                mapa_actual,
                stats["fin"] - stats["inicio_nivel"],
                stats["puntaje"] - stats["puntaje_nivel"]
            )

        # Cuenta la muerte del jugador y congela el reloj.
        if player1.muerto and not jugador_estaba_muerto:
            stats["muertes"] += 1
            stats["fin"] = pygame.time.get_ticks()
        jugador_estaba_muerto = player1.muerto

        enemigos = [enemigo for enemigo in enemigos if not enemigo.eliminar]

        separar_enemigos(enemigos, mapa)
        balas = mover_balas(balas, enemigos, mapa)

        # Al derrotar a todos se abre el tp (ya no hay más oleadas).
        if (
            stats["total"] > 0
            and not mapa_limpio_avisado
            and not any(not e.muerto for e in enemigos)
        ):
            mapa_limpio_avisado = True
            mostrar_aviso(avisos, "¡Mapa limpio! Ya puedes avanzar", 3000)

        # Dibujar escenario y elementos usando el desplazamiento de la cámara.
        window.fill(const.COLOR_FONDO)
        window.blit(mapa.superficie, (-camera_x, -camera_y))

        for cofre in cofres:
            cofre.dibujar(window, camera_x, camera_y)

        for pincho in pinchos:
            pincho.dibujar(window, camera_x, camera_y)

        for enemigo in enemigos:
            enemigo.dibujar(window, camera_x, camera_y)

        for bola in bolas_fuego:
            bola.dibujar(window, camera_x, camera_y)

        player1.dibujar(window, camera_x, camera_y)

        for bala in balas:
            bala.dibujar(window, camera_x, camera_y)

        dibujar_efecto_cura(window, player1, camera_x, camera_y)

        vivos = sum(1 for e in enemigos if not e.muerto)
        dibujar_hud_jugador(
            window, player1, stats, mapa_actual, vivos, stats["total"]
        )
        dibujar_barras_superiores(window, player1)
        dibujar_aviso(window, avisos)

        for enemigo in enemigos:
            if isinstance(enemigo, Jefe) and not enemigo.muerto:
                dibujar_barra_jefe(window, enemigo)

        if victoria:
            dibujar_victoria(window, stats)

        if debug:
            dibujar_debug(window, enemigos, camera_x, camera_y)

        if player1.arma_activa and not player1.muerto:
            dibujar_mira(window)

        pygame.display.update()

    pygame.mouse.set_visible(True)
    return salida


def main():
    pygame.init()
    sonidos.iniciar()

    window = pygame.display.set_mode(
        (const.WIDTH_WINDOW, const.HEIGHT_WINDOW)
    )
    reloj = pygame.time.Clock()
    pygame.display.set_caption("Primer VideoJuego")

    guardado = Guardado()
    aplicar_volumen(guardado.volumen)

    if not MENU_NIVELES:
        jugar_nivel(window, reloj, MAPA_ACTIVO, guardado)
        pygame.quit()
        return

    # Menú de niveles <-> partida, hasta que se cierre la ventana.
    while True:
        accion, nombre = pantalla_niveles(window, reloj, guardado)

        if accion == "salir":
            break

        if jugar_nivel(window, reloj, nombre, guardado) == "salir":
            break

    pygame.mouse.set_visible(True)
    pygame.quit()


if __name__ == "__main__":
    main()