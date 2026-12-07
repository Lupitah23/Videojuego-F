import tempfile
import unittest
from pathlib import Path

import pygame

from main import Enemy, Mapa


class TestEnemyPatrullaje(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        pygame.display.set_mode((1, 1))

    def test_segment_patrol_has_configurable_axis_and_distance(self):
        enemigo = Enemy(100, 100, "Goblin", "enemigo")

        enemigo.configurar_patrol_segmento(axis="horizontal", distance=220)

        self.assertEqual(enemigo.patrulla_tipo, "segmento")
        self.assertEqual(enemigo.patrulla_eje, "horizontal")
        self.assertEqual(enemigo.patrulla_distancia, 220)
        self.assertEqual(len(enemigo.patrulla_puntos), 2)
        self.assertEqual(enemigo.patrulla_puntos[0][0], 100 - 110)
        self.assertEqual(enemigo.patrulla_puntos[1][0], 100 + 110)

    def test_waypoints_are_loaded_from_tmx_object_layers(self):
        tmx_content = '''
        <map version="1.10" tiledversion="1.12.2" orientation="orthogonal" renderorder="right-down" width="10" height="10" tilewidth="32" tileheight="32" infinite="0">
          <objectgroup id="1" name="PatrullaGoblin">
            <object id="1" x="32" y="32" width="32" height="32"/>
            <object id="2" x="96" y="64" width="32" height="32"/>
            <object id="3" x="192" y="96" width="32" height="32"/>
            <object id="4" x="128" y="32" width="32" height="32"/>
          </objectgroup>
        </map>
        '''

        with tempfile.TemporaryDirectory() as tmpdir:
            mapa_path = Path(tmpdir) / "ruta_patrol.tmx"
            mapa_path.write_text(tmx_content, encoding="utf-8")
            mapa = Mapa(mapa_path)

            rutas = mapa.obtener_rutas_patrol()

            self.assertTrue(rutas)
            self.assertTrue(any(len(ruta) >= 3 for ruta in rutas))

    def test_state_machine_has_detection_and_lost_ranges(self):
        enemigo = Enemy(200, 200, "Skeleton", "enemigo")

        enemigo.configurar_patrol_estado(
            radio_vision=160,
            radio_perdida=260,
            velocidad_patrol=1.4,
            velocidad_persecucion=2.2,
        )

        self.assertEqual(enemigo.patrulla_tipo, "estado")
        self.assertEqual(enemigo.radio_vision, 160)
        self.assertEqual(enemigo.radio_perdida, 260)
        self.assertGreater(enemigo.radio_perdida, enemigo.radio_vision)
        self.assertEqual(enemigo.velocidad_patrol, 1.4)
        self.assertEqual(enemigo.velocidad_persecucion, 2.2)

    def test_return_selects_nearest_waypoint_before_resuming_patrol(self):
        enemigo = Enemy(100, 100, "Goblin", "enemigo")
        enemigo.configurar_patrol_waypoints([(0, 0), (100, 0), (200, 0)])
        enemigo.configurar_patrol_estado(
            radio_vision=40,
            radio_perdida=80,
            velocidad_patrol=1.0,
            velocidad_persecucion=2.0,
        )
        enemigo.pos_x = 150.0
        enemigo.pos_y = 0.0
        enemigo.rect.center = (150, 0)
        enemigo.patrulla_index = 2
        enemigo.estado_patrol = "RETURN"

        class JugadorDummy:
            def __init__(self):
                self.rect = pygame.Rect(500, 0, 20, 20)
                self.muerto = False
                self.vida = 100

        enemigo.actualizar(JugadorDummy(), None)

        self.assertEqual(enemigo.patrulla_index, 1)
        self.assertEqual(enemigo.estado_patrol, "RETURN")


if __name__ == "__main__":
    unittest.main()
