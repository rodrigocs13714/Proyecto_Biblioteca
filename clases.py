from datetime import date, datetime, timedelta


MULTA_FIJA = 6.0


def hoy():
    try:
        from zoneinfo import ZoneInfo
        return datetime.now(ZoneInfo("America/Lima")).date()
    except Exception:
        return date.today()


class Persona():
    def __init__(self, id_persona, nombre, documento_identidad, correo, telefono=""):
        self.id_persona = id_persona
        self.nombre = nombre
        self.documento_identidad = documento_identidad
        self.correo = correo
        self.telefono = telefono

    def mostrar_menu(self):
        raise NotImplementedError


class Usuario(Persona):
    def __init__(self, id_persona, nombre, documento_identidad, correo,
                 codigo_estudiante, limite_prestamos=3, telefono=""):
        super().__init__(id_persona, nombre, documento_identidad, correo, telefono)
        self.codigo_estudiante = codigo_estudiante
        self.limite_prestamos = limite_prestamos

    def mostrar_menu(self):
        return (
            "\n--- MENU USUARIO ---\n"
            "1. Ver libros disponibles\n"
            "2. Solicitar prestamo\n"
            "3. Ver mis prestamos y multas\n"
            "4. Preguntar al asistente (IA)\n"
            "0. Volver"
        )

    def __str__(self):
        return f"{self.codigo_estudiante} - {self.nombre}"


class Bibliotecario(Persona):
    def __init__(self, id_persona, nombre, documento_identidad, correo,
                 turno="Mañana", telefono=""):
        super().__init__(id_persona, nombre, documento_identidad, correo, telefono)
        self.turno = turno

    def mostrar_menu(self):
        return (
            "\n--- MENU BIBLIOTECARIO ---\n"
            "1. Registrar nuevo libro\n"
            "2. Registrar prestamo\n"
            "3. Registrar devolucion\n"
            "4. Ver libros disponibles\n"
            "5. Preguntar al asistente (IA)\n"
            "6. Ver y cobrar multas\n"
            "0. Volver"
        )

    def __str__(self):
        return f"{self.nombre} (Bibliotecario, turno {self.turno})"


class Autor:
    def __init__(self, id_autor, nombre, nacionalidad=""):
        self.id_autor = id_autor
        self.nombre = nombre
        self.nacionalidad = nacionalidad

    def __str__(self):
        return self.nombre


class Categoria:
    def __init__(self, id_categoria, nombre, plazo_dias_prestamo=7):
        self.id_categoria = id_categoria
        self.nombre = nombre
        self.plazo_dias_prestamo = plazo_dias_prestamo

    def __str__(self):
        return f"{self.nombre} (plazo: {self.plazo_dias_prestamo} dias)"


class Libro:
    def __init__(self, isbn, titulo, anio_publicacion, autor: Autor, categoria: Categoria):
        self.isbn = isbn
        self.titulo = titulo
        self.anio_publicacion = anio_publicacion
        self.autor = autor
        self.categoria = categoria
        self.ejemplares = []

    def consultar_disponibilidad(self) -> int:
        return sum(1 for e in self.ejemplares if e.estado == "Disponible")

    def __str__(self):
        disponibles = self.consultar_disponibilidad()
        return (f"[{self.isbn}] {self.titulo} - {self.autor} "
                f"({self.categoria.nombre}) - {disponibles}/{len(self.ejemplares)} disponibles")


class Ejemplar:
    def __init__(self, codigo_ejemplar, libro: Libro, ubicacion="Estante general",
                 estado="Disponible"):
        self.codigo_ejemplar = codigo_ejemplar
        self.libro = libro
        self.ubicacion = ubicacion
        self.estado = estado
        libro.ejemplares.append(self)

    def actualizar_estado(self, nuevo_estado):
        self.estado = nuevo_estado

    def __str__(self):
        return f"{self.codigo_ejemplar} ({self.estado})"


class Prestamo:
    def __init__(self, id_prestamo, usuario: Usuario, ejemplar: Ejemplar,
                 fecha_inicio: date = None):
        self.id_prestamo = id_prestamo
        self.usuario = usuario
        self.ejemplar = ejemplar
        self.fecha_inicio = fecha_inicio or hoy()
        self.fecha_limite = self.calcular_fecha_limite()
        self.fecha_devolucion = None
        self.estado = "Activo"
        self.multa_pagada = False

    def calcular_fecha_limite(self) -> date:
        plazo = self.ejemplar.libro.categoria.plazo_dias_prestamo
        return self.fecha_inicio + timedelta(days=plazo)

    def esta_vencido(self) -> bool:
        if self.estado == "Devuelto":
            return False
        return hoy() > self.fecha_limite

    def registrar_devolucion(self):
        self.fecha_devolucion = hoy()
        self.estado = "Devuelto"
        self.ejemplar.actualizar_estado("Disponible")

    def dias_de_atraso(self) -> int:
        fin = self.fecha_devolucion or hoy()
        return max(0, (fin - self.fecha_limite).days)

    def tiene_multa(self) -> bool:
        return self.dias_de_atraso() > 0

    def monto_multa(self) -> float:
        if self.tiene_multa() and not self.multa_pagada:
            return MULTA_FIJA
        return 0.0

    def pagar_multa(self):
        self.multa_pagada = True

    def __str__(self):
        return (f"Prestamo {self.id_prestamo}: {self.ejemplar.libro.titulo} "
                f"-> {self.usuario.nombre} (limite: {self.fecha_limite}, estado: {self.estado})")
