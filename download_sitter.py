# /// script
# requires-python = ">=3.14"
# dependencies = [
#     "watchdog>=7.1.1",
# ]
# ///

import argparse
import os
import re
import subprocess
import threading

from watchdog.events import FileSystemEvent, PatternMatchingEventHandler
from watchdog.observers import Observer

COMANDO = ["shutdown", "+1"]
RUTA_STEAM = "~/.local/share/Steam/steamapps"

EXTENSIONES_TEMPORALES = (".part", ".crdownload", ".tmp")

# Bits del campo "StateFlags" de los archivos appmanifest_*.acf de Steam
STEAM_ACTUALIZACION_EJECUTANDO = 256
STEAM_ACTUALIZACION_PAUSADA = 512
STEAM_ACTUALIZACION_INICIADA = 1024
STEAM_DESCARGANDO = 1048576

# Segundos que el contador debe permanecer en 0 antes de correr el comando.
# Cubre el hueco entre que Steam termina un juego y empieza el siguiente de la cola.
SEGUNDOS_DE_CONFIRMACION = 15


class ContadorDescargas:
    """Contador de descargas en curso, compartido entre Steam y el navegador.

    Guarda el identificador de cada descarga, de modo que varios eventos
    sobre la misma descarga no la cuenten dos veces."""

    def __init__(self):
        self._descargas = set()
        self._candado = threading.Lock()
        self._sin_descargas = threading.Event()
        self._hubo_descarga_nueva = threading.Event()

    def agregar(self, identificador: str):
        with self._candado:
            if identificador in self._descargas:
                return

            self._descargas.add(identificador)
            self._sin_descargas.clear()
            self._hubo_descarga_nueva.set()
            print(f"Descarga detectada, hay {len(self._descargas)}")

    def quitar(self, identificador: str):
        with self._candado:
            if identificador not in self._descargas:
                return

            self._descargas.remove(identificador)
            print(f"Descarga finalizada, quedan {len(self._descargas)}")

            if not self._descargas:
                self._sin_descargas.set()

    def total(self) -> int:
        with self._candado:
            return len(self._descargas)

    def esperar_fin(self):
        """Bloquea hasta que no queden descargas y no aparezcan nuevas."""
        while True:
            self._sin_descargas.wait()
            self._hubo_descarga_nueva.clear()

            llego_otra = self._hubo_descarga_nueva.wait(SEGUNDOS_DE_CONFIRMACION)

            if not llego_otra and self.total() == 0:
                return


class ManejadorDescargas(PatternMatchingEventHandler):
    """Base común: cada vez que un archivo cambia, se revisa su estado actual."""

    EVENTOS_RELEVANTES = {"created", "modified", "moved", "deleted"}

    def __init__(self, contador: ContadorDescargas, patrones: list[str]):
        super().__init__(patterns=patrones, ignore_directories=True)
        self.contador = contador
        # Evita que el escaneo inicial y los eventos se pisen entre sí
        self._candado_revision = threading.Lock()

    def on_any_event(self, event: FileSystemEvent):
        # Se ignoran los eventos de apertura y cierre, que provoca nuestra propia lectura
        if event.event_type not in self.EVENTOS_RELEVANTES:
            return

        with self._candado_revision:
            self.revisar(event.src_path)

            if event.event_type == "moved":
                self.revisar(event.dest_path)

    def escanear(self, carpeta: str):
        """Registra las descargas que ya estaban en curso (sin subcarpetas)."""
        with self._candado_revision:
            with os.scandir(carpeta) as entradas:
                for entrada in entradas:
                    if entrada.is_file():
                        self.revisar(entrada.path)

    def revisar(self, ruta: str):
        raise NotImplementedError


class ManejadorNavegador(ManejadorDescargas):
    def __init__(self, contador: ContadorDescargas):
        patrones = [f"*{extension}" for extension in EXTENSIONES_TEMPORALES]
        super().__init__(contador, patrones)

    def revisar(self, ruta: str):
        es_temporal = ruta.lower().endswith(EXTENSIONES_TEMPORALES)

        if es_temporal and os.path.isfile(ruta):
            self.contador.agregar(ruta)
        else:
            self.contador.quitar(ruta)


