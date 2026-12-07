import math

import pygame
from pathlib import Path
import constantes as const
import sonidos

ASSETS_DIR = Path(__file__).resolve().parent / "assets" / "sriptes"
PRINCIPAL_DIR = ASSETS_DIR / "Principal"

# Escala con la que se cargan todos los sprites del personaje.
ESCALA = 1.0

# Qué archivo de la carpeta Principal usa cada animación.
# Los nombres se comparan sin mayúsculas, espacios, guiones ni extensión,
# así que "ATTACK 1", "attack_1" y "Attack1.png" son lo mismo.
ARCHIVOS = {
    "walking": "WALK",
    "idle": "IDLE",
    "attack1": "ATTACK 1",
    "attack2": "ATTACK 2",
    "attack3": "ATTACK 3",
    "attack4": "ATTACK 1",
    "shield": "BLOCK",
    "drinking": "BLOCK",      # no hay sprite de beber, se reutiliza BLOCK
    "dying": "DEATH",
    "hurt": "HURT",
    "falling": "JUMP-FALL",
}

# Si el programa detecta mal cuántos frames tiene una hoja, escríbelo aquí.
# Ejemplo: CANTIDAD_FRAMES = {"idle": 10, "attack1": 7}
CANTIDAD_FRAMES = {}

# Frames por segundo de cada animación. Se avanza con el reloj real,
# así la velocidad no depende de los FPS del juego. Sube el número para
# que vaya más rápida y bájalo para que vaya más lenta.
FPS_ANIMACION = {
    "walking": 12,
    "idle": 8,
    "attack1": 14,
    "attack2": 14,
    "attack3": 14,
    "attack4": 14,
    "shield": 10,
    "drinking": 10,
    "dying": 10,
    "hurt": 12,
    "falling": 12,
}

# qué sonido suena con cada ataque
SONIDO_ATAQUE = {
    "attack1": "ataqueprincipal",
    "attack2": "ataqueprincipal2",
    "attack3": "ataqueprincipal3",
    "attack4": "ataqueprincipal2",
}


def _normalizar(texto):
    return (
        texto.lower()
        .replace(" ", "")
        .replace("-", "")
        .replace("_", "")
    )


class Bala:
    def __init__(self, x, y, dx, dy):
        self.x = float(x)
        self.y = float(y)
        self.velocidad = 12.0
        self.vx = dx * self.velocidad
        self.vy = dy * self.velocidad
        self.dano = 15
        self.alcance = 520  # distancia máxima que recorre
        self.recorrido = 0.0
        self.viva = True
        self.rect = pygame.Rect(0, 0, 8, 8)
        self.rect.center = (round(x), round(y))

    def avanzar(self, fraccion=1.0):
        self.x += self.vx * fraccion
        self.y += self.vy * fraccion
        self.recorrido += self.velocidad * fraccion
        self.rect.center = (round(self.x), round(self.y))
        if self.recorrido >= self.alcance:
            self.viva = False

    def dibujar(self, pantalla, camara_x=0, camara_y=0):
        sx = self.x - camara_x
        sy = self.y - camara_y
        pygame.draw.line(pantalla, (255, 200, 80), (sx - self.vx * 1.6, sy - self.vy * 1.6), (sx, sy), 3)
        pygame.draw.circle(pantalla, (255, 245, 200), (int(sx), int(sy)), 3)


