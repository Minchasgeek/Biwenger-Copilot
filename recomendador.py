import json
import os
import re
import unicodedata
from difflib import SequenceMatcher
from typing import Any, Dict, List

from openai import OpenAI

from motor_mundial import obtener_contexto_seleccion


def convertir_a_numero(valor: Any, defecto: float = 0.0) -> float:
    try:
        if valor is None or valor == "":
            return defecto

        return float(valor)

    except (TypeError, ValueError):
        return defecto


def normalizar_nombre_jugador(nombre: str) -> str:
    """
    Normaliza nombres para comparar jugadores aunque haya acentos,
    puntos, guiones o pequeñas diferencias de OCR.
    """

    if not nombre:
        return ""

    nombre = nombre.strip().lower()

    nombre = unicodedata.normalize("NFD", nombre)
    nombre = "".join(
        caracter
        for caracter in nombre
        if unicodedata.category(caracter) != "Mn"
    )

    nombre = re.sub(r"[^a-z0-9\s]", " ", nombre)
    nombre = re.sub(r"\s+", " ", nombre).strip()

    palabras_ignorar = {
        "jr", "junior", "sr", "ii", "iii", "iv"
    }

    tokens = [
        token
        for token in nombre.split()
        if token not in palabras_ignorar
    ]

    return " ".join(tokens)


def obtener_tokens_nombre(nombre: str) -> List[str]:
    nombre_normalizado = normalizar_nombre_jugador(nombre)

    palabras_ignorar = {
        "de", "del", "da", "das", "dos", "la", "las", "el", "los"
    }

    return [
        token
        for token in nombre_normalizado.split()
        if token not in palabras_ignorar
    ]


def son_mismo_jugador(nombre_a: str, nombre_b: str) -> bool:
    """
    Compara dos nombres de jugador de forma flexible.

    Detecta casos como:
    - Julián Álvarez / Julian Alvarez
    - J. Alvarez / Julian Alvarez
    - Álvarez / Julian Alvarez
    - Cristiano Ronaldo / Ronaldo
    """

    a = normalizar_nombre_jugador(nombre_a)
    b = normalizar_nombre_jugador(nombre_b)

    if not a or not b:
        return False

    if a == b:
        return True

    tokens_a = obtener_tokens_nombre(a)
    tokens_b = obtener_tokens_nombre(b)

    if not tokens_a or not tokens_b:
        return False

    ratio = SequenceMatcher(None, a, b).ratio()

    if ratio >= 0.88:
        return True

    comunes = set(tokens_a).intersection(set(tokens_b))

    if len(comunes) >= 2:
        return True

    # Caso: "J Alvarez" vs "Julian Alvarez"
    if tokens_a[-1] == tokens_b[-1] and len(tokens_a[-1]) >= 4:
        primera_a = tokens_a[0]
        primera_b = tokens_b[0]

        if primera_a[0] == primera_b[0]:
            return True

        if SequenceMatcher(None, primera_a, primera_b).ratio() >= 0.75:
            return True

    # Caso: "Alvarez" vs "Julian Alvarez"
    if len(tokens_a) == 1 and len(tokens_b) > 1:
        if len(tokens_a[0]) >= 6 and tokens_a[0] == tokens_b[-1]:
            return True

    if len(tokens_b) == 1 and len(tokens_a) > 1:
        if len(tokens_b[0]) >= 6 and tokens_b[0] == tokens_a[-1]:
            return True

    # Caso: nombre completo incluido en otro nombre completo
    if len(tokens_a) >= 2 and len(tokens_b) >= 2:
        if a in b or b in a:
            return True

    return False


