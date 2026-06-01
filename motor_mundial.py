import json
from pathlib import Path
from typing import Any, Dict

DATA_DIR = Path(__file__).parent / "datos"


def cargar_json(nombre_archivo: str, defecto: Dict[str, Any]) -> Dict[str, Any]:
    ruta = DATA_DIR / nombre_archivo

    if not ruta.exists():
        return defecto

    with ruta.open("r", encoding="utf-8") as archivo:
        return json.load(archivo)


def cargar_contexto_mundial() -> Dict[str, Any]:
    return cargar_json("contexto_mundial.json", {"selecciones": {}})


def cargar_reglas() -> Dict[str, Any]:
    return cargar_json("reglas.json", {"pesos": {}, "umbrales": {}})


def normalizar_nombre_seleccion(nombre: str) -> str:
    if not nombre:
        return ""

    equivalencias = {
        "espana": "España",
        "españa": "España",
        "spain": "España",
        "argentina": "Argentina",
        "brasil": "Brasil",
        "brazil": "Brasil",
        "france": "Francia",
        "francia": "Francia",
        "england": "Inglaterra",
        "inglaterra": "Inglaterra",
        "portugal": "Portugal",
        "germany": "Alemania",
        "alemania": "Alemania",
        "italy": "Italia",
        "italia": "Italia",
        "netherlands": "Países Bajos",
        "paises bajos": "Países Bajos",
        "países bajos": "Países Bajos",
        "holanda": "Países Bajos",
        "uruguay": "Uruguay",
        "belgium": "Bélgica",
        "belgica": "Bélgica",
        "bélgica": "Bélgica",
        "croatia": "Croacia",
        "croacia": "Croacia",
        "morocco": "Marruecos",
        "marruecos": "Marruecos",
        "usa": "Estados Unidos",
        "estados unidos": "Estados Unidos",
        "united states": "Estados Unidos",
        "mexico": "México",
        "méxico": "México"
    }

    clave = (
        nombre.strip()
        .lower()
        .replace("á", "a")
        .replace("é", "e")
        .replace("í", "i")
        .replace("ó", "o")
        .replace("ú", "u")
    )

    return equivalencias.get(clave, nombre.strip())


def obtener_contexto_seleccion(
    seleccion: str,
    contexto: Dict[str, Any]
) -> Dict[str, Any]:

    if not seleccion:
        return {
            "estado": "seleccion_desconocida",
            "fuerza": 3,
            "riesgo_eliminacion": 2,
            "riesgo_rotacion": 2,
            "proximo_rival": "pendiente",
            "comentario": (
                "Selección no identificada en la captura. "
                "No debe descartarse al jugador solo por este motivo; requiere verificación por actualidad."
            )
        }

    seleccion_normalizada = normalizar_nombre_seleccion(seleccion)
    selecciones = contexto.get("selecciones", {})

    if seleccion_normalizada not in selecciones:
        return {
            "estado": "seleccion_no_confirmada",
            "fuerza": 3,
            "riesgo_eliminacion": 2,
            "riesgo_rotacion": 2,
            "proximo_rival": "pendiente",
            "comentario": (
                f"La selección '{seleccion}' no está confirmada en el contexto interno. "
                "No debe descartarse automáticamente; puede ser un país no cargado o una lectura incorrecta."
            )
        }

    return selecciones[seleccion_normalizada]