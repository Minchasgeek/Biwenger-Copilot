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

    La caja de subida manda:
    - plantilla_actual => solo plantilla
    - once_establecido => solo once
    - mercado => solo mercado

    Si la captura contiene otras secciones visibles, se ignoran.
    """

    if not archivos:
        return {
            "jugadores": [],
            "dudas_lectura": []
        }

    cliente = OpenAI(api_key=api_key)

    reglas_por_bloque = {
        "plantilla_actual": """
ESTÁS LEYENDO EL BLOQUE: PLANTILLA ACTUAL.

Debes extraer SOLO jugadores que pertenezcan claramente a la plantilla/equipo del usuario.

Señales válidas:
- están bajo una sección tipo "Plantilla", "Mi equipo", "Equipo", "Jugadores", "Mi plantilla"
- aparecen como jugadores del usuario
- aparecen en una lista de jugadores propios

Ignora completamente:
- jugadores del mercado
- jugadores recomendados
- jugadores rivales
- próximos rivales
- noticias
- traspasos
- comparativas
- jugadores visibles en banners o módulos laterales

Si ves un jugador pero no tienes evidencia clara de que pertenece a la plantilla, NO lo incluyas.
""",
        "once_establecido": """
ESTÁS LEYENDO EL BLOQUE: ONCE ESTABLECIDO.

Debes extraer SOLO jugadores que pertenezcan claramente al once/alineación del usuario.

Señales válidas:
- están colocados en el campo
- aparecen bajo una sección tipo "Once", "Alineación", "Titulares", "Equipo titular"
- forman parte de la alineación configurada

Ignora completamente:
- jugadores de mercado
- suplentes si no se ven como parte del once
- jugadores rivales
- noticias
- recomendaciones
- jugadores de otras secciones

Si ves un jugador pero no tienes evidencia clara de que está en el once, NO lo incluyas.
""",
        "mercado": """
ESTÁS LEYENDO EL BLOQUE: MERCADO DISPONIBLE.

Debes extraer SOLO jugadores que pertenezcan claramente al mercado.

Señales válidas:
- están bajo una sección tipo "Mercado", "Fichar", "Jugadores en mercado", "Comprar"
- tienen precio de mercado, puja, valor o botón relacionado con fichar/comprar
- son candidatos a compra

Ignora completamente:
- jugadores de la plantilla del usuario
- jugadores del once del usuario
- jugadores rivales
- noticias
- historial de movimientos
- recomendaciones fuera del mercado

Si ves un jugador pero no tienes evidencia clara de que pertenece al mercado, NO lo incluyas.
"""
    }

    reglas_bloque = reglas_por_bloque.get(tipo_bloque, "")

    prompt = f"""
Analiza estas capturas de Biwenger.

TIPO DE BLOQUE DEFINIDO POR EL USUARIO: {tipo_bloque}

{reglas_bloque}

REGLA PRINCIPAL:
La categoría NO la decides tú. La categoría viene dada por la caja donde el usuario ha subido la captura.

Tu tarea es SOLO leer jugadores que encajen claramente con este bloque.

IMPORTANTE:
- No inventes jugadores.
- No metas en este bloque jugadores que pertenezcan a otra sección visible.
- Si una captura muestra varias secciones, ignora todo lo que no pertenezca al bloque actual.
- Si dudas, omite al jugador.
- Es mejor omitir un jugador dudoso que clasificarlo mal.
- No confundas rival, club o próximo partido con selección.

Selecciones:
- Solo rellena "seleccion" si se ve claramente la selección, bandera, nacionalidad o contexto inequívoco.
- Si no sabes la selección, deja "seleccion": "".
- Si hay un rival o texto tipo "vs X", ponlo en "rival_detectado".
- Si hay un club/equipo, ponlo en "equipo_detectado".
- No uses rival_detectado como selección.

Para cada jugador añade:
- categoria_confianza: "alta", "media" o "baja"
- evidencia_categoria: texto corto explicando por qué pertenece a este bloque
- omitir: true si no estás seguro de que pertenezca a este bloque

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
      "observaciones": "",
      "categoria_confianza": "",
      "evidencia_categoria": "",
      "omitir": false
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
                    "Eres un extractor estricto de datos de Biwenger. "
                    "El usuario ya ha clasificado las capturas por tipo. "
                    "No puedes mover jugadores entre categorías. "
                    "Si no hay evidencia clara de que un jugador pertenece al bloque actual, debes omitirlo."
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
    dudas_lectura = datos.get("dudas_lectura", [])

    for jugador in datos["jugadores"]:
        jugador_limpio = dict(jugador)

        omitir = jugador_limpio.get("omitir", False)
        confianza_categoria = str(
            jugador_limpio.get("categoria_confianza", "")
        ).strip().lower()

        nombre = jugador_limpio.get("nombre", "Jugador sin nombre")

        if omitir is True or confianza_categoria == "baja":
            dudas_lectura.append(
                f"{tipo_bloque}: se omitió '{nombre}' por baja confianza de categoría."
            )
            continue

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

    return {
        "jugadores": jugadores_limpios,
        "dudas_lectura": dudas_lectura
    }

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