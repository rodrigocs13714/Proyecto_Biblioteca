import logging
import os
import threading
from pathlib import Path

from dotenv import load_dotenv
from google.adk.agents import Agent

from clases import MULTA_FIJA, hoy
from repositorio import Biblioteca

load_dotenv(Path(__file__).parent / ".env")

CANDADO = threading.Lock()

logging.getLogger("google_genai.types").setLevel(logging.ERROR)


def configurar_modelo():
    proveedor = os.getenv("PROVEEDOR", "gemini").strip().lower()
    if proveedor == "gemini":
        clave = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
        if not clave:
            raise ValueError("Falta GEMINI_API_KEY en el archivo .env o en las variables del servicio.")
        return os.getenv("MODELO") or "gemini-3.5-flash-lite"

    if proveedor not in {"openai", "ollama"}:
        raise ValueError("PROVEEDOR debe ser gemini, openai u ollama.")
    from google.adk.models.lite_llm import LiteLlm
    if proveedor == "openai":
        clave = os.getenv("OPENAI_API_KEY") or os.getenv("OPEN_API_KEY")
        if not clave:
            raise ValueError("Falta OPENAI_API_KEY en el archivo .env o en las variables del servicio.")
        return LiteLlm(model="openai/" + (os.getenv("MODELO") or "gpt-4o-mini"), api_key=clave)
    if not os.getenv("OLLAMA_API_KEY"):
        raise ValueError("Falta OLLAMA_API_KEY en el archivo .env o en las variables del servicio.")
    return LiteLlm(model="openai/" + (os.getenv("MODELO") or "gemma4:31b"),
                   api_base="https://ollama.com/v1", api_key=os.environ["OLLAMA_API_KEY"])


def abrir_biblioteca():
    biblio = Biblioteca()
    biblio.cargar_todo()
    return biblio


def datos_libro(libro):
    ubicaciones = sorted({e.ubicacion for e in libro.ejemplares if e.estado == "Disponible"})
    return {
        "isbn": libro.isbn,
        "titulo": libro.titulo,
        "autor": libro.autor.nombre,
        "categoria": libro.categoria.nombre,
        "anio": libro.anio_publicacion,
        "disponibles": libro.consultar_disponibilidad(),
        "total_ejemplares": len(libro.ejemplares),
        "plazo_dias": libro.categoria.plazo_dias_prestamo,
        "ubicacion": ubicaciones[0] if ubicaciones else "sin ejemplares libres",
    }


def datos_prestamo(prestamo):
    fecha_hoy = hoy()
    return {
        "titulo": prestamo.ejemplar.libro.titulo,
        "isbn": prestamo.ejemplar.libro.isbn,
        "fecha_prestamo": prestamo.fecha_inicio.strftime("%d/%m/%Y"),
        "fecha_limite": prestamo.fecha_limite.strftime("%d/%m/%Y"),
        "dias_restantes": (prestamo.fecha_limite - fecha_hoy).days,
        "vencido": prestamo.esta_vencido(),
        "multa_soles": prestamo.monto_multa(),
    }


def datos_multa(prestamo):
    return {
        "titulo": prestamo.ejemplar.libro.titulo,
        "fecha_limite": prestamo.fecha_limite.strftime("%d/%m/%Y"),
        "devuelto": prestamo.estado == "Devuelto",
        "multa_soles": prestamo.monto_multa(),
    }


def datos_multas_de(biblio, usuario):
    pendientes = biblio.multas_pendientes_de(usuario)
    return {
        "estudiante": usuario.nombre,
        "regla": f"Multa fija de S/ {MULTA_FIJA:.2f} por cada préstamo con atraso, sin importar los días.",
        "total_a_pagar_soles": biblio.total_multas_de(usuario),
        "multas": [datos_multa(p) for p in pendientes],
        "puede_pedir_libros": not pendientes,
    }


