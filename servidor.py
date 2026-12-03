import logging
import os
import secrets
from functools import lru_cache
from pathlib import Path
from typing import Annotated

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from pydantic import BaseModel, Field

RAIZ = Path(__file__).resolve().parent
load_dotenv(RAIZ / ".env")

from agente import CANDADO, abrir_biblioteca, datos_libro, datos_multas_de, datos_prestamo

seguridad = HTTPBasic(auto_error=False)
APP_NAME = "lectocampus"
COOKIE = "lectocampus_sesion"

SESIONES = {}
EJECUTORES_ESTUDIANTE = {}


def acceso(credenciales: Annotated[HTTPBasicCredentials | None, Depends(seguridad)]):
    clave = os.getenv("APP_PASSWORD")
    if not clave:
        if os.getenv("RENDER"):
            raise HTTPException(503, "Configura APP_PASSWORD en Render.")
        return
    if not credenciales or credenciales.username != "admin" or not secrets.compare_digest(
        credenciales.password.encode(), clave.encode()
    ):
        raise HTTPException(401, "Se requiere acceso al asistente.",
                            headers={"WWW-Authenticate": 'Basic realm="LectoCampus"'})


def sesion_actual(request: Request) -> dict:
    token = request.cookies.get(COOKIE, "")
    datos = SESIONES.get(token)
    if datos is None:
        raise HTTPException(401, "Ingresa con tu ID.")
    return {**datos, "token": token}


def solo_bibliotecario(sesion: Annotated[dict, Depends(sesion_actual)]) -> dict:
    if sesion["rol"] != "bibliotecario":
        raise HTTPException(403, "Esta acción es solo para el bibliotecario.")
    return sesion


app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)


@app.get("/healthz")
def salud():
    return {"status": "ok"}


@app.get("/vendor/chart.umd.js", dependencies=[Depends(acceso)])
def biblioteca_graficos():
    return FileResponse(RAIZ / "static/vendor/chart.umd.js", media_type="application/javascript")


@app.get("/", dependencies=[Depends(acceso)])
def mostrar_pagina():
    return FileResponse(RAIZ / "static/index.html", headers={"Cache-Control": "no-store"})


class Ingreso(BaseModel):
    id_persona: str = Field(min_length=1, max_length=20)


@app.post("/entrar", dependencies=[Depends(acceso)])
def entrar(ingreso: Ingreso, request: Request, response: Response):
    biblio = abrir_biblioteca()
    id_persona = ingreso.id_persona.strip().upper()
    if id_persona in biblio.bibliotecarios:
        rol, persona = "bibliotecario", biblio.bibliotecarios[id_persona]
    elif id_persona in biblio.usuarios:
        rol, persona = "estudiante", biblio.usuarios[id_persona]
    else:
        raise HTTPException(404, "No encontramos ese ID. Revisa que esté bien escrito.")

    antiguo = request.cookies.get(COOKIE, "")
    SESIONES.pop(antiguo, None)
    token = secrets.token_hex(16)
    SESIONES[token] = {"rol": rol, "id": persona.id_persona, "nombre": persona.nombre}
    response.set_cookie(COOKIE, token, httponly=True, samesite="strict",
                        secure=bool(os.getenv("RENDER")) or request.url.scheme == "https")
    return {"rol": rol, "id": persona.id_persona, "nombre": persona.nombre}


@app.post("/salir", dependencies=[Depends(acceso)])
def salir(request: Request, response: Response):
    SESIONES.pop(request.cookies.get(COOKIE, ""), None)
    response.delete_cookie(COOKIE)
    return {"mensaje": "Sesión cerrada."}


@app.get("/yo", dependencies=[Depends(acceso)])
def quien_soy(sesion: Annotated[dict, Depends(sesion_actual)]):
    return {"rol": sesion["rol"], "id": sesion["id"], "nombre": sesion["nombre"]}


