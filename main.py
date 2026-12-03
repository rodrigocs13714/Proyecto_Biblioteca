import asyncio

from repositorio import Biblioteca


def pedir_entero(mensaje, por_defecto=None):
    texto = input(mensaje).strip()
    if texto == "" and por_defecto is not None:
        return por_defecto
    return int(texto)


def pausa():
    input("\nPresiona Enter para volver al menu...")


def menu_bibliotecario(biblio: Biblioteca, bibliotecario):
    while True:
        print(bibliotecario.mostrar_menu())
        opcion = input("Elige una opcion: ").strip()

        if opcion == "1":
            registrar_libro_interactivo(biblio)
            pausa()
        elif opcion == "2":
            registrar_prestamo_interactivo(biblio)
            pausa()
        elif opcion == "3":
            registrar_devolucion_interactivo(biblio)
            pausa()
        elif opcion == "4":
            listar_libros_interactivo(biblio)
            pausa()
        elif opcion == "5":
            conversar_con_asistente(biblio)
        elif opcion == "6":
            cobrar_multas_interactivo(biblio)
            pausa()
        elif opcion == "0":
            break
        else:
            print("Opcion no valida.")


def menu_usuario(biblio: Biblioteca, usuario):
    while True:
        print(usuario.mostrar_menu())
        opcion = input("Elige una opcion: ").strip()

        if opcion == "1":
            listar_libros_interactivo(biblio)
            pausa()
        elif opcion == "2":
            registrar_prestamo_interactivo(biblio, usuario_fijo=usuario)
            pausa()
        elif opcion == "3":
            ver_mis_prestamos(biblio, usuario)
            pausa()
        elif opcion == "4":
            conversar_con_asistente(biblio, usuario)
        elif opcion == "0":
            break
        else:
            print("Opcion no valida.")


def registrar_libro_interactivo(biblio: Biblioteca):
    print("\n-- Registrar libro --")
    isbn = input("ISBN: ").strip()
    if isbn in biblio.libros:
        print("Ya existe un libro con ese ISBN.")
        return

    titulo = input("Titulo: ").strip()
    anio = pedir_entero("Anio de publicacion: ")

    nombre_autor = input("Autor: ").strip()
    autor = biblio.buscar_autor(nombre_autor)
    if autor is None:
        autor = biblio.registrar_autor(nombre_autor)
        print(f"Autor nuevo registrado: {autor}")

    nombre_categoria = input("Categoria: ").strip()
    categoria = biblio.buscar_categoria(nombre_categoria)
    if categoria is None:
        plazo = pedir_entero("Categoria nueva. Plazo de prestamo en dias [7]: ", por_defecto=7)
        categoria = biblio.registrar_categoria(nombre_categoria, plazo)
    else:
        print(f"Categoria encontrada: {categoria}")

    cantidad = pedir_entero("Cantidad de libros [1]: ", por_defecto=1)

    libro = biblio.registrar_libro(isbn, titulo, anio, autor, categoria, cantidad)
    print(f"Libro registrado: {libro}")


def listar_libros_interactivo(biblio: Biblioteca):
    print("\n-- Libros de la biblioteca --")
    libros = biblio.listar_libros()
    if not libros:
        print("Todavia no hay libros registrados.")
        return
    for libro in libros:
        print(" -", libro)


def registrar_prestamo_interactivo(biblio: Biblioteca, usuario_fijo=None):
    print("\n-- Registrar prestamo --")
    if usuario_fijo is not None:
        usuario = usuario_fijo
    else:
        id_persona = input("ID del usuario que pide el prestamo (ej. U1): ").strip().upper()
        usuario = biblio.usuarios.get(id_persona)
        if usuario is None:
            print("No existe un usuario con ese ID.")
            return

    isbn = input("ISBN del libro: ").strip()
    try:
        prestamo = biblio.registrar_prestamo(usuario, isbn)
        print(f"Prestamo registrado: {prestamo}")
    except ValueError as error:
        print(f"No se pudo registrar el prestamo: {error}")


def registrar_devolucion_interactivo(biblio: Biblioteca):
    print("\n-- Registrar devolucion --")
    id_persona = input("ID del estudiante (ej. U1): ").strip().upper()
    isbn = input("ISBN del libro que devuelve: ").strip()
    prestamo = biblio.buscar_prestamo_activo(id_persona, isbn)
    if prestamo is None:
        print("Ese estudiante no tiene prestado ese libro.")
        return
    biblio.registrar_devolucion(prestamo.id_prestamo)
    print(f"Devolucion registrada: {prestamo}")
    if prestamo.monto_multa() > 0:
        print(f"Devolvio con atraso: multa de S/ {prestamo.monto_multa():.2f}.")