class ManejadorSteam(ManejadorDescargas):
    def __init__(self, contador: ContadorDescargas):
        super().__init__(contador, ["*appmanifest_*.acf"])

    def revisar(self, ruta: str):
        # Steam puede crear archivos auxiliares junto al manifiesto
        if not ruta.endswith(".acf"):
            return

        try:
            with open(ruta, encoding="utf-8", errors="replace") as manifiesto:
                contenido = manifiesto.read()
        except FileNotFoundError:
            # El juego se desinstaló o se canceló la descarga
            self.contador.quitar(ruta)
            return

        coincidencia = re.search(r'"StateFlags"\s+"(\d+)"', contenido)
        if coincidencia is None:
            # Archivo a medio escribir: se espera al siguiente evento
            return

        if esta_descargando(int(coincidencia.group(1))):
            self.contador.agregar(ruta)
        else:
            self.contador.quitar(ruta)


def esta_descargando(estado: int) -> bool:
    """Indica si el StateFlags corresponde a una descarga activa (no pausada)."""
    bits_activos = (
        STEAM_ACTUALIZACION_EJECUTANDO
        | STEAM_ACTUALIZACION_INICIADA
        | STEAM_DESCARGANDO
    )
    esta_activa = bool(estado & bits_activos)
    esta_pausada = bool(estado & STEAM_ACTUALIZACION_PAUSADA)

    return esta_activa and not esta_pausada


def sit_download(carpetas_y_manejadores: list[tuple[str, ManejadorDescargas]],
                 contador: ContadorDescargas):
    """Vigila las carpetas indicadas y corre el comando al acabar las descargas."""
    observadores = []

    try:
        # Un observador (un hilo) por cada origen de descargas
        for carpeta, manejador in carpetas_y_manejadores:
            observador = Observer()
            observador.schedule(manejador, carpeta, recursive=False)
            observador.start()
            observadores.append(observador)

        # Se escanea después de empezar a vigilar para no perder cambios
        for carpeta, manejador in carpetas_y_manejadores:
            manejador.escanear(carpeta)

        if contador.total() == 0:
            print("No hay descargas en curso")
            return

        contador.esperar_fin()
        print("Todas las descargas terminaron")
        subprocess.run(COMANDO)
    finally:
        for observador in observadores:
            observador.stop()
            observador.join()


def leer_argumentos(parser: argparse.ArgumentParser) -> argparse.Namespace:
    parser.add_argument("--steam", action="store_true",
                        help="esperar las descargas de Steam")
    parser.add_argument("--browser", action="store_true",
                        help="esperar las descargas del navegador (por defecto)")
    parser.add_argument("path", nargs="?", default="~/Downloads",
                        help="carpeta de descargas del navegador")
    return parser.parse_args()


def main():
    parser = argparse.ArgumentParser(
        description="Ejecuta un comando cuando se completa una descarga"
    )
    args = leer_argumentos(parser)

    vigilar_steam = args.steam
    vigilar_navegador = args.browser or not args.steam

    contador = ContadorDescargas()
    carpetas_y_manejadores = []

    if vigilar_navegador:
        ruta_navegador = os.path.expanduser(args.path)
        carpetas_y_manejadores.append((ruta_navegador, ManejadorNavegador(contador)))

    if vigilar_steam:
        ruta_steam = os.path.expanduser(RUTA_STEAM)
        carpetas_y_manejadores.append((ruta_steam, ManejadorSteam(contador)))

    for carpeta, _ in carpetas_y_manejadores:
        if not os.path.isdir(carpeta):
            parser.error(f"No existe la carpeta: {carpeta}")

    try:
        sit_download(carpetas_y_manejadores, contador)
    except KeyboardInterrupt:
        print("\nEspera cancelada")


if __name__ == "__main__":
    main()