@app.get("/libros", dependencies=[Depends(acceso), Depends(sesion_actual)])
def ver_libros(texto: str = ""):
    biblio = abrir_biblioteca()
    libros = biblio.buscar_libros(texto) if texto.strip() else biblio.listar_libros()
    return {"libros": [datos_libro(libro) for libro in libros]}


@app.get("/resumen", dependencies=[Depends(acceso), Depends(solo_bibliotecario)])
def resumen():
    biblio = abrir_biblioteca()
    deudores = biblio.deudores()
    libros = list(biblio.libros.values())
    return {
        "titulos": len(libros),
        "disponibles": sum(libro.consultar_disponibilidad() for libro in libros),
        "categorias": len({libro.categoria.nombre for libro in libros}),
        "con_multa": len(deudores),
        "por_cobrar": sum(monto for _, monto in deudores),
    }


@app.get("/cuenta/{id_persona}", dependencies=[Depends(acceso)])
def ver_cuenta(id_persona: str, sesion: Annotated[dict, Depends(sesion_actual)]):
    id_persona = id_persona.strip().upper()
    if sesion["rol"] == "estudiante" and id_persona != sesion["id"]:
        raise HTTPException(403, "Solo puedes ver tu propia cuenta.")
    biblio = abrir_biblioteca()
    usuario = biblio.usuarios.get(id_persona)
    if usuario is None:
        raise HTTPException(404, "No existe un estudiante con ese ID.")
    return {
        "estudiante": usuario.nombre,
        "limite_prestamos": usuario.limite_prestamos,
        "prestamos": [datos_prestamo(p) for p in biblio.prestamos_activos_de(usuario)],
        "multas": datos_multas_de(biblio, usuario),
    }


class SolicitudPrestamo(BaseModel):
    id_persona: str = Field(default="", max_length=20)
    isbn: str = Field(min_length=1, max_length=20)


@app.post("/prestamos", dependencies=[Depends(acceso)])
def nuevo_prestamo(solicitud: SolicitudPrestamo, sesion: Annotated[dict, Depends(sesion_actual)]):
    if sesion["rol"] == "estudiante":
        id_persona = sesion["id"]
    else:
        id_persona = solicitud.id_persona.strip().upper()
        if not id_persona:
            raise HTTPException(422, "Escribe el ID del estudiante.")
    with CANDADO:
        biblio = abrir_biblioteca()
        usuario = biblio.usuarios.get(id_persona)
        if usuario is None:
            raise HTTPException(404, "No existe un estudiante con ese ID.")
        try:
            prestamo = biblio.registrar_prestamo(usuario, solicitud.isbn.strip())
        except ValueError as error:
            raise HTTPException(409, str(error)) from None
        biblio.guardar_todo()
    return {"mensaje": f"Préstamo registrado para {usuario.nombre}.", **datos_prestamo(prestamo)}


class SolicitudDevolucion(BaseModel):
    id_persona: str = Field(min_length=1, max_length=20)
    isbn: str = Field(min_length=1, max_length=20)


@app.post("/devoluciones", dependencies=[Depends(acceso), Depends(solo_bibliotecario)])
def nueva_devolucion(solicitud: SolicitudDevolucion):
    with CANDADO:
        biblio = abrir_biblioteca()
        prestamo = biblio.buscar_prestamo_activo(solicitud.id_persona.strip().upper(), solicitud.isbn.strip())
        if prestamo is None:
            raise HTTPException(404, "Ese estudiante no tiene prestado ese libro.")
        biblio.registrar_devolucion(prestamo.id_prestamo)
        biblio.guardar_todo()
    return {"mensaje": f"Devolución registrada para {prestamo.usuario.nombre}.",
            "titulo": prestamo.ejemplar.libro.titulo,
            "dias_de_atraso": prestamo.dias_de_atraso(),
            "multa_soles": prestamo.monto_multa()}


class PagoMulta(BaseModel):
    id_persona: str = Field(min_length=1, max_length=20)


