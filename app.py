import json
import os
from datetime import datetime

import pandas as pd
import streamlit as st

try:
    from dotenv import load_dotenv
    load_dotenv()
except ModuleNotFoundError:
    pass

from lector_capturas import extraer_datos_desde_capturas
from motor_mundial import cargar_contexto_mundial, cargar_reglas
from recomendador import enriquecer_datos, generar_informe_ia
from actualidad import buscar_actualidad_mundial


# =========================
# CONFIGURACIÓN INICIAL
# =========================

st.set_page_config(
    page_title="Biwenger Mundial Copilot",
    page_icon="🏆",
    layout="centered"
)


def get_config_value(nombre: str, defecto: str | None = None) -> str | None:
    """
    Lee configuración primero desde Streamlit Secrets.
    Si no existe, lee desde el archivo .env local.
    """

    try:
        if nombre in st.secrets:
            return st.secrets[nombre]
    except Exception:
        pass

    return os.getenv(nombre, defecto)


def comprobar_password() -> None:
    """
    Protege la app online con contraseña.
    Si APP_PASSWORD no existe, deja entrar sin contraseña.
    """

    app_password = get_config_value("APP_PASSWORD")

    if not app_password:
        return

    if "auth_ok" not in st.session_state:
        st.session_state["auth_ok"] = False

    if st.session_state["auth_ok"]:
        return

    st.title("🏆 Biwenger Mundial Copilot")
    st.subheader("Acceso privado")

    password = st.text_input("Contraseña", type="password")

    if st.button("Entrar", type="primary"):
        if password == app_password:
            st.session_state["auth_ok"] = True
            st.rerun()
        else:
            st.error("Contraseña incorrecta.")

    st.stop()


def jugadores_a_dataframe(jugadores: list[dict]) -> pd.DataFrame:
    """
    Convierte una lista de jugadores en DataFrame editable.
    """

    columnas = [
        "nombre",
        "posicion",
        "seleccion",
        "seleccion_confianza",
        "equipo_detectado",
        "rival_detectado",
        "valor_millones",
        "precio_minimo_millones",
        "puntos",
        "estado",
        "observaciones",
        "categoria_confianza",
        "evidencia_categoria",
        "omitir",
        "tipo_origen"
    ]

    if not jugadores:
        return pd.DataFrame(columns=columnas)

    df = pd.DataFrame(jugadores)

    for columna in columnas:
        if columna not in df.columns:
            if columna == "omitir":
                df[columna] = False
            else:
                df[columna] = ""

    return df[columnas]


def dataframe_a_jugadores(df: pd.DataFrame) -> list[dict]:
    """
    Convierte la tabla editada por el usuario en lista de jugadores.
    Ignora filas vacías y filas marcadas como omitir.
    """

    jugadores = []

    for _, fila in df.iterrows():
        nombre = str(fila.get("nombre", "")).strip()

        if not nombre:
            continue

        omitir = fila.get("omitir", False)

        if str(omitir).lower() in ["true", "1", "sí", "si", "yes"]:
            continue

        jugador = {}

        for columna in df.columns:
            valor = fila[columna]

            if pd.isna(valor):
                valor = None

            jugador[columna] = valor

        jugadores.append(jugador)

    return jugadores


def preparar_datos_revisados(
    df_plantilla: pd.DataFrame,
    df_once: pd.DataFrame,
    df_mercado: pd.DataFrame,
    datos_originales: dict
) -> dict:
    """
    Prepara los datos definitivos después de la revisión manual.

    La categoría final la decide la tabla donde queda cada jugador:
    - Plantilla: jugador propio.
    - Once: jugador propio y alineado.
    - Mercado: jugador fichable.
    """

    plantilla = dataframe_a_jugadores(df_plantilla)
    once = dataframe_a_jugadores(df_once)
    mercado = dataframe_a_jugadores(df_mercado)

    for jugador in plantilla:
        jugador["tipo_origen"] = "plantilla_actual"
        jugador["categoria_copiloto"] = "plantilla"
        jugador["es_jugador_propio"] = True
        jugador["esta_en_once"] = False
        jugador["es_fichable"] = False

    for jugador in once:
        jugador["tipo_origen"] = "once_establecido"
        jugador["categoria_copiloto"] = "once_establecido"
        jugador["es_jugador_propio"] = True
        jugador["esta_en_once"] = True
        jugador["es_fichable"] = False

    for jugador in mercado:
        jugador["tipo_origen"] = "mercado"
        jugador["categoria_copiloto"] = "mercado"
        jugador["es_jugador_propio"] = False
        jugador["esta_en_once"] = False
        jugador["es_fichable"] = True

    return {
        "plantilla": plantilla,
        "once_establecido": once,
        "mercado": mercado,
        "presupuesto_detectado": None,
        "dudas_lectura": datos_originales.get("dudas_lectura", []),
        "metadata_capturas": datos_originales.get("metadata_capturas", {})
    }


# =========================
# PROTECCIÓN
# =========================