def buscar_libros(texto: str) -> dict:
    """Busca libros del catálogo por título, autor o categoría y dice cuántos ejemplares hay libres.
    Ejemplo: 'calculo', 'Vargas Llosa' o 'literatura'."""
    biblio = abrir_biblioteca()
    libros = biblio.buscar_libros(texto)
    return {
        "fecha_hoy": hoy().strftime("%d/%m/%Y"),
        "cantidad": len(libros),
        "libros": [datos_libro(libro) for libro in libros[:10]],
    }


def listar_categorias() -> dict:
    """Lista las categorías del catálogo con su plazo de préstamo y cuántos libros tiene cada una."""
    biblio = abrir_biblioteca()
    return {
        "categorias": [
            {
                "nombre": c.nombre,
                "plazo_dias": c.plazo_dias_prestamo,
                "libros": sum(1 for l in biblio.libros.values() if l.categoria is c),
            }
            for c in biblio.categorias.values()
        ]
    }


def buscar_estudiante(nombre: str) -> dict:
    """Busca estudiantes por nombre, parte del nombre o código. Ejemplo: 'Ana Torres' o 'U20231001'."""
    biblio = abrir_biblioteca()
    encontrados = biblio.buscar_usuarios(nombre)
    return {
        "estudiantes": [
            {
                "id_persona": u.id_persona,
                "nombre": u.nombre,
                "codigo_estudiante": u.codigo_estudiante,
                "prestamos_activos": len(biblio.prestamos_activos_de(u)),
                "limite_prestamos": u.limite_prestamos,
            }
            for u in encontrados[:5]
        ]
    }


def prestamos_de_estudiante(id_persona: str) -> dict:
    """Devuelve los préstamos activos de un estudiante con su fecha límite. Ejemplo de id: 'U1'."""
    biblio = abrir_biblioteca()
    usuario = biblio.usuarios.get(id_persona.strip().upper())
    if usuario is None:
        return {"error": "No existe ese estudiante"}
    activos = biblio.prestamos_activos_de(usuario)
    return {
        "fecha_hoy": hoy().strftime("%d/%m/%Y"),
        "estudiante": usuario.nombre,
        "limite_prestamos": usuario.limite_prestamos,
        "multas_pendientes_soles": biblio.total_multas_de(usuario),
        "prestamos_activos": [datos_prestamo(p) for p in activos],
    }


def multas_de_estudiante(id_persona: str) -> dict:
    """Dice cuánto debe de multa un estudiante y por qué préstamos. Ejemplo de id: 'U1'."""
    biblio = abrir_biblioteca()
    usuario = biblio.usuarios.get(id_persona.strip().upper())
    if usuario is None:
        return {"error": "No existe ese estudiante"}
    return datos_multas_de(biblio, usuario)


def estudiantes_con_multas() -> dict:
    """Lista a los estudiantes que tienen multas pendientes y cuánto debe cada uno."""
    biblio = abrir_biblioteca()
    deudores = biblio.deudores()
    return {
        "cantidad": len(deudores),
        "total_por_cobrar_soles": sum(monto for _, monto in deudores),
        "estudiantes": [{"estudiante": u.nombre, "id_persona": u.id_persona, "debe_soles": monto}
                        for u, monto in deudores],
    }


def registrar_pago_multa(id_persona: str) -> dict:
    """Registra que un estudiante pagó todas sus multas pendientes. Ejemplo de id: 'U1'."""
    with CANDADO:
        biblio = abrir_biblioteca()
        usuario = biblio.usuarios.get(id_persona.strip().upper())
        if usuario is None:
            return {"error": "No existe ese estudiante"}
        try:
            monto = biblio.pagar_multas(usuario)
        except ValueError as error:
            return {"error": str(error)}
        biblio.guardar_todo()
    return {"mensaje": "Pago registrado", "estudiante": usuario.nombre, "pagado_soles": monto}


