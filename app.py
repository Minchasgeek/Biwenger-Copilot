import json
import os
from datetime import datetime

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
    Protege la app online con una contraseña simple.
    Si APP_PASSWORD no existe, la app queda sin contraseña.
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


# =========================
# PROTECCIÓN DE ACCESO
# =========================

comprobar_password()


# =========================
# CABECERA
# =========================

st.title("🏆 Biwenger Mundial Copilot")

st.caption(
    "Sube capturas separadas de plantilla, once y mercado. "
    "El copiloto analiza tu equipo, busca actualidad y genera recomendaciones."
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
        help=(
            "Déjalo vacío si ya has puesto la clave en el archivo .env "
            "o en los Secrets de Streamlit Cloud."
        )
    )

    modelo_default = get_config_value("OPENAI_MODEL", "gpt-5.4-mini") or "gpt-5.4-mini"

    modelo = st.text_input(
        "Modelo principal",
        value=modelo_default
    )

    modelo_web = get_config_value("OPENAI_WEB_MODEL", modelo) or modelo

    st.divider()

    st.write("Versión 0.3")
    st.write("No entra en Biwenger.")
    st.write("No compra ni vende.")
    st.write("Solo analiza capturas y recomienda.")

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
# 3. ACTUALIDAD AUTOMÁTICA
# =========================

st.subheader("3. Actualidad automática")

usar_busqueda_web = st.checkbox(
    "Buscar noticias, lesiones, rotaciones y contexto del Mundial automáticamente",
    value=True
)

st.info(
    "El copiloto intentará buscar información actualizada en internet sobre los jugadores "
    "detectados en tu plantilla, once y mercado."
)


# =========================
# 4. GENERAR INFORME
# =========================

st.subheader("4. Generar informe")

if st.button("Analizar equipo", type="primary", use_container_width=True):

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
            "No se ha detectado API Key. Añádela en el archivo .env, "
            "en la barra lateral o en los Secrets de Streamlit Cloud."
        )
        st.stop()

    with st.spinner("Leyendo capturas y separando plantilla, once y mercado..."):
        datos_extraidos = extraer_datos_desde_capturas(
            archivos_por_tipo=archivos_por_tipo,
            api_key=api_key,
            modelo=modelo
        )

    contexto = cargar_contexto_mundial()
    reglas = cargar_reglas()

    datos_enriquecidos = enriquecer_datos(
        datos=datos_extraidos,
        contexto=contexto,
        reglas=reglas
    )

    presupuesto_final = presupuesto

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
            presupuesto=presupuesto_final,
            jornada=jornada,
            perfil=perfil,
            notas_actualidad=resumen_actualidad,
            api_key=api_key,
            modelo=modelo
        )

    st.success("Informe generado.")

    tab_informe, tab_datos, tab_actualidad, tab_descarga = st.tabs(
        ["📋 Informe", "🧾 Datos extraídos", "🌍 Actualidad", "⬇️ Descargar"]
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
        "Sube capturas de plantilla, once y mercado. Después indica presupuesto y pulsa **Analizar equipo**."
    )