comprobar_password()


# =========================
# CABECERA
# =========================

st.title("🏆 Biwenger Mundial Copilot")

st.caption(
    "Sube capturas separadas de plantilla, once y mercado. "
    "Primero revisas los jugadores detectados y después generas el informe."
)


# =========================
# SIDEBAR
# =========================

with st.sidebar:
    st.header("Configuración")

    api_key_input = st.text_input(
        "OpenAI API Key",
        value="",
        type="password",
        help="Déjalo vacío si ya has puesto la clave en .env o en Streamlit Secrets."
    )

    modelo_default = get_config_value("OPENAI_MODEL", "gpt-5.4-mini") or "gpt-5.4-mini"

    modelo = st.text_input(
        "Modelo principal",
        value=modelo_default
    )

    modelo_web = get_config_value("OPENAI_WEB_MODEL", modelo) or modelo

    st.divider()

    st.write("Versión 0.4")
    st.write("Con revisión manual de datos detectados.")
    st.write("No entra en Biwenger.")
    st.write("No compra ni vende.")

    api_key_preview = api_key_input or get_config_value("OPENAI_API_KEY")

    if api_key_preview:
        st.success("API Key detectada")
    else:
        st.warning("No se ha detectado API Key")


api_key = api_key_input or get_config_value("OPENAI_API_KEY")


# =========================
# 1. CAPTURAS
# =========================

st.subheader("1. Sube tus capturas por tipo")

capturas_plantilla = st.file_uploader(
    "Plantilla actual completa",
    type=["png", "jpg", "jpeg", "webp"],
    accept_multiple_files=True,
    key="capturas_plantilla"
)

capturas_once = st.file_uploader(
    "Once establecido / alineación actual",
    type=["png", "jpg", "jpeg", "webp"],
    accept_multiple_files=True,
    key="capturas_once"
)

capturas_mercado = st.file_uploader(
    "Mercado disponible",
    type=["png", "jpg", "jpeg", "webp"],
    accept_multiple_files=True,
    key="capturas_mercado"
)


# =========================
# 2. DATOS MANUALES
# =========================

st.subheader("2. Datos manuales")

col1, col2 = st.columns(2)

with col1:
    presupuesto = st.number_input(
        "Presupuesto disponible, en millones",
        min_value=0.0,
        value=0.0,
        step=0.1,
        help="Introduce aquí el saldo disponible que tengas en Biwenger."
    )

with col2:
    jornada = st.selectbox(
        "Jornada / fase",
        [
            "Pre-Mundial",
            "Fase grupos J1",
            "Fase grupos J2",
            "Fase grupos J3",
            "Octavos",
            "Cuartos",
            "Semifinales",
            "Final"
        ]
    )

perfil = st.radio(
    "Perfil de estrategia",
    ["Conservador", "Equilibrado", "Agresivo"],
    horizontal=True,
    index=1
)


# =========================
# 3. LECTURA DE CAPTURAS
# =========================

st.subheader("3. Leer capturas")

st.info(
    "Primero pulsa **Leer capturas**. Después revisa las tablas detectadas. "
    "Solo cuando estén bien, genera el informe."
)

if st.button("Leer capturas", type="primary", use_container_width=True):

    # Limpiamos datos anteriores para evitar que Streamlit mezcle lecturas viejas.
    st.session_state.pop("datos_extraidos", None)
    st.session_state.pop("capturas_leidas", None)

    archivos_por_tipo = {
        "plantilla_actual": capturas_plantilla,
        "once_establecido": capturas_once,
        "mercado": capturas_mercado
    }

    hay_alguna_captura = any(
        archivos_por_tipo[tipo]
        for tipo in archivos_por_tipo
    )

    if not hay_alguna_captura:
        st.warning("Sube al menos una captura para analizar.")
        st.stop()

    if not api_key:
        st.error(
            "No se ha detectado API Key. Añádela en .env, en la barra lateral "
            "o en los Secrets de Streamlit Cloud."
        )
        st.stop()

    with st.spinner("Leyendo capturas y separando plantilla, once y mercado..."):
        datos_extraidos = extraer_datos_desde_capturas(
            archivos_por_tipo=archivos_por_tipo,
            api_key=api_key,
            modelo=modelo
        )

    st.session_state["datos_extraidos"] = datos_extraidos
    st.session_state["capturas_leidas"] = True

    st.success("Capturas leídas. Revisa las tablas antes de generar el informe.")


# =========================
# 4. REVISIÓN DE DATOS
# =========================