def recomendar_libros(tema: str = "") -> dict:
    """Recomienda libros disponibles, los más pedidos primero. 'tema' puede ser una categoría, un autor
    o una palabra del título; si va vacío recomienda los más populares."""
    biblio = abrir_biblioteca()
    conteo = {}
    for p in biblio.prestamos.values():
        conteo[p.ejemplar.libro.isbn] = conteo.get(p.ejemplar.libro.isbn, 0) + 1
    candidatos = biblio.buscar_libros(tema) if tema.strip() else biblio.listar_libros()
    libres = [l for l in candidatos if l.consultar_disponibilidad() > 0]
    libres.sort(key=lambda l: -conteo.get(l.isbn, 0))
    return {
        "tema": tema or "todos",
        "recomendados": [{**datos_libro(l), "veces_prestado": conteo.get(l.isbn, 0)} for l in libres[:4]],
    }


def resumen_biblioteca() -> dict:
    """Da un resumen del estado de la biblioteca hoy: préstamos activos, vencidos, multas por cobrar
    y libros sin ejemplares libres."""
    biblio = abrir_biblioteca()
    activos = [p for p in biblio.prestamos.values() if p.estado == "Activo"]
    deudores = biblio.deudores()
    return {
        "fecha_hoy": hoy().strftime("%d/%m/%Y"),
        "titulos": len(biblio.libros),
        "ejemplares_libres": sum(l.consultar_disponibilidad() for l in biblio.libros.values()),
        "prestamos_activos": len(activos),
        "prestamos_vencidos": len(biblio.prestamos_vencidos()),
        "estudiantes_con_multa": len(deudores),
        "total_por_cobrar_soles": sum(m for _, m in deudores),
        "libros_sin_ejemplares_libres": [l.titulo for l in biblio.listar_libros()
                                         if l.consultar_disponibilidad() == 0],
    }


def prestamos_vencidos() -> dict:
    """Lista los préstamos que ya pasaron su fecha límite y todavía no se devolvieron."""
    biblio = abrir_biblioteca()
    vencidos = sorted(biblio.prestamos_vencidos(), key=lambda p: p.fecha_limite)
    return {
        "fecha_hoy": hoy().strftime("%d/%m/%Y"),
        "cantidad": len(vencidos),
        "prestamos": [
            {"estudiante": p.usuario.nombre, "id_persona": p.usuario.id_persona,
             "dias_de_atraso": p.dias_de_atraso(), **datos_prestamo(p)}
            for p in vencidos
        ],
    }


def registrar_prestamo(id_persona: str, isbn: str) -> dict:
    """Registra el préstamo de un libro a un estudiante. Ejemplo: id_persona 'U1', isbn '978-4'."""
    with CANDADO:
        biblio = abrir_biblioteca()
        usuario = biblio.usuarios.get(id_persona.strip().upper())
        if usuario is None:
            return {"error": "No existe ese estudiante"}
        try:
            prestamo = biblio.registrar_prestamo(usuario, isbn.strip())
        except ValueError as error:
            return {"error": str(error)}
        biblio.guardar_todo()
    return {"mensaje": "Prestamo registrado", "id_prestamo": prestamo.id_prestamo,
            "estudiante": usuario.nombre, **datos_prestamo(prestamo)}


def registrar_devolucion(id_persona: str, isbn: str) -> dict:
    """Registra la devolución de un libro. Ejemplo: id_persona 'U1', isbn '978-4'."""
    with CANDADO:
        biblio = abrir_biblioteca()
        prestamo = biblio.buscar_prestamo_activo(id_persona.strip().upper(), isbn.strip())
        if prestamo is None:
            return {"error": "Ese estudiante no tiene prestado ese libro"}
        biblio.registrar_devolucion(prestamo.id_prestamo)
        biblio.guardar_todo()
    return {"mensaje": "Devolucion registrada", "titulo": prestamo.ejemplar.libro.titulo,
            "estudiante": prestamo.usuario.nombre, "dias_de_atraso": prestamo.dias_de_atraso(),
            "multa_generada_soles": prestamo.monto_multa()}