def ver_mis_prestamos(biblio: Biblioteca, usuario):
    print("\n-- Mis prestamos --")
    prestamos = biblio.prestamos_activos_de(usuario)
    if not prestamos:
        print("No tienes prestamos activos.")
    for prestamo in prestamos:
        aviso = " (VENCIDO)" if prestamo.esta_vencido() else ""
        print(f" - {prestamo.ejemplar.libro.titulo}: devolver hasta el "
              f"{prestamo.fecha_limite.strftime('%d/%m/%Y')}{aviso}")
    total = biblio.total_multas_de(usuario)
    if total > 0:
        print(f"\nTienes multas pendientes por S/ {total:.2f}. Paga en el mostrador para volver a pedir libros.")
    else:
        print("\nNo tienes multas pendientes.")


def cobrar_multas_interactivo(biblio: Biblioteca):
    print("\n-- Multas pendientes --")
    deudores = biblio.deudores()
    if not deudores:
        print("No hay multas pendientes.")
        return
    for usuario, monto in deudores:
        print(f" - {usuario.id_persona} {usuario.nombre}: S/ {monto:.2f}")
    id_persona = input("\nID del estudiante que paga (Enter para salir): ").strip().upper()
    if not id_persona:
        return
    usuario = biblio.usuarios.get(id_persona)
    if usuario is None:
        print("No existe un usuario con ese ID.")
        return
    try:
        monto = biblio.pagar_multas(usuario)
    except ValueError as error:
        print(f"No se pudo cobrar: {error}")
        return
    print(f"Pago registrado: S/ {monto:.2f} de {usuario.nombre}.")


async def chatear(agente):
    from google.adk.runners import InMemoryRunner
    from google.genai import types

    ejecutor = InMemoryRunner(agent=agente, app_name="lectocampus")
    sesion = await ejecutor.session_service.create_session(app_name="lectocampus", user_id="consola")

    while True:
        texto = input("\nTu: ").strip()
        if not texto:
            continue
        if texto.lower() in ("salir", "0"):
            break
        mensaje = types.Content(role="user", parts=[types.Part(text=texto)])
        respuesta = ""
        try:
            async for evento in ejecutor.run_async(user_id="consola", session_id=sesion.id,
                                                   new_message=mensaje):
                for llamada in evento.get_function_calls():
                    print(f"   [usando la herramienta {llamada.name}]")
                if evento.is_final_response() and evento.content:
                    partes = evento.content.parts or []
                    texto_final = " ".join(p.text for p in partes
                                           if p.text and not getattr(p, "thought", False))
                    if texto_final:
                        respuesta = texto_final
        except Exception as error:
            print(f"Asistente: no pude responder ({type(error).__name__}). Revisa tu conexion y tu clave.")
            continue
        print(f"Asistente: {respuesta or 'No tengo una respuesta para eso.'}")


def conversar_con_asistente(biblio: Biblioteca, usuario=None):
    print("\n-- Asistente LectoCampus (IA) --")
    try:
        from agente import crear_agente
        agente = crear_agente(usuario)
    except (ImportError, ValueError) as error:
        print(f"El asistente no esta disponible: {error}")
        pausa()
        return

    print("Escribe tu pregunta. Escribe 'salir' para volver al menu.")
    biblio.guardar_todo()
    asyncio.run(chatear(agente))
    biblio.recargar()


def iniciar_sesion(biblio: Biblioteca):
    print("\n=== LectoCampus ===")
    print("1. Ingresar como Bibliotecario")
    print("2. Ingresar como Usuario")
    print("0. Salir")
    opcion = input("Elige una opcion: ").strip()

    if opcion == "1":
        id_persona = input("ID de bibliotecario (ej. B1): ").strip().upper()
        bibliotecario = biblio.bibliotecarios.get(id_persona)
        if bibliotecario is None:
            print("No existe ese bibliotecario.")
            return True
        menu_bibliotecario(biblio, bibliotecario)
        return True

    if opcion == "2":
        id_persona = input("ID de usuario (ej. U1): ").strip().upper()
        usuario = biblio.usuarios.get(id_persona)
        if usuario is None:
            print("No existe ese usuario.")
            return True
        menu_usuario(biblio, usuario)
        return True

    if opcion == "0":
        return False

    print("Opcion no valida.")
    return True


def main():
    biblio = Biblioteca()
    biblio.cargar_todo()

    if biblio.nuevos_matriculados:
        print(f"Se cargaron {biblio.nuevos_matriculados} estudiantes nuevos desde matriculados.csv")

    continuar = True
    while continuar:
        continuar = iniciar_sesion(biblio)

    biblio.guardar_todo()
    print("Datos guardados. Hasta pronto.")


if __name__ == "__main__":
    main()