if st.session_state.get("capturas_leidas"):

    st.subheader("4. Revisa los datos detectados")

    datos_extraidos = st.session_state["datos_extraidos"]

    st.warning(
        "Revisa las tablas antes de generar el informe. "
        "La IA puede leer jugadores en una categoría incorrecta. "
        "Marca `omitir` o borra filas incorrectas antes de continuar."
    )

    metadata = datos_extraidos.get("metadata_capturas", {})

    with st.expander("Ver resumen de capturas recibidas"):
        st.json(metadata)

    tab_plantilla, tab_once, tab_mercado, tab_dudas = st.tabs(
        ["👥 Plantilla", "✅ Once", "🛒 Mercado", "⚠️ Dudas"]
    )

    with tab_plantilla:
        st.write("Jugadores que YA tienes en plantilla.")
        df_plantilla = jugadores_a_dataframe(datos_extraidos.get("plantilla", []))

        df_plantilla_editado = st.data_editor(
            df_plantilla,
            num_rows="dynamic",
            use_container_width=True,
            key="df_plantilla_editado",
            column_config={
                "omitir": st.column_config.CheckboxColumn(
                    "Omitir",
                    help="Márcalo si este jugador no pertenece a esta tabla."
                )
            }
        )

    with tab_once:
        st.write("Jugadores que YA tienes y están en tu once/alineación.")
        df_once = jugadores_a_dataframe(datos_extraidos.get("once_establecido", []))

        df_once_editado = st.data_editor(
            df_once,
            num_rows="dynamic",
            use_container_width=True,
            key="df_once_editado",
            column_config={
                "omitir": st.column_config.CheckboxColumn(
                    "Omitir",
                    help="Márcalo si este jugador no pertenece a esta tabla."
                )
            }
        )

    with tab_mercado:
        st.write("Jugadores disponibles en mercado.")
        df_mercado = jugadores_a_dataframe(datos_extraidos.get("mercado", []))

        df_mercado_editado = st.data_editor(
            df_mercado,
            num_rows="dynamic",
            use_container_width=True,
            key="df_mercado_editado",
            column_config={
                "omitir": st.column_config.CheckboxColumn(
                    "Omitir",
                    help="Márcalo si este jugador no pertenece a esta tabla."
                )
            }
        )

    with tab_dudas:
        dudas = datos_extraidos.get("dudas_lectura", [])

        if dudas:
            for duda in dudas:
                st.warning(duda)
        else:
            st.success("No hay dudas de lectura registradas.")

    # =========================
    # 5. ACTUALIDAD AUTOMÁTICA
    # =========================

    st.subheader("5. Actualidad automática")

    usar_busqueda_web = st.checkbox(
        "Buscar noticias, lesiones, rotaciones y contexto del Mundial automáticamente",
        value=True
    )

    st.info(
        "La búsqueda de actualidad se hará sobre los datos revisados, no sobre la lectura original."
    )

    # =========================
    # 6. GENERAR INFORME
    # =========================

    st.subheader("6. Generar informe")

    if st.button("Generar informe con datos revisados", type="primary", use_container_width=True):

        datos_revisados = preparar_datos_revisados(
            df_plantilla=df_plantilla_editado,
            df_once=df_once_editado,
            df_mercado=df_mercado_editado,
            datos_originales=datos_extraidos
        )

        contexto = cargar_contexto_mundial()
        reglas = cargar_reglas()

        datos_enriquecidos = enriquecer_datos(
            datos=datos_revisados,
            contexto=contexto,
            reglas=reglas
        )

        resumen_actualidad = ""

        if usar_busqueda_web:
            with st.spinner("Buscando actualidad del Mundial en internet..."):
                resumen_actualidad = buscar_actualidad_mundial(
                    datos_enriquecidos=datos_enriquecidos,
                    jornada=jornada,
                    perfil=perfil,
                    api_key=api_key,
                    modelo_web=modelo_web
                )
        else:
            resumen_actualidad = (
                "Búsqueda web desactivada. El informe se genera solo con capturas y reglas internas."
            )

        with st.spinner("Generando informe de recomendaciones..."):
            informe = generar_informe_ia(
                datos_enriquecidos=datos_enriquecidos,
                presupuesto=presupuesto,
                jornada=jornada,
                perfil=perfil,
                notas_actualidad=resumen_actualidad,
                api_key=api_key,
                modelo=modelo
            )

        st.success("Informe generado.")

        tab_informe, tab_datos, tab_actualidad, tab_descarga = st.tabs(
            ["📋 Informe", "🧾 Datos usados", "🌍 Actualidad", "⬇️ Descargar"]
        )

        with tab_informe:
            st.markdown(informe)

        with tab_datos:
            st.json(datos_enriquecidos)

        with tab_actualidad:
            st.markdown(resumen_actualidad)

        with tab_descarga:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M")

            st.download_button(
                "Descargar informe Markdown",
                data=informe,
                file_name=f"informe_biwenger_{timestamp}.md",
                mime="text/markdown",
                use_container_width=True
            )

            st.download_button(
                "Descargar datos JSON",
                data=json.dumps(
                    datos_enriquecidos,
                    ensure_ascii=False,
                    indent=2
                ),
                file_name=f"datos_biwenger_{timestamp}.json",
                mime="application/json",
                use_container_width=True
            )

else:
    st.info(
        "Sube capturas de plantilla, once y mercado. Después pulsa **Leer capturas**."
    )