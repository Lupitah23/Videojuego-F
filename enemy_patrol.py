import random
import math
import heapq
from pathlib import Path
import pygame
import sonidos


# ============================================================
# CONFIGURACIÓN GENERAL DE ENEMIGOS
# ============================================================

ENEMIES_DIR = Path(__file__).resolve().parent / "assets" / "sriptes"

TIPOS_ENEMIGOS = [
    "Flying eye",
    "Goblin",
    "Mushroom",
    "Skeleton"
]

SONIDO_MUERTE = {
    "Skeleton": "muerteesqueleto",
    "Goblin": "muertegoblin",
    "Mushroom": "muertehongo",
    "Flying eye": "muertemurcielago",
}

# ============================================================
# BÚSQUEDA DE CAMINO (A*)
# Permite que los enemigos rodeen paredes para llegar a sus puntos.
# ============================================================

def buscar_camino(inicio, fin, colision, tam, celda, limites, max_nodos=8000):
    """
    Devuelve una lista de puntos (x, y) para ir de inicio a fin esquivando
    las zonas que colision() no deja pasar. Si no hay camino devuelve [].
    """
    columnas = int(limites[0] // celda) + 1
    filas = int(limites[1] // celda) + 1
    rect = pygame.Rect(0, 0, tam[0], tam[1])
    cache = {}

    def centro(c):
        return ((c[0] + 0.5) * celda, (c[1] + 0.5) * celda)

    def libre(c):
        if c in cache:
            return cache[c]

        if not (0 <= c[0] < columnas and 0 <= c[1] < filas):
            cache[c] = False
            return False

        cx, cy = centro(c)
        rect.center = (round(cx), round(cy))
        cache[c] = bool(colision(rect))
        return cache[c]

    def punto_libre(x, y):
        rect.center = (round(x), round(y))
        return bool(colision(rect))

    def linea_libre(a, b):
        distancia = math.hypot(b[0] - a[0], b[1] - a[1])
        pasos = max(1, int(distancia // max(4, celda / 4)))

        for i in range(1, pasos + 1):
            t = i / pasos
            if not punto_libre(
                a[0] + (b[0] - a[0]) * t,
                a[1] + (b[1] - a[1]) * t
            ):
                return False

        return True

    ini = (int(inicio[0] // celda), int(inicio[1] // celda))
    meta = (int(fin[0] // celda), int(fin[1] // celda))

    if not libre(meta):
        mejor = None
        mejor_dist = float("inf")

        for r in range(1, 4):
            for dx in range(-r, r + 1):
                for dy in range(-r, r + 1):
                    c = (meta[0] + dx, meta[1] + dy)
                    if libre(c) and math.hypot(dx, dy) < mejor_dist:
                        mejor = c
                        mejor_dist = math.hypot(dx, dy)

            if mejor:
                break

        if not mejor:
            return []

        meta = mejor

    def heuristica(c):
        return math.hypot(c[0] - meta[0], c[1] - meta[1])

    abiertos = [(heuristica(ini), 0, ini)]
    costo = {ini: 0.0}
    padre = {}
    contador = 0
    encontrado = False

    vecinos = [
        (1, 0, 1.0), (-1, 0, 1.0), (0, 1, 1.0), (0, -1, 1.0),
        (1, 1, 1.414), (1, -1, 1.414), (-1, 1, 1.414), (-1, -1, 1.414)
    ]

    while abiertos:
        _, _, actual = heapq.heappop(abiertos)

        if actual == meta:
            encontrado = True
            break

        contador += 1
        if contador > max_nodos:
            return []

        for dx, dy, paso in vecinos:
            vecino = (actual[0] + dx, actual[1] + dy)

            if not libre(vecino):
                continue

            # Sin cortar esquinas en diagonal.
            if dx and dy and not (
                libre((actual[0] + dx, actual[1]))
                and libre((actual[0], actual[1] + dy))
            ):
                continue

            nuevo = costo[actual] + paso

            if nuevo < costo.get(vecino, float("inf")):
                costo[vecino] = nuevo
                padre[vecino] = actual
                heapq.heappush(
                    abiertos,
                    (nuevo + heuristica(vecino), id(vecino), vecino)
                )

    if not encontrado:
        return []

    celdas = [meta]
    while celdas[-1] != ini:
        celdas.append(padre[celdas[-1]])
    celdas.reverse()

    puntos = [centro(c) for c in celdas[1:]]

    # El último punto es el destino real si se puede pisar.
    if punto_libre(fin[0], fin[1]):
        puntos.append((float(fin[0]), float(fin[1])))

    # Suavizado: salta puntos intermedios cuando hay línea libre.
    resultado = []
    actual = inicio
    i = 0

    while i < len(puntos):
        j = len(puntos) - 1

        while j > i and not linea_libre(actual, puntos[j]):
            j -= 1

        resultado.append(puntos[j])
        actual = puntos[j]
        i = j + 1

    return resultado


class Enemy:

    HITBOX_FACTOR = 0.55
    _cache = {}
    _fuente = None

    def __init__(self, x, y, tipo, nombre_capa, nivel=0):
        self.nombre_capa = nombre_capa
        self.tipo = tipo
        self.folder = ENEMIES_DIR / tipo
        self.escala = 0.5

        self.animaciones = self._cargar_animaciones()
        self.frames_index = 0
        self.vel_anim = 0.18
        self.vel_anim_ataque = 0.32

        self.animacion_actual = "idle"
        self.direccion = "Izquierda"

        # Estadísticas de cada tipo de enemigo.
        vida_base = {
            "Flying eye": 35,
            "Goblin": 45,
            "Mushroom": 50,
            "Skeleton": 60
        }.get(tipo, 40)

        dano_base = {
            "Flying eye": 8,
            "Goblin": 10,
            "Mushroom": 12,
            "Skeleton": 15
        }.get(tipo, 10)

        speed_base = {
            "Flying eye": 1.7,
            "Goblin": 1.4,
            "Mushroom": 1.1,
            "Skeleton": 1.5
        }.get(tipo, 1.3)

        # Dificultad progresiva por oleadas.
        factor = 1 + 0.2 * nivel

        self.vida = int(vida_base * factor)
        self.vida_max = self.vida
        self.damage = int(dano_base * factor)
        self.speed = min(speed_base * (1 + 0.05 * nivel), 2.4)

        # Parámetros de detección y persecución.
        self.rango_vision = 260
        self.radio_vision = self.rango_vision
        self.radio_perdida = self.rango_vision * 1.35

        self.velocidad_patrol = self.speed
        self.velocidad_persecucion = self.speed * 1.6
        self.estado_patrol = "PATROL"

        # Parámetros de ataque.
        self.rango_ataque = 45
        self.ultimo_ataque = 0
        self.cooldown_ataque = 600
        self.punto_dano = 0.4
        self.dano_aplicado = True

        # Datos generales de patrullaje.
        self.patrulla_tipo = "segmento"
        self.patrulla_eje = "horizontal"
        self.patrulla_distancia = 160
        self.patrulla_puntos = []
        self.patrulla_index = 0
        self.patrulla_direccion = 1
        self.ruta_patrol = []
        self._ruta_base = []

        # Si choca contra una pared durante estos frames seguidos, cambia
        # de destino en lugar de quedarse pegado.
        self._frames_trabado = 0
        self.max_frames_trabado = 40

        # Navegación para rodear paredes (se activa con configurar_navegacion).
        self.celda_camino = None
        self.limites_mapa = None
        self._camino = []
        self._camino_clave = None

        # Sistema de bloqueo.
        self.prob_bloqueo = {
            "Flying eye": 0.15,
            "Goblin": 0.25,
            "Mushroom": 0.30,
            "Skeleton": 0.40
        }.get(tipo, 0.2)

        self.reduccion_bloqueo = 0.2
        self.duracion_bloqueo = 600
        self.bloqueando = False
        self.bloqueando_hasta = 0
        self.texto_hasta = 0

        # Estado de muerte.
        self.muerto = False
        self.muerte_terminada = False
        self.tiempo_muerte = 0
        self.eliminar = False

        self.image = self.animaciones["idle"][0]
        self.rect = self.image.get_rect(center=(x, y))

        self.pos_x = float(self.rect.centerx)
        self.pos_y = float(self.rect.centery)

        # Patrullaje predeterminado.
        self.configurar_patrol_segmento("horizontal", 180)

    @property
    def hitbox(self):
        return self.rect.inflate(
            -int(self.rect.width * self.HITBOX_FACTOR),
            -int(self.rect.height * self.HITBOX_FACTOR)
        )

    def colocar(self, x, y):
        self.rect.center = (round(x), round(y))
        self.pos_x = float(self.rect.centerx)
        self.pos_y = float(self.rect.centery)

    # ========================================================
    # DIBUJO DEL ENEMIGO
    # ========================================================

    def dibujar(self, pantalla, camara_x=0, camara_y=0):
        """Dibuja el sprite, la barra de vida y el aviso de bloqueo."""
        pantalla.blit(
            self.image,
            (self.rect.x - camara_x, self.rect.y - camara_y)
        )

        if self.muerto:
            return

        # Barra de vida sobre la cabeza del enemigo.
        ancho, alto = 36, 4
        bx = self.rect.centerx - ancho // 2 - camara_x
        by = self.hitbox.top - 8 - camara_y

        proporcion = (
            max(0, min(1, self.vida / self.vida_max))
            if self.vida_max > 0
            else 0
        )

        if proporcion > 0.5:
            color = (60, 200, 80)
        elif proporcion > 0.25:
            color = (230, 190, 40)
        else:
            color = (220, 50, 50)

        pygame.draw.rect(
            pantalla, (30, 30, 30),
            (bx - 1, by - 1, ancho + 2, alto + 2)
        )
        pygame.draw.rect(pantalla, (90, 20, 20), (bx, by, ancho, alto))

        if proporcion > 0:
            pygame.draw.rect(
                pantalla,
                color,
                (bx, by, max(1, int(ancho * proporcion)), alto)
            )

        # Aviso cuando el enemigo bloquea un golpe.
        if pygame.time.get_ticks() < self.texto_hasta:
            if Enemy._fuente is None:
                Enemy._fuente = pygame.font.SysFont("arial", 13, bold=True)

            texto = Enemy._fuente.render("Bloqueó", True, (120, 200, 255))
            pantalla.blit(
                texto,
                (
                    self.rect.centerx - texto.get_width() // 2 - camara_x,
                    by - 14
                )
            )


    # EJERCICIO 1: PATRULLA A <-> B
    # El enemigo recorre un segmento y cambia de sentido al llegar a cualquiera de sus extremos.


    def _extremo_libre(self, ux, uy, distancia_max, colision):
        """Avanza en una dirección hasta donde el mapa lo permita."""
        paso = 8
        recorrido = 0
        rect = self.rect.copy()
        mejor = (float(self.pos_x), float(self.pos_y))

        while recorrido + paso <= distancia_max:
            recorrido += paso
            px = self.pos_x + ux * recorrido
            py = self.pos_y + uy * recorrido
            rect.center = (round(px), round(py))

            if not colision(rect):
                break

            mejor = (px, py)

        return mejor

    def configurar_patrol_segmento(
        self,
        axis="horizontal",
        distance=180,
        colision=None
    ):
        axis = (axis or "horizontal").lower()
        distance = max(0, float(distance))

        self.patrulla_tipo = "segmento"
        self.patrulla_eje = (
            "horizontal" if axis in {"horizontal", "x"}
            else "vertical"
        )

        self.patrulla_distancia = distance

        cx = float(self.pos_x)
        cy = float(self.pos_y)

        if self.patrulla_eje == "horizontal":
            self.patrulla_puntos = [
                (cx - distance / 2, cy),
                (cx + distance / 2, cy)
            ]
        else:
            self.patrulla_puntos = [
                (cx, cy - distance / 2),
                (cx, cy + distance / 2)
            ]

        # Si se recibe la función de colisión, los extremos A y B se acortan
        # para que el recorrido no choque con paredes.
        if colision is not None and distance > 0 and colision(self.rect):
            if self.patrulla_eje == "horizontal":
                dir_a, dir_b = (-1, 0), (1, 0)
            else:
                dir_a, dir_b = (0, -1), (0, 1)

            punto_a = self._extremo_libre(
                dir_a[0], dir_a[1], distance / 2, colision
            )
            punto_b = self._extremo_libre(
                dir_b[0], dir_b[1], distance / 2, colision
            )

            largo = math.hypot(
                punto_b[0] - punto_a[0],
                punto_b[1] - punto_a[1]
            )

            if largo >= 20:
                self.patrulla_puntos = [punto_a, punto_b]

        self.ruta_patrol = list(self.patrulla_puntos)
        self._ruta_base = list(self.ruta_patrol)

        self.patrulla_index = 0
        self.patrulla_direccion = 1
        self.estado_patrol = "PATROL"
        self._frames_trabado = 0

    # EJERCICIO 2: PATRULLA POR WAYPOINTS
    # El enemigo recorre los puntos recibidos desde Tiled.

    def configurar_patrol_waypoints(self, waypoints):
        puntos = [
            (float(x), float(y))
            for x, y in (waypoints or [])
        ]

        if len(puntos) < 2:
            return

        self.patrulla_tipo = "waypoints"
        self.ruta_patrol = puntos
        self._ruta_base = list(puntos)

        self.patrulla_index = 0
        self.patrulla_direccion = 1
        self.estado_patrol = "PATROL"
        self._frames_trabado = 0

    # EJERCICIO 3: PATRULLA CON MÁQUINA DE ESTADOS
    # Estados:
    # PATROL  = recorre su ruta.
    # CHASE   = persigue al jugador.
    # RETURN  = regresa a la ruta después de perderlo.


    def configurar_patrol_estado(
        self,
        radio_vision=160,
        radio_perdida=260,
        velocidad_patrol=1.4,
        velocidad_persecucion=2.2
    ):
        self.patrulla_tipo = "estado"

        self.radio_vision = float(radio_vision)
        self.radio_perdida = max(
            float(radio_perdida),
            self.radio_vision + 1
        )

        self.velocidad_patrol = float(velocidad_patrol)
        self.velocidad_persecucion = float(velocidad_persecucion)

        self.estado_patrol = "PATROL"

        if not self.ruta_patrol:
            self.ruta_patrol = list(
                self.patrulla_puntos or self._ruta_base
            )

        self.patrulla_index = 0

    # ========================================================
    # CARGA Y CONTROL DE ANIMACIONES
    # ========================================================

    def _fallback(self):
        surface = pygame.Surface((32, 32), pygame.SRCALPHA)
        pygame.draw.rect(surface, (255, 0, 0), (0, 0, 32, 32))
        return surface

    def _cargar_animaciones(self):
        if self.tipo in Enemy._cache:
            return Enemy._cache[self.tipo]

        animaciones = {}

        if not self.folder.exists():
            print(f"[AVISO] No existe la carpeta {self.folder}")
            surface = self._fallback()

            return {
                nombre: [surface]
                for nombre in ("idle", "run", "attack", "hit", "death")
            }

        archivos = {
            "idle": ["Idle.png", "Flight.png", "Walk.png"],
            "run": ["Run.png", "Flight.png", "Walk.png"],
            "attack": ["Attack.png"],
            "hit": ["Take Hit.png"],
            "death": ["Death.png"],
            "shield": ["Shield.png"]
        }

        for nombre_anim, candidatos in archivos.items():
            for archivo in candidatos:
                ruta = self.folder / archivo

                if not ruta.exists():
                    continue

                sheet = pygame.image.load(str(ruta)).convert_alpha()
                frames = self._fragments(sheet)

                if frames:
                    animaciones[nombre_anim] = [
                        self._escalar(frame) for frame in frames
                    ]
                    break

            if nombre_anim not in animaciones:
                if nombre_anim == "shield":
                    continue

                print(
                    f"[AVISO] {self.tipo}: "
                    f"no se encontró imagen para '{nombre_anim}'"
                )

                animaciones[nombre_anim] = [
                    self._escalar(self._fallback())
                ]

        Enemy._cache[self.tipo] = animaciones
        return animaciones

    def _escalar(self, frame):
        if frame.get_width() <= 0 or frame.get_height() <= 0:
            return frame

        ancho = int(frame.get_width() * self.escala)
        alto = int(frame.get_height() * self.escala)

        return pygame.transform.smoothscale(frame, (ancho, alto))

    def _fragments(self, sheet):
        if sheet.get_width() <= 0 or sheet.get_height() <= 0:
            return []

        frame_height = sheet.get_height()
        cols = max(1, sheet.get_width() // frame_height)
        ancho = max(1, sheet.get_width() // cols)

        frames = []

        for i in range(cols):
            frame = pygame.Surface(
                (ancho, frame_height),
                pygame.SRCALPHA
            )

            frame.blit(
                sheet,
                (0, 0),
                (i * ancho, 0, ancho, frame_height)
            )

            frames.append(frame)

        return frames

    def _cambiar_anim(self, nombre):
        if self.animacion_actual != nombre:
            self.animacion_actual = nombre
            self.frames_index = 0

    def _sonar_murcielago(self):
        if self.tipo == "Flying eye":
            sonidos.reproducir("murcielago", 2500)

    def _actualizar_animacion(self):
        anim = (
            self.animaciones.get(self.animacion_actual)
            or self.animaciones["idle"]
        )

        centro = self.rect.center

        velocidad = (
            self.vel_anim_ataque
            if self.animacion_actual == "attack"
            else self.vel_anim
        )

        self.frames_index += velocidad

        if self.frames_index >= len(anim):
            if self.animacion_actual == "death":
                self.frames_index = len(anim) - 1

                if not self.muerte_terminada:
                    self.muerte_terminada = True
                    self.tiempo_muerte = pygame.time.get_ticks()

            elif self.animacion_actual in ("attack", "hit"):
                self.animacion_actual = "idle"
                self.frames_index = 0
                anim = self.animaciones["idle"]

            else:
                self.frames_index = 0

        frame = anim[min(int(self.frames_index), len(anim) - 1)]

        # Voltear el sprite según su dirección de movimiento.
        if self.direccion == "Izquierda":
            self.image = pygame.transform.flip(frame, True, False)
        else:
            self.image = frame

        self.rect = self.image.get_rect(center=centro)

    # ========================================================
    # DAÑO Y BLOQUEO DEL ENEMIGO
    # ========================================================

    def recibir_dano(self, cantidad):
        if self.muerto:
            return

        ahora = pygame.time.get_ticks()

        if (
            not self.bloqueando
            and self.animacion_actual != "attack"
            and random.random() < self.prob_bloqueo
        ):
            self.bloqueando = True
            self.bloqueando_hasta = ahora + self.duracion_bloqueo
            self.dano_aplicado = True

            self._cambiar_anim(
                "shield" if "shield" in self.animaciones else "idle"
            )

        if self.bloqueando:
            cantidad = max(
                1,
                int(cantidad * self.reduccion_bloqueo)
            )
            self.texto_hasta = ahora + 700

        self.vida = max(0, self.vida - cantidad)

        if self.vida <= 0:
            self.muerto = True
            self.bloqueando = False
            self._cambiar_anim("death")

            sonidos.reproducir(SONIDO_MUERTE.get(self.tipo))

        elif not self.bloqueando:
            self.dano_aplicado = True
            self._cambiar_anim("hit")

    # ========================================================
    # MOVIMIENTO Y COLISIONES
    # ========================================================

    def _puede_ir(self, rect, colision):
        if colision is None:
            return True

        return colision(rect) or not colision(self.rect)

    def _mover_hacia(self, dx, dy, distancia, colision, velocidad=None):
        if distancia <= 0:
            return

        velocidad = self.speed if velocidad is None else velocidad

        nuevo_x = self.pos_x + (dx / distancia) * velocidad
        nuevo_y = self.pos_y + (dy / distancia) * velocidad

        rect_x = self.rect.copy()
        rect_x.centerx = round(nuevo_x)

        if self._puede_ir(rect_x, colision):
            self.pos_x = nuevo_x
            self.rect.centerx = round(self.pos_x)

        rect_y = self.rect.copy()
        rect_y.centery = round(nuevo_y)

        if self._puede_ir(rect_y, colision):
            self.pos_y = nuevo_y
            self.rect.centery = round(self.pos_y)

    def _waypoint_mas_cercano(self):
        if not self.ruta_patrol:
            return 0

        mejor_index = 0
        mejor_distancia = float("inf")

        for index, punto in enumerate(self.ruta_patrol):
            distancia = math.hypot(
                punto[0] - self.pos_x,
                punto[1] - self.pos_y
            )

            if distancia < mejor_distancia:
                mejor_distancia = distancia
                mejor_index = index

        return mejor_index

    # ========================================================
    # RECORRIDO DE RUTAS
    # ========================================================

    def configurar_navegacion(self, celda, limites):
        """Activa la búsqueda de camino con el tamaño de celda del mapa."""
        self.celda_camino = max(8, int(celda))
        self.limites_mapa = (float(limites[0]), float(limites[1]))
        self._camino = []
        self._camino_clave = None

    def _destino_con_camino(self, target, colision):
        """
        Devuelve el siguiente punto al que debe caminar para llegar a target
        rodeando paredes. Si no hay navegación, devuelve target.
        """
        if not self.celda_camino or colision is None:
            return target

        clave = (round(target[0]), round(target[1]))

        if self._camino_clave != clave:
            self._camino_clave = clave
            self._camino = buscar_camino(
                (self.pos_x, self.pos_y),
                target,
                colision,
                (self.rect.width, self.rect.height),
                self.celda_camino,
                self.limites_mapa
            )

        while self._camino and math.hypot(
            self._camino[0][0] - self.pos_x,
            self._camino[0][1] - self.pos_y
        ) <= 6:
            self._camino.pop(0)

        if self._camino:
            return self._camino[0]

        return target

    def _saltar_destino(self):
        """Cambia de destino cuando el enemigo se queda atorado."""
        self._frames_trabado = 0
        self._camino_clave = None

        if not self.ruta_patrol:
            return

        if self.patrulla_tipo == "segmento":
            self.patrulla_index = 0 if self.patrulla_index == 1 else 1
            self.patrulla_direccion = 1 if self.patrulla_index == 1 else -1
        else:
            self.patrulla_index = (
                self.patrulla_index + 1
            ) % len(self.ruta_patrol)

    def _patrullar_ruta(self, colision, velocidad=None):
        if not self.ruta_patrol:
            return False

        target = self.ruta_patrol[self.patrulla_index]

        dx = target[0] - self.pos_x
        dy = target[1] - self.pos_y
        distancia = math.hypot(dx, dy)

        if distancia <= 2:
            if self.patrulla_tipo == "segmento":
                self.patrulla_index += self.patrulla_direccion

                if self.patrulla_index >= len(self.ruta_patrol):
                    self.patrulla_index = len(self.ruta_patrol) - 2
                    self.patrulla_direccion = -1

                elif self.patrulla_index < 0:
                    self.patrulla_index = 1
                    self.patrulla_direccion = 1

            else:
                self.patrulla_index = (
                    self.patrulla_index + 1
                ) % len(self.ruta_patrol)

            target = self.ruta_patrol[self.patrulla_index]

            dx = target[0] - self.pos_x
            dy = target[1] - self.pos_y
            distancia = math.hypot(dx, dy)

        if distancia > 0:
            self.direccion = (
                "Izquierda" if dx < 0 else "Derecha"
            )

            velocidad_real = (
                velocidad
                if velocidad is not None
                else self.velocidad_patrol
            )

            # En rutas de waypoints rodea las paredes con búsqueda de camino.
            if self.patrulla_tipo != "segmento":
                destino = self._destino_con_camino(target, colision)
                mdx = destino[0] - self.pos_x
                mdy = destino[1] - self.pos_y
                mdist = math.hypot(mdx, mdy)

                if mdist > 0:
                    dx, dy, distancia = mdx, mdy, mdist
                    self.direccion = (
                        "Izquierda" if dx < 0 else "Derecha"
                    )

            antes_x, antes_y = self.pos_x, self.pos_y

            self._mover_hacia(
                dx,
                dy,
                distancia,
                colision,
                velocidad=velocidad_real
            )

            movido = math.hypot(
                self.pos_x - antes_x,
                self.pos_y - antes_y
            )

            # Detección de atasco contra paredes.
            if movido < velocidad_real * 0.3:
                self._frames_trabado += 1

                if self._frames_trabado >= self.max_frames_trabado:
                    self._saltar_destino()
            else:
                self._frames_trabado = 0

            self._cambiar_anim("run")
            return True

        return False

    def _cerca_del_jugador(self, jugador, distancia):
        return (
            distancia < self.rango_ataque
            or self.hitbox.colliderect(
                jugador.rect.inflate(-18, -18)
            )
        )

    # ========================================================
    # ACTUALIZACIÓN GENERAL DEL ENEMIGO
    # ========================================================

    def actualizar(self, jugador, colision=None):
        ahora = pygame.time.get_ticks()

        if self.muerto:
            self._actualizar_animacion()

            if (
                self.muerte_terminada
                and ahora - self.tiempo_muerte > 1500
            ):
                self.eliminar = True

            return

        if self.animacion_actual == "hit":
            self._actualizar_animacion()
            return

        dx = jugador.rect.centerx - self.rect.centerx
        dy = jugador.rect.centery - self.rect.centery
        distancia = math.hypot(dx, dy)

        if self.bloqueando:
            if ahora >= self.bloqueando_hasta:
                self.bloqueando = False
                self._cambiar_anim("idle")

            else:
                self.direccion = (
                    "Izquierda" if dx < 0 else "Derecha"
                )
                self._actualizar_animacion()
                return

        if self.animacion_actual == "attack":
            anim = self.animaciones["attack"]

            if (
                not self.dano_aplicado
                and self.frames_index >= len(anim) * self.punto_dano
            ):
                self.dano_aplicado = True

                if self._cerca_del_jugador(jugador, distancia):
                    jugador.recibir_dano(self.damage)

            self._actualizar_animacion()
            return

        if jugador.muerto or jugador.vida <= 0:
            self._cambiar_anim("idle")
            self._actualizar_animacion()
            return

        # ----------------------------------------------------
        # EJERCICIO 3: MÁQUINA DE ESTADOS
        # ----------------------------------------------------

        if self.patrulla_tipo == "estado":

            # PATROL -> CHASE al detectar al jugador.
            if distancia <= self.radio_vision:
                self.estado_patrol = "CHASE"

            # CHASE -> RETURN cuando el jugador sale del
            # radio de pérdida.
            elif (
                self.estado_patrol == "CHASE"
                and distancia > self.radio_perdida
            ):
                self.estado_patrol = "RETURN"

                if self.ruta_patrol:
                    self.patrulla_index = self._waypoint_mas_cercano()

            if self.estado_patrol == "CHASE":
                self._cambiar_anim("run")

                self.direccion = (
                    "Izquierda" if dx < 0 else "Derecha"
                )

                if self._cerca_del_jugador(jugador, distancia):
                    if ahora - self.ultimo_ataque >= self.cooldown_ataque:
                        self._cambiar_anim("attack")
                        self.dano_aplicado = False
                        self.ultimo_ataque = ahora
                        self._sonar_murcielago()

                    else:
                        self._cambiar_anim("idle")

                else:
                    # La persecución es más rápida que la patrulla.
                    self._mover_hacia(
                        dx,
                        dy,
                        distancia,
                        colision,
                        velocidad=self.velocidad_persecucion
                    )

            elif self.estado_patrol == "RETURN":

                if self.ruta_patrol:
                    self.patrulla_index = self._waypoint_mas_cercano()

                    target = self.ruta_patrol[self.patrulla_index]

                    target_dx = target[0] - self.pos_x
                    target_dy = target[1] - self.pos_y

                    distancia_target = math.hypot(
                        target_dx,
                        target_dy
                    )

                    if distancia_target <= 12:
                        self.estado_patrol = "PATROL"

                    else:
                        self.direccion = (
                            "Izquierda"
                            if target_dx < 0
                            else "Derecha"
                        )

                        antes_x, antes_y = self.pos_x, self.pos_y

                        # Regresa a la ruta rodeando paredes.
                        destino = self._destino_con_camino(target, colision)
                        rdx = destino[0] - self.pos_x
                        rdy = destino[1] - self.pos_y
                        rdist = math.hypot(rdx, rdy)

                        if rdist > 0:
                            target_dx, target_dy = rdx, rdy
                            distancia_target = rdist
                            self.direccion = (
                                "Izquierda" if target_dx < 0 else "Derecha"
                            )

                        self._mover_hacia(
                            target_dx,
                            target_dy,
                            distancia_target,
                            colision,
                            velocidad=self.velocidad_persecucion
                        )

                        movido = math.hypot(
                            self.pos_x - antes_x,
                            self.pos_y - antes_y
                        )

                        # Si se atora regresando, retoma la patrulla.
                        if movido < self.velocidad_persecucion * 0.3:
                            self._frames_trabado += 1

                            if self._frames_trabado >= self.max_frames_trabado:
                                self._frames_trabado = 0
                                self.estado_patrol = "PATROL"
                        else:
                            self._frames_trabado = 0

                        self._cambiar_anim("run")

                else:
                    self.estado_patrol = "PATROL"

            else:
                self._patrullar_ruta(
                    colision,
                    self.velocidad_patrol
                )

        # ----------------------------------------------------
        # EJERCICIOS 1 Y 2: SOLO PATRULLAN
        # No persiguen al jugador, solo lo atacan si lo tienen
        # pegado. La persecución es exclusiva del ejercicio 3.
        # ----------------------------------------------------

        else:
            if self._cerca_del_jugador(jugador, distancia):
                self.direccion = (
                    "Izquierda" if dx < 0 else "Derecha"
                )

                if ahora - self.ultimo_ataque >= self.cooldown_ataque:
                    self._cambiar_anim("attack")
                    self.dano_aplicado = False
                    self.ultimo_ataque = ahora
                    self._sonar_murcielago()

                else:
                    self._cambiar_anim("idle")

            else:
                self._patrullar_ruta(
                    colision,
                    self.velocidad_patrol
                )

        self._actualizar_animacion()


# ============================================================
# CLASE EJERCICIO 1: PATRULLA A <-> B
# Permite configurar el eje y la distancia del recorrido.
# ============================================================

class EnemyEjercicio1(Enemy):

    def __init__(
        self,
        x,
        y,
        tipo,
        nombre_capa="enemigo",
        nivel=0,
        eje="horizontal",
        distancia=180
    ):
        super().__init__(
            x,
            y,
            tipo,
            nombre_capa,
            nivel=nivel
        )

        self.configurar_patrol_segmento(eje, distancia)


# ============================================================
# CLASE EJERCICIO 2: PATRULLA POR WAYPOINTS
# Recibe las coordenadas leídas desde Tiled.
# ============================================================

class EnemyEjercicio2(Enemy):

    def __init__(
        self,
        x,
        y,
        tipo,
        nombre_capa="enemigo",
        nivel=0,
        waypoints=None,
        velocidad_patrol=1.2
    ):
        super().__init__(
            x,
            y,
            tipo,
            nombre_capa,
            nivel=nivel
        )

        if waypoints:
            self.configurar_patrol_waypoints(waypoints)

        self.velocidad_patrol = float(velocidad_patrol)


# ============================================================
# CLASE EJERCICIO 3: PATRULLA CON MÁQUINA DE ESTADOS
# Patrulla, persigue al jugador y regresa a su ruta.
# ============================================================

class EnemyEjercicio3(EnemyEjercicio2):

    def __init__(
        self,
        x,
        y,
        tipo,
        nombre_capa="enemigo",
        nivel=0,
        waypoints=None,
        radio_vision=160,
        radio_perdida=260,
        velocidad_patrol=1.2,
        velocidad_persecucion=2.1
    ):
        super().__init__(
            x,
            y,
            tipo,
            nombre_capa,
            nivel=nivel,
            waypoints=waypoints,
            velocidad_patrol=velocidad_patrol
        )

        self.configurar_patrol_estado(
            radio_vision=radio_vision,
            radio_perdida=radio_perdida,
            velocidad_patrol=velocidad_patrol,
            velocidad_persecucion=velocidad_persecucion
        )


# ============================================================
# FUNCIÓN PARA CREAR EL ENEMIGO SEGÚN EL EJERCICIO
# 1 = Patrulla A <-> B
# 2 = Patrulla por waypoints
# 3 = Máquina de estados
# ============================================================

def crear_enemy_por_ejercicio(
    ejercicio,
    x,
    y,
    tipo,
    nombre_capa="enemigo",
    **kwargs
):
    if ejercicio == 1:
        return EnemyEjercicio1(
            x, y, tipo, nombre_capa, **kwargs
        )

    if ejercicio == 2:
        return EnemyEjercicio2(
            x, y, tipo, nombre_capa, **kwargs
        )

    if ejercicio == 3:
        return EnemyEjercicio3(
            x, y, tipo, nombre_capa, **kwargs
        )

    return Enemy(
        x, y, tipo, nombre_capa, **kwargs
    )