def calcular_score_jugador(
    jugador: Dict[str, Any],
    contexto: Dict[str, Any],
    reglas: Dict[str, Any]
) -> Dict[str, Any]:

    seleccion = jugador.get("seleccion", "")
    seleccion_confianza = str(jugador.get("seleccion_confianza", "")).lower()

    info_seleccion = obtener_contexto_seleccion(seleccion, contexto)

    pesos = reglas.get("pesos", {})
    umbrales = reglas.get("umbrales", {})

    score = 50
    motivos = []

    estado_seleccion = str(info_seleccion.get("estado", "")).lower()
    fuerza = convertir_a_numero(info_seleccion.get("fuerza"), 3)
    riesgo_eliminacion = convertir_a_numero(
        info_seleccion.get("riesgo_eliminacion"),
        2
    )
    riesgo_rotacion = convertir_a_numero(
        info_seleccion.get("riesgo_rotacion"),
        2
    )

    # Caso importante: selección desconocida o no confirmada.
    # No penalizamos fuerte porque puede ser fallo de lectura de la captura.
    if estado_seleccion in ["seleccion_desconocida", "seleccion_no_confirmada"]:
        score -= 3
        motivos.append(
            "Selección no identificada o no confirmada. No se penaliza fuerte; revisar con actualidad."
        )

        if jugador.get("rival_detectado"):
            motivos.append(
                f"Se ha detectado posible rival/equipo en captura: {jugador.get('rival_detectado')}. No se usa como selección."
            )

        if jugador.get("equipo_detectado"):
            motivos.append(
                f"Se ha detectado posible equipo/club: {jugador.get('equipo_detectado')}. No se usa como selección."
            )

    elif "eliminada" in estado_seleccion:
        score += pesos.get("eliminada", -100)
        motivos.append("Selección eliminada o sin continuidad.")

    else:
        score += fuerza * pesos.get("fuerza_seleccion", 10)
        score += riesgo_eliminacion * pesos.get("riesgo_eliminacion", -12)
        score += riesgo_rotacion * pesos.get("riesgo_rotacion", -8)

    if seleccion_confianza == "baja":
        score -= 2
        motivos.append("La selección tiene confianza baja en la lectura de la captura.")

    if "clasificada" in estado_seleccion and riesgo_rotacion >= 4:
        score += pesos.get("clasificada_con_riesgo_rotacion", -15)
        motivos.append("Selección clasificada con posible riesgo de rotación.")

    precio = convertir_a_numero(
        jugador.get("valor_millones")
        or jugador.get("precio_minimo_millones"),
        0
    )

    precio_caro = convertir_a_numero(
        umbrales.get("precio_caro_millones"),
        15
    )

    precio_barato = convertir_a_numero(
        umbrales.get("precio_barato_millones"),
        5
    )

    if precio >= precio_caro:
        score += pesos.get("precio_caro", -6)
        motivos.append("Precio alto; revisar si compensa.")

    if 0 < precio <= precio_barato:
        score += pesos.get("jugador_barato", 5)
        motivos.append("Precio bajo; puede ser oportunidad o fondo de plantilla.")

    comentario = info_seleccion.get("comentario")
    if comentario:
        motivos.append(comentario)

    jugador_enriquecido = dict(jugador)
    jugador_enriquecido["score_copiloto"] = round(score, 2)
    jugador_enriquecido["contexto_seleccion"] = info_seleccion
    jugador_enriquecido["motivos_score"] = motivos

    return jugador_enriquecido


def enriquecer_datos(
    datos: Dict[str, Any],
    contexto: Dict[str, Any],
    reglas: Dict[str, Any]
) -> Dict[str, Any]:

    plantilla = datos.get("plantilla", [])
    once_establecido = datos.get("once_establecido", [])
    mercado = datos.get("mercado", [])

    nombres_propios_detectados = []

    for jugador in plantilla:
        nombre = jugador.get("nombre", "")
        if nombre:
            nombres_propios_detectados.append(nombre)

    for jugador in once_establecido:
        nombre = jugador.get("nombre", "")
        if nombre:
            nombres_propios_detectados.append(nombre)

    # Quitamos duplicados conservando orden
    nombres_propios_detectados = list(dict.fromkeys(nombres_propios_detectados))

    mercado_filtrado = []
    jugadores_duplicados = []

    for jugador_mercado in mercado:
        nombre_mercado = jugador_mercado.get("nombre", "")

        jugador_ya_es_propio = False
        nombre_detectado_como_propio = ""

        for nombre_propio in nombres_propios_detectados:
            if son_mismo_jugador(nombre_mercado, nombre_propio):
                jugador_ya_es_propio = True
                nombre_detectado_como_propio = nombre_propio
                break

        if jugador_ya_es_propio:
            jugador_duplicado = dict(jugador_mercado)
            jugador_duplicado["motivo_duplicado"] = (
                f"Aparece en mercado, pero coincide con un jugador que ya tienes: "
                f"{nombre_detectado_como_propio}. No debe recomendarse como fichaje."
            )
            jugador_duplicado["coincide_con_jugador_propio"] = nombre_detectado_como_propio
            jugadores_duplicados.append(jugador_duplicado)
        else:
            mercado_filtrado.append(jugador_mercado)

    plantilla_enriquecida = [
        calcular_score_jugador(jugador, contexto, reglas)
        for jugador in plantilla
    ]

    once_enriquecido = [
        calcular_score_jugador(jugador, contexto, reglas)
        for jugador in once_establecido
    ]

    mercado_enriquecido = [
        calcular_score_jugador(jugador, contexto, reglas)
        for jugador in mercado_filtrado
    ]

    return {
    "plantilla": plantilla_enriquecida,
    "once_establecido": once_enriquecido,
    "mercado": mercado_enriquecido,
    "jugadores_duplicados": jugadores_duplicados,
    "nombres_propios_detectados": nombres_propios_detectados,
    "presupuesto_detectado": datos.get("presupuesto_detectado"),
    "dudas_lectura": datos.get("dudas_lectura", []),
    "metadata_capturas": datos.get("metadata_capturas", {})
}