@app.post("/multas/pagar", dependencies=[Depends(acceso), Depends(solo_bibliotecario)])
def pagar_multa(pago: PagoMulta):
    with CANDADO:
        biblio = abrir_biblioteca()
        usuario = biblio.usuarios.get(pago.id_persona.strip().upper())
        if usuario is None:
            raise HTTPException(404, "No existe un estudiante con ese ID.")
        try:
            monto = biblio.pagar_multas(usuario)
        except ValueError as error:
            raise HTTPException(409, str(error)) from None
        biblio.guardar_todo()
    return {"mensaje": f"Pago registrado para {usuario.nombre}.", "pagado_soles": monto}


class Pregunta(BaseModel):
    texto: str = Field(min_length=1, max_length=3000)


@lru_cache(maxsize=1)
def ejecutor_bibliotecario():
    from google.adk.runners import InMemoryRunner
    from agente import crear_agente
    return InMemoryRunner(agent=crear_agente(), app_name=APP_NAME)


def ejecutor_para(sesion: dict):
    if sesion["rol"] == "bibliotecario":
        return ejecutor_bibliotecario()
    from google.adk.runners import InMemoryRunner
    from agente import crear_agente
    ejecutor = EJECUTORES_ESTUDIANTE.get(sesion["id"])
    if ejecutor is None:
        usuario = abrir_biblioteca().usuarios[sesion["id"]]
        ejecutor = InMemoryRunner(agent=crear_agente(usuario), app_name=APP_NAME)
        EJECUTORES_ESTUDIANTE[sesion["id"]] = ejecutor
    return ejecutor


@app.post("/chat", dependencies=[Depends(acceso)])
async def chat(pregunta: Pregunta, sesion: Annotated[dict, Depends(sesion_actual)]):
    texto = pregunta.texto.strip()
    if not texto:
        raise HTTPException(422, "Escribe una pregunta.")
    try:
        ejecutor = ejecutor_para(sesion)
    except ValueError as error:
        logging.warning("La configuración del agente es inválida (%s).", type(error).__name__)
        raise HTTPException(503, "Revisa PROVEEDOR y la clave API en la configuración del servicio.") from None
    except ImportError:
        raise HTTPException(503, "Revisa la instalación de las dependencias del proveedor.") from None

    from google.genai import types
    servicio = ejecutor.session_service
    token = sesion["token"]
    existente = await servicio.get_session(app_name=APP_NAME, user_id=token, session_id=token)
    if existente is None:
        await servicio.create_session(app_name=APP_NAME, user_id=token, session_id=token)

    respuesta, grafico = "", None
    mensaje = types.Content(role="user", parts=[types.Part(text=texto)])
    try:
        async for evento in ejecutor.run_async(user_id=token, session_id=token, new_message=mensaje):
            for resultado in evento.get_function_responses():
                if resultado.name == "crear_grafico":
                    grafico = resultado.response
            if evento.is_final_response() and evento.content:
                partes = evento.content.parts or []
                ultimo = " ".join(p.text for p in partes if p.text and not getattr(p, "thought", False))
                if ultimo:
                    respuesta = ultimo
    except Exception as error:
        codigo = getattr(error, "status_code", None) or getattr(error, "code", None)
        logging.warning("Fallo de la consulta (%s, código %s).", type(error).__name__,
                        codigo if isinstance(codigo, int) else "-")
        if str(codigo) == "429":
            raise HTTPException(429, "El proveedor alcanzó su cuota. Revisa el límite de tu clave.") from None
        raise HTTPException(502, "La consulta falló. Revisa el modelo, la clave y el estado del proveedor. "
                                 "Si estabas registrando un préstamo, consulta su estado antes de repetirlo.") from None
    if not respuesta and not grafico:
        raise HTTPException(502, "El proveedor terminó sin una respuesta visible.")
    return {"respuesta": respuesta or "Aquí tienes el gráfico.", "grafico": grafico}