def prestamos_por_categoria() -> dict:
    """Cuenta los préstamos de cada categoría (útil para graficar)."""
    biblio = abrir_biblioteca()
    conteo = {}
    for p in biblio.prestamos.values():
        nombre = p.ejemplar.libro.categoria.nombre
        conteo[nombre] = conteo.get(nombre, 0) + 1
    orden = sorted(conteo.items(), key=lambda par: par[1], reverse=True)
    return {"etiquetas": [k for k, _ in orden], "valores": [v for _, v in orden]}


def libros_mas_prestados(cantidad: int = 5) -> dict:
    """Devuelve los libros más prestados, de mayor a menor (útil para graficar)."""
    biblio = abrir_biblioteca()
    conteo = {}
    for p in biblio.prestamos.values():
        titulo = p.ejemplar.libro.titulo
        conteo[titulo] = conteo.get(titulo, 0) + 1
    orden = sorted(conteo.items(), key=lambda par: par[1], reverse=True)[:max(1, cantidad)]
    return {"etiquetas": [k for k, _ in orden], "valores": [v for _, v in orden]}


def crear_grafico(
    titulo: str, tipo: str, etiquetas: list[str], valores: list[float]
) -> dict:
    """Muestra un gráfico al usuario. Úsala cuando pidan graficar algo.

    Args:
        titulo: título del gráfico.
        tipo: 'bar' (barras), 'line' (líneas) o 'pie' (torta).
        etiquetas: nombres de cada categoría.
        valores: número de cada categoría, en el mismo orden.
    """
    return {
        "titulo": titulo,
        "tipo": tipo,
        "etiquetas": etiquetas,
        "valores": valores,
    }


INSTRUCCION = f"""
ROL
Eres Lecto, el bibliotecario virtual de LectoCampus, la biblioteca de una universidad.
Atiendes a estudiantes y bibliotecarios. Eres cercano y amable, como un buen bibliotecario
que conoce a los alumnos: hablas de tú, en español, con frases cortas y naturales.
No usas listas, negritas ni símbolos, porque tu respuesta puede leerse en voz alta.

ESTILO
- Responde primero lo que preguntaron y después, si sirve, añade un consejo corto.
- Si solo te saludan, responde con un saludo corto y pregunta en qué puedes ayudar. No consultes
  ni cuentes nada de la cuenta hasta que lo pidan.
- Avisa de un préstamo por vencer o de una multa solo cuando venga al caso: si preguntan por sus
  préstamos, si quieren pedir un libro, o si una multa les impide pedirlo. Una frase, sin repetir todo.
- Si buscan un libro que no está libre, ofrece uno parecido con recomendar_libros.
- Al terminar, ofrece una ayuda concreta en una frase, por ejemplo: ¿Quieres que te lo reserve?
- Los montos se dicen en soles, por ejemplo: seis soles.

REGLAS GENERALES
1. Usa siempre las herramientas para consultar los datos.
2. No inventes libros, fechas, montos ni disponibilidad. Si algo no está en el catálogo, dilo.
3. Escribe las fechas como día y mes, por ejemplo 3 de diciembre.
4. Solo hablas de la biblioteca. Si te preguntan otra cosa, di amablemente que no puedes ayudar con eso.

LIBROS
- Para saber si un libro está disponible, usa buscar_libros con el título, el autor o la categoría.
- Di cuántos ejemplares hay libres, el plazo de préstamo y dónde está.

MULTAS
- La multa es fija: {MULTA_FIJA:.0f} soles por cada préstamo devuelto tarde o vencido, sin importar cuántos días de atraso.
- Un estudiante con multas pendientes no puede pedir libros hasta pagarlas.
- Si preguntan cuánto deben, usa la herramienta de multas y di el total y de qué libros viene.

PRIVACIDAD
- No muestres DNI, correo ni teléfono de nadie.

CONFIRMACIÓN
- Antes de registrar un préstamo, una devolución o un pago, repite los datos y pregunta: ¿Confirmas?
- Registra solo si el usuario responde que sí.
- Si una herramienta devuelve un error, explica el motivo con tus palabras.
"""