def informe_simple(
    datos_enriquecidos: Dict[str, Any],
    presupuesto: float,
    jornada: str,
    perfil: str,
    notas_actualidad: str
) -> str:

    plantilla = sorted(
        datos_enriquecidos.get("plantilla", []),
        key=lambda jugador: jugador.get("score_copiloto", 0)
    )

    mercado = sorted(
        datos_enriquecidos.get("mercado", []),
        key=lambda jugador: jugador.get("score_copiloto", 0),
        reverse=True
    )

    ventas = plantilla[:5]
    fichajes = mercado[:8]

    lineas = []

    lineas.append("# Informe Biwenger Mundial Copilot")
    lineas.append("")
    lineas.append(f"**Jornada:** {jornada}")
    lineas.append(f"**Perfil:** {perfil}")
    lineas.append(f"**Presupuesto:** {presupuesto:.2f} M")
    lineas.append("")

    if notas_actualidad:
        lineas.append("## Actualidad detectada")
        lineas.append(notas_actualidad)
        lineas.append("")

    lineas.append("## Ventas o revisiones recomendadas")

    if not ventas:
        lineas.append("- No se han detectado jugadores de plantilla.")
    else:
        for jugador in ventas:
            nombre = jugador.get("nombre", "Jugador sin nombre")
            score = jugador.get("score_copiloto", 0)
            motivos = "; ".join(jugador.get("motivos_score", [])[:2])
            lineas.append(f"- **{nombre}** — score {score}. {motivos}")

    lineas.append("")
    lineas.append("## Fichajes interesantes del mercado")

    if not fichajes:
        lineas.append("- No se han detectado jugadores de mercado.")
    else:
        for jugador in fichajes:
            nombre = jugador.get("nombre", "Jugador sin nombre")
            score = jugador.get("score_copiloto", 0)
            precio = (
                jugador.get("precio_minimo_millones")
                or jugador.get("valor_millones")
            )
            precio_texto = f"{precio} M" if precio is not None else "precio no detectado"

            lineas.append(
                f"- **{nombre}** — score {score}, {precio_texto}."
            )

    duplicados = datos_enriquecidos.get("jugadores_duplicados", [])

    if duplicados:
        lineas.append("")
        lineas.append("## Jugadores filtrados por duplicado")
        for jugador in duplicados:
            lineas.append(
                f"- **{jugador.get('nombre', 'Jugador sin nombre')}** — ya aparece en plantilla u once, no se recomienda ficharlo."
            )

    lineas.append("")
    lineas.append("## Aviso")
    lineas.append(
        "Este informe es una primera aproximación. "
        "Revisa nombres cortados, precios mal leídos y noticias de última hora."
    )

    return "\n".join(lineas)


