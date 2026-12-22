# Download Sitter

Programa simple de Python que vigila las descargas del navegador y de Steam, y ejecuta un comando cuando terminan **todas**.

Por defecto el comando apaga la computadora un minuto después de que haya acabado la última descarga, pero se puede cambiar por cualquier otro.

## Para que sirve
- Dejar descargando juegos o archivos grandes por la noche y que el equipo se apague solo al terminar.
- Recibir una notificación o un aviso sonoro cuando todo haya terminado.
- Suspender o hibernar el equipo cuando ya no haya nada que descargar.
- Lanzar cualquier script propio al terminar las descargas (mover archivos, hacer una copia de seguridad, etc.).

## Cómo funciona

- **Navegador:** vigila una carpeta (por defecto `~/Downloads`) y detecta los archivos temporales que crean los navegadores mientras descargan (`.part`, `.crdownload` y `.tmp`). Una descarga se da por terminada cuando ese archivo desaparece o se renombra.
- **Steam:** vigila la carpeta `steamapps` y lee los archivos `appmanifest_*.acf`, donde Steam indica qué juegos se están descargando o actualizando.
- **Contador único:** las descargas del navegador y de Steam se cuentan juntas. El comando se ejecuta cuando el contador llega a 0.
- **Espera de confirmación:** al llegar a 0 se esperan 15 segundos por si empieza otra descarga, por ejemplo el siguiente juego de la cola de Steam. Este tiempo se cambia en `SEGUNDOS_DE_CONFIRMACION` (línea 30).
- **Sin descargas al inicio:** si al ejecutar el programa no hay ninguna descarga en curso, avisa y termina **sin** ejecutar el comando.
- **Descargas pausadas de Steam:** no se cuentan como activas. Si la única descarga restante está pausada, el comando se ejecuta.
- **Cancelar:** `Ctrl+C` detiene la espera sin ejecutar el comando.

## Dependencias
Para instalarla:

```bash
pip install watchdog
```

Si prefieres mantener watchdog aislado dentro de este programa, puedes usar [uv](https://docs.astral.sh/uv/).

## Cómo ejecutarlo

El programa se puede ejecutar normalmente:

```bash
python download_sitter.py
```

O, si usas uv:

```bash
uv run download_sitter.py
```

Con uv no es necesario instalar watchdog manualmente: uv lo instala en un entorno aislado al ejecutar el programa.

### Banderas

| Argumento | Qué hace |
|---|---|
| `--steam` | Vigila las descargas de Steam. |
| `--browser` | Vigila las descargas del navegador. Es el comportamiento por defecto cuando no se usa `--steam`. |
| `path` | Carpeta de descargas del navegador (por defecto `~/Downloads`). Es opcional y solo afecta a la parte del navegador. |

Combinaciones posibles:

| Comando | Qué se vigila |
|---|---|
| `python download_sitter.py` | Navegador |
| `python download_sitter.py --browser` | Navegador |
| `python download_sitter.py --steam` | Solo Steam |
| `python download_sitter.py --steam --browser` | Navegador y Steam |

Para vigilar otra carpeta del navegador, indica su ruta como argumento:

```bash
python download_sitter.py ~/Documentos
```

## Cambiar el comando

El comando se define en la **línea 17**. El valor por defecto es:

```python
COMANDO = ["shutdown", "+1"]
```

Este comando apaga la computadora un minuto después de ejecutarse. Para cancelar el apagado a tiempo, ejecuta `shutdown -c`.

El comando debe escribirse como una **lista**, con un elemento por cada palabra o argumento, incluso si solo tiene uno:

```python
COMANDO = ["fastfetch"]
COMANDO = ["notify-send", "Descargas", "Todas las descargas terminaron"]
```

La llamada a `subprocess.run` (**línea 194**) debe usar la lista directamente, sin corchetes adicionales:

```python
subprocess.run(COMANDO)
```

Notas:

- En Linux, `shutdown` puede requerir permisos de administrador según tu distribución. Si falla, prueba el comando manualmente en una terminal.
- En Windows el apagado programado es otro comando: `COMANDO = ["shutdown", "/s", "/t", "60"]`.

## Adaptar la ruta de Steam

El programa necesita la ruta a la carpeta `steamapps` de Steam. Por defecto usa la de Steam instalado como paquete nativo en Linux (repositorios de la distro con `pacman`, `apt`, `dnf`, o el `.deb` de Valve). La ruta cambia según el sistema operativo y la forma de instalarlo. Si la ruta por defecto no coincide con la tuya, edita la **línea 18**.

Algunos ejemplos:

```python
# Linux (por defecto)
RUTA_STEAM = "~/.local/share/Steam/steamapps"

# Linux con Flatpak
RUTA_STEAM = "~/.var/app/com.valvesoftware.Steam/.local/share/Steam/steamapps"

# Linux con Snap
RUTA_STEAM = "~/snap/steam/common/.local/share/Steam/steamapps"

# Windows
RUTA_STEAM = r"C:\Program Files (x86)\Steam\steamapps"

# macOS
RUTA_STEAM = "~/Library/Application Support/Steam/steamapps"
```

Para comprobar cuál usas, abre Steam y ve a *Ajustes → Almacenamiento*, donde aparecen las rutas de tus bibliotecas.

Si instalas juegos en otro disco, esa biblioteca tiene su propia carpeta `steamapps`. El programa solo vigila la de `RUTA_STEAM`, así que habría que añadir las demás en la función `main()`:

```python
if vigilar_steam:
    rutas_steam = [
        os.path.expanduser(RUTA_STEAM),
        "/mnt/juegos/SteamLibrary/steamapps",
    ]
    for ruta_steam in rutas_steam:
        carpetas_y_manejadores.append((ruta_steam, ManejadorSteam(contador)))
```
