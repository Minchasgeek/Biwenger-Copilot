import base64
import json
import os
from typing import Any, Dict, List, Optional

from openai import OpenAI


def uploaded_file_to_data_url(uploaded_file: Any) -> str:
    contenido = uploaded_file.getvalue()
    tipo_mime = uploaded_file.type or "image/png"
    imagen_base64 = base64.b64encode(contenido).decode("utf-8")

    return f"data:{tipo_mime};base64,{imagen_base64}"


def limpiar_json_respuesta(texto: str) -> Dict[str, Any]:
    texto = texto.strip()

    if texto.startswith("```"):
        texto = texto.replace("```json", "")
        texto = texto.replace("```", "")
        texto = texto.strip()

    try:
        return json.loads(texto)
    except json.JSONDecodeError:
        return {
            "jugadores": [],
            "dudas_lectura": [
                "No se pudo convertir la respuesta del modelo a JSON.",
                texto[:1000]
            ]
        }


def extraer_jugadores_de_bloque(
    archivos: Optional[List[Any]],
    tipo_bloque: str,
    api_key: str,
    modelo: str
) -> Dict[str, Any]:
    """
    Extrae jugadores de un bloque concreto.

    IMPORTANTE:
    La IA NO decide si algo es plantilla, once o mercado.
    Eso lo decide la caja de subida de la app.
    """

    if not archivos:
        return {
            "jugadores": [],
            "dudas_lectura": []
        }

    cliente = OpenAI(api_key=api_key)

    descripcion_bloque = {
        "plantilla_actual": (
            "Estas capturas son de la PLANTILLA ACTUAL del usuario. "
            "Todos los jugadores visibles son jugadores que el usuario YA TIENE."
        ),
        "once_establecido": (
            "Estas capturas son del ONCE ESTABLECIDO o ALINEACIÓN ACTUAL del usuario. "
            "Todos los jugadores visibles son jugadores que el usuario YA TIENE y además están en su once/alineación."
        ),
        "mercado": (
            "Estas capturas son del MERCADO DISPONIBLE. "
            "Todos los jugadores visibles son candidatos a fichaje."
        )
    }.get(tipo_bloque, "Capturas de Biwenger.")

    prompt = f"""
Analiza estas capturas de Biwenger.

TIPO DE BLOQUE DEFINIDO POR EL USUARIO: {tipo_bloque}

{descripcion_bloque}

REGLA PRINCIPAL:
- No decidas la categoría de la captura.
- La categoría ya la ha decidido el usuario al subir la imagen en una caja concreta.
- Tu única tarea es leer los jugadores visibles y sus datos.

INTERPRETACIÓN OBLIGATORIA:
- Si tipo_bloque = plantilla_actual, todos los jugadores leídos son jugadores de plantilla.
- Si tipo_bloque = once_establecido, todos los jugadores leídos son jugadores alineados en el once.
- Si tipo_bloque = mercado, todos los jugadores leídos son jugadores del mercado.

NO hagas esto:
- No muevas jugadores de once a mercado.
- No muevas jugadores de plantilla a mercado.
- No muevas jugadores de mercado a plantilla.
- No inventes jugadores.
- No inventes selecciones.
- No confundas rival, club o próximo partido con selección.

Selecciones:
- Solo rellena "seleccion" si se ve claramente la selección, bandera, nacionalidad o contexto inequívoco.
- Si no sabes la selección, deja "seleccion": "".
- Si hay un rival o texto tipo "vs X", ponlo en "rival_detectado".
- Si hay un club/equipo, ponlo en "equipo_detectado".
- No uses rival_detectado como selección.

Devuelve SOLO JSON válido con esta estructura:

{{
  "jugadores": [
    {{
      "nombre": "",
      "posicion": "",
      "seleccion": "",
      "seleccion_confianza": "",
      "equipo_detectado": "",
      "rival_detectado": "",
      "valor_millones": null,
      "precio_minimo_millones": null,
      "puntos": null,
      "estado": "",
      "observaciones": ""
    }}
  ],
  "dudas_lectura": []
}}

Reglas de formato:
- Convierte precios tipo 12.300.000, 12,3M o 12.3M a millones numéricos: 12.3.
- Si un nombre aparece cortado, escribe lo visible y añade una duda.
- Si no sabes la posición, deja cadena vacía.
- Si el dato no aparece, usa null o cadena vacía.
"""

    contenido = [
        {
            "type": "text",
            "text": prompt
        }
    ]

    for archivo in archivos:
        contenido.append(
            {
                "type": "image_url",
                "image_url": {
                    "url": uploaded_file_to_data_url(archivo)
                }
            }
        )

    respuesta = cliente.chat.completions.create(
        model=modelo,
        temperature=0,
        response_format={"type": "json_object"},
        messages=[
            {
                "role": "system",
                "content": (
                    "Eres un extractor de datos de Biwenger. "
                    "El usuario ya ha clasificado las capturas por tipo. "
                    "No puedes cambiar la categoría. Solo lees jugadores y datos visibles."
                )
            },
            {
                "role": "user",
                "content": contenido
            }
        ]
    )

    texto = respuesta.choices[0].message.content or "{}"
    datos = limpiar_json_respuesta(texto)

    datos.setdefault("jugadores", [])
    datos.setdefault("dudas_lectura", [])

    jugadores_limpios = []

    for jugador in datos["jugadores"]:
        jugador_limpio = dict(jugador)

        # Esta es la parte clave:
        # La categoría se fuerza desde el código, no desde la IA.
        jugador_limpio["tipo_origen"] = tipo_bloque

        if tipo_bloque == "plantilla_actual":
            jugador_limpio["categoria_copiloto"] = "plantilla"
            jugador_limpio["es_jugador_propio"] = True
            jugador_limpio["esta_en_once"] = False
            jugador_limpio["es_fichable"] = False

        elif tipo_bloque == "once_establecido":
            jugador_limpio["categoria_copiloto"] = "once_establecido"
            jugador_limpio["es_jugador_propio"] = True
            jugador_limpio["esta_en_once"] = True
            jugador_limpio["es_fichable"] = False

        elif tipo_bloque == "mercado":
            jugador_limpio["categoria_copiloto"] = "mercado"
            jugador_limpio["es_jugador_propio"] = False
            jugador_limpio["esta_en_once"] = False
            jugador_limpio["es_fichable"] = True

        jugadores_limpios.append(jugador_limpio)

    datos["jugadores"] = jugadores_limpios

    return datos


