import json
import os
from typing import Any, Dict, List

from openai import OpenAI


def obtener_nombres_jugadores(datos_enriquecidos: Dict[str, Any]) -> Dict[str, List[Dict[str, Any]]]:

    plantilla = datos_enriquecidos.get("plantilla", [])
    once_establecido = datos_enriquecidos.get("once_establecido", [])
    mercado = datos_enriquecidos.get("mercado", [])

    def simplificar(jugadores: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        resultado = []

        for jugador in jugadores:
            nombre = jugador.get("nombre", "")

            if not nombre:
                continue

            resultado.append(
                {
                    "nombre": nombre,
                    "posicion": jugador.get("posicion", ""),
                    "seleccion": jugador.get("seleccion", ""),
                    "valor_millones": jugador.get("valor_millones"),
                    "precio_minimo_millones": jugador.get("precio_minimo_millones"),
                    "score_copiloto": jugador.get("score_copiloto")
                }
            )

        return resultado

    return {
        "plantilla": simplificar(plantilla),
        "once_establecido": simplificar(once_establecido),
        "mercado": simplificar(mercado)
    }


def buscar_actualidad_mundial(
    datos_enriquecidos: Dict[str, Any],
    jornada: str,
    perfil: str,
    api_key: str | None = None,
    modelo_web: str | None = None
) -> str:

    api_key = api_key or os.getenv("OPENAI_API_KEY")
    modelo_web = modelo_web or os.getenv(
        "OPENAI_WEB_MODEL",
        os.getenv("OPENAI_MODEL", "gpt-5.4-mini")
    )

    if not api_key:
        return (
            "No se ha podido buscar actualidad porque falta OPENAI_API_KEY. "
            "El informe se generará sin búsqueda web."
        )

    jugadores = obtener_nombres_jugadores(datos_enriquecidos)

    if (
        not jugadores["plantilla"]
        and not jugadores["once_establecido"]
        and not jugadores["mercado"]
    ):
        return (
            "No se han detectado jugadores suficientes en las capturas para buscar actualidad específica."
        )

    cliente = OpenAI(api_key=api_key)

    prompt = f"""
Eres un analista fantasy especializado en Biwenger y fútbol de selecciones.

Busca información ACTUALIZADA en internet sobre los jugadores detectados en:
- plantilla actual del usuario
- once establecido
- mercado disponible

Jornada o fase: {jornada}
Perfil de estrategia del usuario: {perfil}

Jugadores detectados:
{json.dumps(jugadores, ensure_ascii=False, indent=2)}

Antes de analizar lesiones o rotaciones, intenta identificar la selección real de cada jugador.
Si la captura trae seleccion vacía, seleccion_confianza baja, rival_detectado o equipo_detectado,
usa búsqueda web para resolver la selección correcta del jugador.
No uses el rival_detectado como selección.

Busca y resume información relevante sobre:
1. Lesiones o dudas físicas.
2. Sanciones.
3. Convocatorias o riesgo de no estar convocado.
4. Titularidad probable.
5. Riesgo de rotación.
6. Estado de la selección.
7. Próximo rival o calendario inmediato.
8. Selecciones clasificadas, eliminadas o con riesgo.
9. Jugadores que podrían ser buena compra fantasy.
10. Jugadores que conviene vender o evitar.

Reglas:
- No inventes noticias.
- Los jugadores que aparecen en "plantilla" o "once_establecido" YA SON DEL USUARIO.
- No los describas como oportunidades de fichaje.
- Si un jugador de plantilla u once parece interesante, clasifícalo como mantener, no como fichar.
- Solo puedes hablar de "buena compra" o "fichaje interesante" para jugadores que aparecen en "mercado".
- Si no encuentras información clara sobre un jugador, dilo.
- Prioriza fuentes recientes y fiables.
- No digas que un jugador debe ficharse si ya aparece en plantilla u once_establecido.
- Separa claramente:
  A) Alertas graves
  B) Riesgo de rotación
  C) Buenas oportunidades del mercado
  D) Jugadores a evitar
  E) Información insuficiente
- Responde en español.
"""

    try:
        respuesta = cliente.responses.create(
            model=modelo_web,
            tools=[
                {
                    "type": "web_search"
                }
            ],
            input=prompt
        )

        return respuesta.output_text

    except Exception as error:
        return (
            "No se ha podido realizar la búsqueda web automática. "
            f"Motivo técnico: {error}"
        )