class Player():
    def __init__(self, x, y):
        self.frames = {
            clave: self.cargar_hoja(clave) for clave in ARCHIVOS
        }

        self.frames_index = 0
        self._t_anim = pygame.time.get_ticks()
        self.animacion_actual = "idle"
        self.image = self.frames[self.animacion_actual][0]

        # La hitbox se toma del primer frame de idle. Los demás frames se
        # dibujan centrados abajo de este rect, aunque sean de otro tamaño.
        self.rect = self.image.get_rect(topleft=(x, y))
        self.velocidad = const.VELOCIDAD
        self.direccion = "Derecha"
        self.ultimo_estado = "idle"
        self.muerto = False
        self.vida_max = 100
        self.vida = self.vida_max
        self.invulnerable_hasta = 0
        self.ataque_ultimo = 0
        self.cooldown_ataque = 350
        self.dano_ataque = 25
        self.alcance_ataque = 70

        # --- pócima de vida ---
        self.cooldown_pocion_ms = 15000   # cada cuánto se puede volver a beber
        self.curacion_pocion = 40         # cuánta vida cura
        self.ultima_pocion = -self.cooldown_pocion_ms  # empieza lista
        self.cura_pendiente = False
        self.ultima_cura = 0
        self.cura_texto_hasta = 0

        # --- pistola ---
        self.arma_duracion_ms = 8000      # cuánto tiempo dura activa
        self.arma_cooldown_ms = 15000     # recarga después de usarla
        self.arma_activa = False
        self.arma_hasta = 0
        self.arma_ultimo_uso = -self.arma_cooldown_ms  # empieza lista
        self.cadencia_ms = 220            # tiempo entre disparos
        self.ultimo_disparo = 0
        self.aim_dx = 1.0
        self.aim_dy = 0.0
        self.destello_hasta = 0
        self._pistola_img = None

    # ------------------------------------------------------------------
    # Carga de sprites
    # ------------------------------------------------------------------
    def _buscar_archivo(self, nombre):
        """Busca en la carpeta Principal el archivo que corresponde al nombre."""
        if not PRINCIPAL_DIR.exists():
            raise FileNotFoundError(f"No existe la carpeta: {PRINCIPAL_DIR}")

        buscado = _normalizar(nombre)

        for ruta in PRINCIPAL_DIR.iterdir():
            if ruta.is_file() and _normalizar(ruta.stem) == buscado:
                return ruta

        disponibles = ", ".join(sorted(p.name for p in PRINCIPAL_DIR.iterdir()))
        raise FileNotFoundError(
            f"No se encontró '{nombre}' en {PRINCIPAL_DIR}. "
            f"Archivos disponibles: {disponibles}"
        )

    def _detectar_cantidad(self, hoja):
        """Calcula cuántos frames tiene una hoja de una sola fila.

        Prueba las cantidades que dividen exacto el ancho y se queda con la
        mayor cuyos cortes caen en columnas totalmente transparentes. Si
        ninguna sirve, supone frames cuadrados.
        """
        ancho = hoja.get_width()
        alto = hoja.get_height()
        mascara = pygame.mask.from_surface(hoja, 1)

        def columna_vacia(x):
            return all(not mascara.get_at((x, y)) for y in range(alto))

        mejor = None

        for n in range(2, 41):
            if ancho % n != 0:
                continue

            ancho_frame = ancho // n
            if ancho_frame < alto * 0.4 or ancho_frame > alto * 3:
                continue

            cortes_limpios = all(
                columna_vacia(k * ancho_frame - 1)
                and columna_vacia(k * ancho_frame)
                for k in range(1, n)
            )

            if cortes_limpios:
                mejor = n

        if mejor is not None:
            return mejor

        return max(1, round(ancho / alto))

    def cargar_hoja(self, clave):
        """Carga una hoja de sprites en una sola fila y la corta en frames.

        Si no se indica la cantidad en CANTIDAD_FRAMES, se calcula suponiendo
        frames cuadrados (ancho de la hoja entre su alto).
        """
        ruta = self._buscar_archivo(ARCHIVOS[clave])
        hoja = pygame.image.load(str(ruta)).convert_alpha()

        ancho_hoja = hoja.get_width()
        alto_frame = hoja.get_height()

        cantidad = CANTIDAD_FRAMES.get(clave)
        if not cantidad:
            cantidad = self._detectar_cantidad(hoja)

        ancho_frame = ancho_hoja // cantidad

        if ancho_hoja % cantidad != 0:
            print(
                f"[AVISO] {ruta.name}: ancho {ancho_hoja} no es divisible "
                f"entre {cantidad} frames"
            )

        print(
            f"[SPRITE] {clave}: {ruta.name} {ancho_hoja}x{alto_frame} -> "
            f"{cantidad} frames de {ancho_frame}x{alto_frame}"
        )

        frames = []
        for i in range(cantidad):
            frame = pygame.Surface((ancho_frame, alto_frame), pygame.SRCALPHA)
            frame.blit(hoja, (0, 0), (i * ancho_frame, 0, ancho_frame, alto_frame))

            if ESCALA != 1.0:
                frame = pygame.transform.smoothscale(frame, (
                    max(1, int(frame.get_width() * ESCALA)),
                    max(1, int(frame.get_height() * ESCALA)),
                ))

            frames.append(frame)

        return frames

    def _render_animacion(self):
        frames = self.frames[self.animacion_actual]
        frame_actual = frames[int(self.frames_index) % len(frames)]

        if self.direccion == "Izquierda":
            self.image = pygame.transform.flip(frame_actual, True, False)
        else:
            self.image = frame_actual

    def cambiar_animacion(self, nombre):
        if self.muerto:
            return
        # si ya no tiene vida, lo único permitido es la animación de morir
        if self.vida <= 0 and nombre != "dying":
            return
        # mientras bebe no se puede interrumpir (solo morir)
        if self.animacion_actual == "drinking" and nombre != "dying":
            return
        # mientras cae solo se puede morir o terminar la caída
        if self.animacion_actual == "falling" and nombre not in ("dying", "idle"):
            return
        if nombre in self.frames and self.animacion_actual != nombre:
            self.animacion_actual = nombre
            self.frames_index = 0
            self.ultimo_estado = nombre
            self._render_animacion()

            # el sonido del ataque suena cuando empieza su animación
            if nombre in SONIDO_ATAQUE:
                sonidos.reproducir(SONIDO_ATAQUE[nombre])

    def movimiento(self, delta_x, delta_y, colision=None):
        if self.muerto or self.vida <= 0 or self.animacion_actual not in ("walking", "idle"):
            return

        if delta_x < 0:
            self.direccion = "Izquierda"
        elif delta_x > 0:
            self.direccion = "Derecha"

        se_movio = False

        # se prueba cada eje por separado para poder deslizarse por las paredes
        if delta_x != 0:
            nueva_rect = self.rect.move(delta_x, 0)
            if colision is None or colision(nueva_rect):
                self.rect = nueva_rect
                se_movio = True

        if delta_y != 0:
            nueva_rect = self.rect.move(0, delta_y)
            if colision is None or colision(nueva_rect):
                self.rect = nueva_rect
                se_movio = True

        # El avance de frames lo hace solo actualizar_animacion().
        self._render_animacion()

    # --- ataques ---
    def atacar(self):
        # alias de compatibilidad: mantiene funcionando el código que ya llama .atacar()
        self.atacar1()

    def golpear_enemigos(self, enemigos):
        if self.muerto or self.vida <= 0:
            return
        # no se puede golpear mientras bebe ni mientras cae
        if self.animacion_actual in ("drinking", "falling"):
            return

        ahora = pygame.time.get_ticks()
        if self.ataque_ultimo and ahora - self.ataque_ultimo < self.cooldown_ataque:
            return

        self.ataque_ultimo = ahora

        if self.direccion == "Izquierda":
            area = pygame.Rect(self.rect.left - self.alcance_ataque, self.rect.top - 10, self.alcance_ataque + self.rect.width, self.rect.height + 20)
        else:
            area = pygame.Rect(self.rect.right - 10, self.rect.top - 10, self.alcance_ataque + self.rect.width, self.rect.height + 20)

        for enemigo in enemigos:
            if enemigo.muerto or enemigo.vida <= 0:
                continue
            if area.colliderect(enemigo.hitbox):
                enemigo.recibir_dano(self.dano_ataque)

    def atacar1(self):
        self.cambiar_animacion("attack1")

    def atacar2(self):
        self.cambiar_animacion("attack2")

    def atacar3(self):
        self.cambiar_animacion("attack3")

    def atacar4(self):
        self.cambiar_animacion("attack4")

    def escudo(self):
        self.cambiar_animacion("shield")

    # --- pócima ---
    def pocion_lista(self):
        return pygame.time.get_ticks() - self.ultima_pocion >= self.cooldown_pocion_ms

    def progreso_pocion(self):
        """De 0 (recién bebida) a 1 (lista)."""
        transcurrido = pygame.time.get_ticks() - self.ultima_pocion
        return max(0.0, min(1.0, transcurrido / self.cooldown_pocion_ms))

    def segundos_pocion(self):
        restante = self.cooldown_pocion_ms - (pygame.time.get_ticks() - self.ultima_pocion)
        return max(0, math.ceil(restante / 1000))

    def beber(self):
        """Devuelve 'ok' si bebió, 'llena' si tenía la vida llena, 'recarga' si aún no está lista."""
        if self.muerto or self.vida <= 0:
            return None
        if self.animacion_actual in ("drinking", "falling"):
            return None
        if self.vida >= self.vida_max:
            return "llena"
        if not self.pocion_lista():
            return "recarga"

        self.ultima_pocion = pygame.time.get_ticks()
        self.cura_pendiente = True
        self.cambiar_animacion("drinking")
        sonidos.reproducir("beberecuperarvida")
        return "ok"

    def _aplicar_cura(self):
        antes = self.vida
        self.vida = min(self.vida_max, self.vida + self.curacion_pocion)
        self.ultima_cura = self.vida - antes
        self.cura_texto_hasta = pygame.time.get_ticks() + 1200
        self.cura_pendiente = False

    # --- pistola ---
    def arma_lista(self):
        if self.arma_activa:
            return False
        return pygame.time.get_ticks() - self.arma_ultimo_uso >= self.arma_cooldown_ms

    def progreso_arma(self):
        """Activa: va de 1 a 0 (tiempo que queda). En recarga: va de 0 a 1."""
        ahora = pygame.time.get_ticks()
        if self.arma_activa:
            restante = self.arma_hasta - ahora
            return max(0.0, min(1.0, restante / self.arma_duracion_ms))
        transcurrido = ahora - self.arma_ultimo_uso
        return max(0.0, min(1.0, transcurrido / self.arma_cooldown_ms))

    def segundos_arma(self):
        """Activa: segundos que le quedan. En recarga: segundos para que esté lista."""
        ahora = pygame.time.get_ticks()
        if self.arma_activa:
            restante = self.arma_hasta - ahora
        else:
            restante = self.arma_cooldown_ms - (ahora - self.arma_ultimo_uso)
        return max(0, math.ceil(restante / 1000))

    def activar_arma(self):
        """Devuelve 'ok' si se activó, 'activa' si ya estaba activa, 'recarga' si aún no está lista."""
        if self.muerto or self.vida <= 0:
            return None
        if self.animacion_actual in ("drinking", "falling"):
            return None
        if self.arma_activa:
            return "activa"
        if not self.arma_lista():
            return "recarga"

        self.arma_activa = True
        self.arma_hasta = pygame.time.get_ticks() + self.arma_duracion_ms
        return "ok"

    def desactivar_arma(self):
        if self.arma_activa:
            self.arma_activa = False
            self.arma_ultimo_uso = pygame.time.get_ticks()

    def actualizar_arma(self):
        """Apaga la pistola cuando se acaba el tiempo. Devuelve True en el momento en que se apaga."""
        if self.arma_activa and pygame.time.get_ticks() >= self.arma_hasta:
            self.desactivar_arma()
            return True
        return False

    def _pivote_arma(self):
        return self.rect.centerx, self.rect.centery + 4

    def apuntar(self, objetivo_x, objetivo_y):
        """Gira al personaje y a la pistola hacia el mouse."""
        px, py = self._pivote_arma()
        dx = objetivo_x - px
        dy = objetivo_y - py
        distancia = math.hypot(dx, dy)
        if distancia >= 1:
            self.aim_dx = dx / distancia
            self.aim_dy = dy / distancia

        self.direccion = "Izquierda" if self.aim_dx < 0 else "Derecha"
        self._render_animacion()

    def disparar(self, objetivo_x, objetivo_y):
        """Devuelve una Bala si pudo disparar, o None."""
        if not self.arma_activa or self.muerto or self.vida <= 0:
            return None
        if self.animacion_actual in ("drinking", "dying", "falling"):
            return None

        ahora = pygame.time.get_ticks()
        if ahora - self.ultimo_disparo < self.cadencia_ms:
            return None

        self.apuntar(objetivo_x, objetivo_y)
        self.ultimo_disparo = ahora
        self.destello_hasta = ahora + 60
        sonidos.reproducir("disparo", intervalo_ms=120)

        px, py = self._pivote_arma()
        origen_x = px + self.aim_dx * 28
        origen_y = py + self.aim_dy * 28
        return Bala(origen_x, origen_y, self.aim_dx, self.aim_dy)

    def _imagen_pistola(self):
        if self._pistola_img is None:
            img = pygame.Surface((28, 14), pygame.SRCALPHA)
            pygame.draw.rect(img, (60, 60, 70), (2, 1, 24, 6), border_radius=2)       # cuerpo
            pygame.draw.rect(img, (120, 120, 135), (16, 2, 10, 3))                      # cañón
            pygame.draw.rect(img, (110, 70, 40), (4, 6, 7, 8), border_radius=2)         # empuñadura
            self._pistola_img = img
        return self._pistola_img

    def _dibujar_pistola(self, pantalla, camara_x, camara_y):
        img = self._imagen_pistola()
        if self.aim_dx < 0:
            img = pygame.transform.flip(img, False, True)  # para que no quede de cabeza al apuntar a la izquierda
        angulo = -math.degrees(math.atan2(self.aim_dy, self.aim_dx))
        rotada = pygame.transform.rotate(img, angulo)

        px, py = self._pivote_arma()
        cx = px + self.aim_dx * 12 - camara_x
        cy = py + self.aim_dy * 12 - camara_y
        pantalla.blit(rotada, rotada.get_rect(center=(round(cx), round(cy))))

        # destello al disparar
        if pygame.time.get_ticks() < self.destello_hasta:
            fx = px + self.aim_dx * 30 - camara_x
            fy = py + self.aim_dy * 30 - camara_y
            pygame.draw.circle(pantalla, (255, 220, 120), (round(fx), round(fy)), 6)
            pygame.draw.circle(pantalla, (255, 255, 230), (round(fx), round(fy)), 3)

    def recibir_dano(self, cantidad):
        if self.muerto or self.vida <= 0:
            return

        ahora = pygame.time.get_ticks()
        if ahora < self.invulnerable_hasta:
            return

        self.vida = max(0, self.vida - cantidad)
        self.invulnerable_hasta = ahora + 500

        if self.vida <= 0:
            self.morir()
        elif self.animacion_actual not in ("drinking", "falling"):
            # animación de golpe (no interrumpe beber ni la caída)
            self.cambiar_animacion("hurt")

    def morir(self):
        if self.muerto or self.animacion_actual == "dying":
            return
        self.vida = 0
        self.cura_pendiente = False
        self.arma_activa = False
        self.cambiar_animacion("dying")

    def revivir(self):
        """Devuelve True si realmente revivió."""
        if not self.muerto:
            return False

        self.muerto = False
        self.vida = self.vida_max
        self.animacion_actual = "idle"
        self.frames_index = 0
        self.invulnerable_hasta = pygame.time.get_ticks() + 1500
        self.ultima_pocion = -self.cooldown_pocion_ms   # la pócima vuelve a estar lista
        self.arma_activa = False
        self.arma_ultimo_uso = -self.arma_cooldown_ms   # la pistola vuelve a estar lista
        self.cura_pendiente = False
        self._render_animacion()
        sonidos.reproducir("revivir")
        return True

    def actualizar_animacion(self):
        # El avance se mide con el reloj, no con los ciclos del juego.
        ahora = pygame.time.get_ticks()
        dt = min((ahora - self._t_anim) / 1000.0, 0.1)
        self._t_anim = ahora

        if self.muerto:
            return

        avance = FPS_ANIMACION.get(self.animacion_actual, 10) * dt
        frames = self.frames[self.animacion_actual]
        self.frames_index += avance

        # Animaciones que se repiten en bucle.
        if self.animacion_actual in ("walking", "idle", "falling"):
            if self.frames_index >= len(frames):
                self.frames_index %= len(frames)
            self._render_animacion()
            return

        if self.animacion_actual == "drinking" and self.cura_pendiente and self.frames_index >= len(frames) * 0.5:
            self._aplicar_cura()

        if self.frames_index >= len(frames):
            if self.animacion_actual == "dying":
                self.frames_index = len(frames) - 1
                self.muerto = True
                sonidos.reproducir("gameover")
            else:
                if self.animacion_actual == "drinking" and self.cura_pendiente:
                    self._aplicar_cura()
                self.animacion_actual = "idle"
                self.frames_index = 0

        self._render_animacion()

    def dibujar(self, pantalla, camara_x=0, camara_y=0):
        # El frame se centra en el rect y se apoya en su borde de abajo,
        # así los frames de distinto tamaño no brincan de lugar.
        x = self.rect.centerx - self.image.get_width() // 2 - camara_x
        y = self.rect.bottom - self.image.get_height() - camara_y
        pantalla.blit(self.image, (x, y))

        # la pistola se ve en la mano mientras está activa
        if self.arma_activa and not self.muerto and self.vida > 0 and self.animacion_actual not in ("drinking", "falling"):
            self._dibujar_pistola(pantalla, camara_x, camara_y)