def extraer_datos_desde_capturas(
    uploaded_files: Optional[List[Any]] = None,
    archivos_por_tipo: Optional[Dict[str, List[Any]]] = None,
    api_key: Optional[str] = None,
    modelo: Optional[str] = None
) -> Dict[str, Any]:

    api_key = api_key or os.getenv("OPENAI_API_KEY")
    modelo = modelo or os.getenv("OPENAI_MODEL", "gpt-5.4-mini")

    if not api_key:
        return {
            "plantilla": [],
            "once_establecido": [],
            "mercado": [],
            "presupuesto_detectado": None,
            "dudas_lectura": [
                "Falta OPENAI_API_KEY. Añádela en el archivo .env o en Streamlit Secrets."
            ],
            "metadata_capturas": {}
        }

    plantilla = []
    once_establecido = []
    mercado = []
    dudas_lectura = []

    metadata_capturas = {
        "plantilla_actual": {
            "capturas_recibidas": 0,
            "jugadores_extraidos": 0
        },
        "once_establecido": {
            "capturas_recibidas": 0,
            "jugadores_extraidos": 0
        },
        "mercado": {
            "capturas_recibidas": 0,
            "jugadores_extraidos": 0
        }
    }

    if archivos_por_tipo:
        bloques = [
            ("plantilla_actual", "plantilla"),
            ("once_establecido", "once_establecido"),
            ("mercado", "mercado")
        ]

        for tipo_bloque, destino in bloques:
            archivos = archivos_por_tipo.get(tipo_bloque) or []

            metadata_capturas[tipo_bloque]["capturas_recibidas"] = len(archivos)

            if not archivos:
                continue

            resultado_bloque = extraer_jugadores_de_bloque(
                archivos=archivos,
                tipo_bloque=tipo_bloque,
                api_key=api_key,
                modelo=modelo
            )

            jugadores = resultado_bloque.get("jugadores", [])
            dudas = resultado_bloque.get("dudas_lectura", [])

            metadata_capturas[tipo_bloque]["jugadores_extraidos"] = len(jugadores)

            if dudas:
                for duda in dudas:
                    dudas_lectura.append(f"{tipo_bloque}: {duda}")

            if destino == "plantilla":
                plantilla.extend(jugadores)

            elif destino == "once_establecido":
                once_establecido.extend(jugadores)

            elif destino == "mercado":
                mercado.extend(jugadores)

    elif uploaded_files:
        resultado_bloque = extraer_jugadores_de_bloque(
            archivos=uploaded_files,
            tipo_bloque="plantilla_actual",
            api_key=api_key,
            modelo=modelo
        )

        plantilla = resultado_bloque.get("jugadores", [])
        dudas_lectura = resultado_bloque.get("dudas_lectura", [])

        metadata_capturas["plantilla_actual"]["capturas_recibidas"] = len(uploaded_files)
        metadata_capturas["plantilla_actual"]["jugadores_extraidos"] = len(plantilla)

    else:
        return {
            "plantilla": [],
            "once_establecido": [],
            "mercado": [],
            "presupuesto_detectado": None,
            "dudas_lectura": ["No se han subido capturas."],
            "metadata_capturas": metadata_capturas
        }

    if (
        metadata_capturas["plantilla_actual"]["capturas_recibidas"] > 0
        and metadata_capturas["plantilla_actual"]["jugadores_extraidos"] == 0
    ):
        dudas_lectura.append(
            "Se subieron capturas en el bloque de plantilla, pero no se extrajo ningún jugador."
        )

    if (
        metadata_capturas["once_establecido"]["capturas_recibidas"] > 0
        and metadata_capturas["once_establecido"]["jugadores_extraidos"] == 0
    ):
        dudas_lectura.append(
            "Se subieron capturas en el bloque de once establecido, pero no se extrajo ningún jugador."
        )

    if (
        metadata_capturas["mercado"]["capturas_recibidas"] > 0
        and metadata_capturas["mercado"]["jugadores_extraidos"] == 0
    ):
        dudas_lectura.append(
            "Se subieron capturas en el bloque de mercado, pero no se extrajo ningún jugador."
        )

    return {
        "plantilla": plantilla,
        "once_establecido": once_establecido,
        "mercado": mercado,
        "presupuesto_detectado": None,
        "dudas_lectura": dudas_lectura,
        "metadata_capturas": metadata_capturas
    }