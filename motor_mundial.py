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
        "alemania": "Alemania"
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
    seleccion_normalizada = normalizar_nombre_seleccion(seleccion)
    selecciones = contexto.get("selecciones", {})

    return selecciones.get(
        seleccion_normalizada,
        {
            "estado": "desconocido",
            "fuerza": 3,
            "riesgo_eliminacion": 3,
            "riesgo_rotacion": 3,
            "proximo_rival": "pendiente",
            "comentario": "No hay contexto específico cargado para esta selección."
        }
    )