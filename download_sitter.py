# /// script
# requires-python = ">=3.14"
# dependencies = [
#     "watchdog>=7.1.1",
# ]
# ///

import sys
import time
import argparse
import os
import subprocess
import threading

from watchdog.observers import Observer 
from watchdog.events import FileSystemEvent, FileSystemMovedEvent, PatternMatchingEventHandler

parser = argparse.ArgumentParser(description="Ejecuta un comando cuando se completa una descarga")
parser.add_argument("--steam", action="store_true")
parser.add_argument("--browser", action="store_true") 
parser.add_argument("path", nargs="?", default="~/Downloads")
args = parser.parse_args()

command = "fastfetch"

path = os.path.expanduser(args.path)
steam_path = os.path.expanduser("~/.local/share/Steam/steamapps")


def contar_extensiones(ruta: str, extensiones: set):
    """Cuenta los archivos del directorio cuya extensión esté en el conjunto.

    Las extensiones del conjunto deben llevar el punto y estar en minúsculas.
    Solo se revisa el primer nivel del directorio, sin subcarpetas."""

    cont_archivos = 0
    ruta = os.path.expanduser(ruta)
    with os.scandir(ruta) as entradas:
        for archivo in entradas:
            if os.path.isfile(archivo):
                _ , extension = os.path.splitext(archivo)
                if extension.lower() in extensiones:
                    cont_archivos += 1

    return cont_archivos

descarga_terminada = threading.Event()

class BrEventHandler(PatternMatchingEventHandler):
    def __init__(self, descargas_en_curso, **kwargs):
        super().__init__(**kwargs)
        self.descargas_en_curso = descargas_en_curso

    def on_moved(self, event: FileSystemMovedEvent):
        origen_temporal = event.src_path.endswith((".part", ".crdownload", ".tmp"))
        destino_temporal = event.dest_path.endswith((".part", ".crdownload", ".tmp"))

        if origen_temporal and not destino_temporal:
            self.descargas_en_curso -= 1
            print(f"Descarga completa, quedan {self.descargas_en_curso}")

            self.comprobar_descargas()
    
    def on_created(self, event: FileSystemEvent):
        if event.src_path.endswith((".part", ".crdownload", ".tmp")):
            self.descargas_en_curso += 1

    def on_deleted(self, event: FileSystemEvent):
        if event.src_path.endswith((".part", ".crdownload", ".tmp")):
            self.descargas_en_curso -= 1

            self.comprobar_descargas()

    def comprobar_descargas(self):
        if self.descargas_en_curso <= 0:
            subprocess.run([command], text=True)
            descarga_terminada.set()

def sit_download(path):
    descargas_en_curso = contar_extensiones(path, {".part", ".crdownload", ".tmp"})
    if descargas_en_curso == 0:
        print("No hay descargas en curso")
        return

    descarga_terminada.clear()
    event_handler = BrEventHandler(
        descargas_en_curso,
        patterns=["*.part", "*.crdownload", "*.tmp"],
        ignore_directories=True,
    )
    observer = Observer()
    observer.schedule(event_handler, path, recursive=False)
    observer.start()
    try:
        descarga_terminada.wait()
    finally:
        observer.stop()
        observer.join()