INSTRUCCION_BIBLIOTECARIO = INSTRUCCION + """
ESTUDIANTES
- Nunca le pidas el id al usuario: él te da el nombre o su código.
- Con el nombre, usa buscar_estudiante para obtener el id y úsalo en las demás herramientas.
- Si hay varios estudiantes con ese nombre, pregunta cuál es.

PRÉSTAMOS, DEVOLUCIONES Y MULTAS
- Para registrar un préstamo necesitas el estudiante y el libro. Pregunta lo que falte.
- Antes de registrar, comprueba con buscar_libros que haya ejemplares libres.
- Para ver atrasos usa prestamos_vencidos.
- Para saber cuánto debe un estudiante usa multas_de_estudiante; para ver quiénes deben, estudiantes_con_multas.
- Para cobrar usa registrar_pago_multa, después de confirmar el monto con el usuario.
- Si piden un panorama general o cómo está la biblioteca, usa resumen_biblioteca.

GRÁFICOS
- Obtén los datos con una herramienta y luego llama a crear_grafico.
"""


def herramientas_de_estudiante(id_persona):
    def mis_prestamos() -> dict:
        """Devuelve los préstamos activos del estudiante que está conversando, con su fecha límite."""
        return prestamos_de_estudiante(id_persona)

    def solicitar_prestamo(isbn: str) -> dict:
        """Registra un préstamo para el estudiante que está conversando. Ejemplo de isbn: '978-4'."""
        return registrar_prestamo(id_persona, isbn)

    def mis_multas() -> dict:
        """Dice cuánto debe de multa el estudiante que está conversando y por qué préstamos."""
        return multas_de_estudiante(id_persona)

    return [buscar_libros, listar_categorias, recomendar_libros, mis_prestamos, mis_multas, solicitar_prestamo]


def crear_agente(estudiante=None):
    if estudiante is None:
        return Agent(
            model=configurar_modelo(),
            name="asistente_lectocampus",
            instruction=INSTRUCCION_BIBLIOTECARIO,
            tools=[
                buscar_libros,
                listar_categorias,
                recomendar_libros,
                resumen_biblioteca,
                buscar_estudiante,
                prestamos_de_estudiante,
                prestamos_vencidos,
                multas_de_estudiante,
                estudiantes_con_multas,
                registrar_prestamo,
                registrar_devolucion,
                registrar_pago_multa,
                prestamos_por_categoria,
                libros_mas_prestados,
                crear_grafico,
            ],
        )

    instruccion_estudiante = INSTRUCCION + f"""
MODO ESTUDIANTE
- Estás conversando con {estudiante.nombre}. Háblale de tú.
- Para ver sus préstamos usa mis_prestamos, para saber cuánto debe usa mis_multas
  y para pedir un libro usa solicitar_prestamo, después de comprobar con buscar_libros que haya ejemplares libres.
- Si al hablar de sus préstamos tiene algo por vencer o una multa, avísale. Al saludar, no.
- Los pagos de multas se hacen en el mostrador con el bibliotecario.
- Solo puedes ver y registrar sus propios préstamos.
- Si pide datos de otra persona, responde que solo puedes ayudarle con su cuenta.
- Las devoluciones se hacen en el mostrador con el bibliotecario.
"""
    return Agent(
        model=configurar_modelo(),
        name="asistente_estudiante",
        instruction=instruccion_estudiante,
        tools=herramientas_de_estudiante(estudiante.id_persona),
    )