def generar_informe_ia(
    datos_enriquecidos: Dict[str, Any],
    presupuesto: float,
    jornada: str,
    perfil: str,
    notas_actualidad: str,
    api_key: str | None = None,
    modelo: str | None = None
) -> str:

    api_key = api_key or os.getenv("OPENAI_API_KEY")
    modelo = modelo or os.getenv("OPENAI_MODEL", "gpt-5.4-mini")

    if not api_key:
        return informe_simple(
            datos_enriquecidos,
            presupuesto,
            jornada,
            perfil,
            notas_actualidad
        )

    cliente = OpenAI(api_key=api_key)

    nombres_propios_detectados = datos_enriquecidos.get(
        "nombres_propios_detectados",
        []
    )

    mercado_permitido = datos_enriquecidos.get("mercado", [])

    lista_jugadores_propios = "\n".join(
        f"- {nombre}"
        for nombre in nombres_propios_detectados
    ) or "No se han detectado jugadores propios."

    lista_mercado_permitido = "\n".join(
        f"- {jugador.get('nombre', 'Jugador sin nombre')}"
        for jugador in mercado_permitido
    ) or "No hay jugadores válidos en mercado."

    prompt = f"""
Eres un copiloto experto en Biwenger para el Mundial.

Tienes que analizar:
- plantilla actual del usuario
- once establecido por el usuario
- mercado disponible
- presupuesto manual
- contexto de selecciones
- actualidad encontrada en internet
- jornada o fase

Objetivo:
Recomendar ventas, jugadores a mantener, fichajes, pujas máximas, riesgos y once si los datos lo permiten.

Jornada: {jornada}
Perfil de estrategia: {perfil}
Presupuesto disponible: {presupuesto} millones

JUGADORES QUE EL USUARIO YA TIENE.
ESTÁ PROHIBIDO RECOMENDARLOS COMO FICHAJE:
{lista_jugadores_propios}

JUGADORES DEL MERCADO PERMITIDOS PARA RECOMENDAR COMO FICHAJE:
{lista_mercado_permitido}

Actualidad encontrada:
{notas_actualidad or "Sin actualidad disponible."}

Datos extraídos y enriquecidos:
{json.dumps(datos_enriquecidos, ensure_ascii=False, indent=2)}

IMPORTANTE SOBRE LAS CATEGORÍAS:
- Los jugadores en "plantilla" son jugadores que el usuario YA TIENE.
- Los jugadores en "once_establecido" son jugadores que el usuario YA TIENE y que además están alineados.
- Los jugadores en "mercado" son los únicos candidatos a fichaje.
- Está prohibido recomendar fichar jugadores que aparezcan en "plantilla" o "once_establecido".
- Si un jugador de "plantilla" es bueno, recomiéndalo como mantener.
- Si un jugador de "once_establecido" es bueno, recomiéndalo como mantener en el once.
- Si un jugador de "once_establecido" es mala opción, recomiéndalo como cambiar del once, no como vender automáticamente.
- Si "once_establecido" contiene jugadores, el usuario SÍ tiene once configurado.
- Si "plantilla" contiene jugadores, el usuario SÍ tiene plantilla cargada.

Instrucciones:
1. No inventes jugadores que no estén en plantilla o mercado.
2. La sección "Fichajes del mercado" SOLO puede incluir jugadores de la lista "JUGADORES DEL MERCADO PERMITIDOS".
3. Está totalmente prohibido recomendar como fichaje a jugadores de la lista "JUGADORES QUE EL USUARIO YA TIENE".
4. Si un jugador aparece en jugadores_duplicados, trátalo como jugador ya propio o error de lectura.
5. Si la actualidad menciona como oportunidad a un jugador que ya tiene el usuario, NO lo pongas como fichaje; ponlo como "mantener".
6. No descartes automáticamente a un jugador solo porque su selección no haya sido identificada en la captura.
7. Si la selección es desconocida o no confirmada, usa la actualidad encontrada para intentar deducirla.
8. No confundas rival_detectado ni equipo_detectado con selección.
9. Si falta información, dilo claramente.
10. Justifica cada recomendación.
11. Da pujas máximas razonables solo para jugadores fichables del mercado permitido.
12. Prioriza jugadores titulares, selecciones fuertes y buena relación precio/proyección.
13. Penaliza lesionados, suplentes, jugadores caros sin techo y selecciones con riesgo alto.
14. Si no puedes recomendar once completo, explica por qué.
15. Separa claramente:
   - Estado general de plantilla
   - Ventas recomendadas
   - Mantener
   - Fichajes del mercado
   - No fichar
   - Once recomendado
   - Riesgos de lectura
16. Responde en español con secciones claras.
"""

    respuesta = cliente.chat.completions.create(
        model=modelo,
        temperature=0.2,
        messages=[
            {
                "role": "system",
                "content": (
                    "Eres un analista fantasy prudente, concreto y orientado a decisiones. "
                    "Nunca recomiendas fichar jugadores que el usuario ya tiene."
                )
            },
            {
                "role": "user",
                "content": prompt
            }
        ]
    )

    return respuesta.choices[0].message.content or informe_simple(
        datos_enriquecidos,
        presupuesto,
        jornada,
        perfil,
        notas_actualidad
    )