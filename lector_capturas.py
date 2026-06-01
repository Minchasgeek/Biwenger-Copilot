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
            "plantilla": [],
            "once_establecido": [],
            "mercado": [],
            "presupuesto_detectado": None,
            "dudas_lectura": [
                "No se pudo convertir la respuesta del modelo a JSON.",
                texto[:1000]
            ]
        }


def agregar_capturas_etiquetadas(
    contenido: List[Dict[str, Any]],
    etiqueta: str,
    descripcion: str,
    archivos: Optional[List[Any]]
) -> None:
    if not archivos:
        return

    contenido.append(
        {
            "type": "text",
            "text": f"CAPTURAS DE TIPO: {etiqueta}. {descripcion}"
        }
    )

    for archivo in archivos:
        contenido.append(
            {
                "type": "image_url",
                "image_url": {
                    "url": uploaded_file_to_data_url(archivo)
                }
            }
        )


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
                "Falta OPENAI_API_KEY. Añádela en el archivo .env."
            ]
        }

    cliente = OpenAI(api_key=api_key)

    prompt = """
Analiza capturas de Biwenger para un copiloto fantasy del Mundial.

Las capturas vienen separadas por tipo:
- plantilla_actual
- once_establecido
- mercado

El presupuesto NO se extrae de capturas. Lo introduce el usuario manualmente en la app.

MUY IMPORTANTE SOBRE SELECCIONES:
- NO inventes la selección de un jugador.
- NO uses el nombre del rival como selección del jugador.
- NO uses el nombre del club/equipo rival como selección del jugador.
- Si en la captura aparece un rival, un escudo rival, un próximo partido o texto tipo "vs X", guárdalo en "rival_detectado", NO en "seleccion".
- Si aparece el club del jugador, guárdalo en "equipo_detectado", NO en "seleccion".
- Solo rellena "seleccion" si la captura muestra claramente la selección, bandera, nacionalidad o contexto inequívoco del Mundial.
- Si no estás seguro de la selección, deja "seleccion": "" y pon "seleccion_confianza": "baja".
- Si estás razonablemente seguro, pon "seleccion_confianza": "media".
- Si se ve claramente, pon "seleccion_confianza": "alta".

MUY IMPORTANTE SOBRE MERCADO Y PLANTILLA:
- Respeta la etiqueta de cada bloque.
- No mezcles jugadores de plantilla con jugadores de mercado.
- No metas jugadores de mercado dentro de plantilla.
- No recomiendes como fichaje a un jugador que ya aparece en plantilla u once.
- Si un jugador aparece en plantilla y también en mercado, probablemente es un error de lectura: mantenlo como jugador propio y márcalo como duda.

Devuelve SOLO JSON válido con esta estructura exacta:

{
  "plantilla": [
    {
      "nombre": "",
      "posicion": "",
      "seleccion": "",
      "seleccion_confianza": "",
      "equipo_detectado": "",
      "rival_detectado": "",
      "valor_millones": null,
      "puntos": null,
      "estado": "",
      "observaciones": ""
    }
  ],
  "once_establecido": [
    {
      "nombre": "",
      "posicion": "",
      "seleccion": "",
      "seleccion_confianza": "",
      "equipo_detectado": "",
      "rival_detectado": "",
      "valor_millones": null,
      "puntos": null,
      "observaciones": ""
    }
  ],
  "mercado": [
    {
      "nombre": "",
      "posicion": "",
      "seleccion": "",
      "seleccion_confianza": "",
      "equipo_detectado": "",
      "rival_detectado": "",
      "valor_millones": null,
      "precio_minimo_millones": null,
      "puntos": null,
      "observaciones": ""
    }
  ],
  "presupuesto_detectado": null,
  "dudas_lectura": []
}

Reglas de lectura:
- No inventes jugadores.
- Si no sabes la selección, deja cadena vacía.
- Si no sabes la posición, deja cadena vacía.
- Convierte precios tipo 12.300.000, 12,3M o 12.3M a millones numéricos: 12.3.
- Si un nombre aparece cortado, escribe lo visible y añade una duda.
- Si una captura está en el bloque plantilla_actual, sus jugadores van a "plantilla".
- Si una captura está en el bloque once_establecido, sus jugadores van a "once_establecido".
- Si una captura está en el bloque mercado, sus jugadores van a "mercado".
- Si dudas entre selección y rival, NO lo pongas como selección. Ponlo como rival_detectado u observación.
"""

    contenido = [
        {
            "type": "text",
            "text": prompt
        }
    ]

    if archivos_por_tipo:
        agregar_capturas_etiquetadas(
            contenido=contenido,
            etiqueta="plantilla_actual",
            descripcion="Estas capturas muestran los jugadores que el usuario YA TIENE en su equipo.",
            archivos=archivos_por_tipo.get("plantilla_actual")
        )

        agregar_capturas_etiquetadas(
            contenido=contenido,
            etiqueta="once_establecido",
            descripcion="Estas capturas muestran la alineación u once actualmente establecido por el usuario.",
            archivos=archivos_por_tipo.get("once_establecido")
        )

        agregar_capturas_etiquetadas(
            contenido=contenido,
            etiqueta="mercado",
            descripcion="Estas capturas muestran jugadores disponibles para fichar en el mercado.",
            archivos=archivos_por_tipo.get("mercado")
        )

    elif uploaded_files:
        agregar_capturas_etiquetadas(
            contenido=contenido,
            etiqueta="sin_clasificar",
            descripcion="Capturas no clasificadas. Intenta deducir el tipo con mucha prudencia.",
            archivos=uploaded_files
        )

    else:
        return {
            "plantilla": [],
            "once_establecido": [],
            "mercado": [],
            "presupuesto_detectado": None,
            "dudas_lectura": ["No se han subido capturas."]
        }

    respuesta = cliente.chat.completions.create(
        model=modelo,
        temperature=0,
        response_format={"type": "json_object"},
        messages=[
            {
                "role": "system",
                "content": (
                    "Eres un extractor de datos para Biwenger. "
                    "Lees capturas etiquetadas y devuelves datos estructurados. "
                    "No inventes jugadores, no inventes selecciones y no confundas rivales con selecciones."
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

    datos.setdefault("plantilla", [])
    datos.setdefault("once_establecido", [])
    datos.setdefault("mercado", [])
    datos.setdefault("presupuesto_detectado", None)
    datos.setdefault("dudas_lectura", [])

    return datos