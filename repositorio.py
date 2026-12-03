import csv
import os
import unicodedata
from datetime import date

from clases import Autor, Categoria, Libro, Ejemplar, Usuario, Bibliotecario, Prestamo

DATA_DIR = os.getenv("DATA_DIR") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")

ARCHIVOS = {
    "autores": "autores.csv",
    "categorias": "categorias.csv",
    "libros": "libros.csv",
    "ejemplares": "ejemplares.csv",
    "usuarios": "usuarios.csv",
    "bibliotecarios": "bibliotecarios.csv",
    "prestamos": "prestamos.csv",
}


def _ruta(nombre_archivo):
    return os.path.join(DATA_DIR, nombre_archivo)


def normalizar(texto):
    sin_tildes = unicodedata.normalize("NFD", str(texto)).encode("ascii", "ignore").decode()
    return sin_tildes.lower().strip()


def _parsear_fecha(texto):
    if not texto:
        return None
    return date.fromisoformat(texto)


class Biblioteca:
    def __init__(self):
        self.autores = {}
        self.categorias = {}
        self.libros = {}
        self.ejemplares = {}
        self.usuarios = {}
        self.bibliotecarios = {}
        self.prestamos = {}
        self._contador_prestamo = 0
        self.nuevos_matriculados = 0


    @staticmethod
    def _siguiente_id(prefijo, diccionario):
        numeros = [int(k[len(prefijo):]) for k in diccionario
                   if k.startswith(prefijo) and k[len(prefijo):].isdigit()]
        return f"{prefijo}{max(numeros, default=0) + 1}"

    def buscar_autor(self, nombre):
        nombre = nombre.strip().lower()
        return next((a for a in self.autores.values()
                     if a.nombre.lower() == nombre), None)

    def registrar_autor(self, nombre, nacionalidad=""):
        id_autor = self._siguiente_id("A", self.autores)
        self.autores[id_autor] = Autor(id_autor, nombre, nacionalidad)
        return self.autores[id_autor]

    def buscar_categoria(self, nombre):
        nombre = nombre.strip().lower()
        return next((c for c in self.categorias.values()
                     if c.nombre.lower() == nombre), None)

    def registrar_categoria(self, nombre, plazo_dias_prestamo=7):
        id_categoria = self._siguiente_id("C", self.categorias)
        self.categorias[id_categoria] = Categoria(id_categoria, nombre,
                                                  plazo_dias_prestamo)
        return self.categorias[id_categoria]

    def registrar_libro(self, isbn, titulo, anio_publicacion, autor: Autor, categoria: Categoria,
                         cantidad_ejemplares=1, ubicacion="Estante general"):
        if isbn in self.libros:
            raise ValueError(f"Ya existe un libro con ISBN {isbn}")
        libro = Libro(isbn, titulo, anio_publicacion, autor, categoria)
        self.libros[isbn] = libro
        for i in range(1, cantidad_ejemplares + 1):
            codigo = f"{isbn}-{i:02d}"
            self.registrar_ejemplar(codigo, libro, ubicacion)
        return libro

    def registrar_ejemplar(self, codigo_ejemplar, libro: Libro, ubicacion="Estante general"):
        ejemplar = Ejemplar(codigo_ejemplar, libro, ubicacion)
        self.ejemplares[codigo_ejemplar] = ejemplar
        return ejemplar


    def registrar_usuario(self, id_persona, nombre, documento_identidad, correo,
                           codigo_estudiante, limite_prestamos=3, telefono=""):
        if id_persona in self.usuarios:
            raise ValueError(f"Ya existe un usuario con id {id_persona}")
        usuario = Usuario(id_persona, nombre, documento_identidad, correo,
                           codigo_estudiante, limite_prestamos, telefono)
        self.usuarios[id_persona] = usuario
        return usuario

    def cargar_estudiantes_desde_csv(self, ruta_archivo):
        if not os.path.exists(ruta_archivo):
            raise ValueError(f"No se encontro el archivo {ruta_archivo}")

        cargados, omitidos = 0, 0
        with open(ruta_archivo, newline="", encoding="utf-8-sig") as f:
            for fila in csv.DictReader(f):
                id_persona = (fila.get("id_persona") or "").strip()
                if not id_persona or id_persona in self.usuarios:
                    omitidos += 1
                    continue
                self.registrar_usuario(
                    id_persona, fila["nombre"].strip(), fila["documento_identidad"].strip(),
                    fila["correo"].strip(), fila["codigo_estudiante"].strip(),
                    int(fila.get("limite_prestamos") or 3), (fila.get("telefono") or "").strip())
                cargados += 1
        return cargados, omitidos

    def cargar_matriculados(self):
        ruta = _ruta("matriculados.csv")
        if not os.path.exists(ruta):
            return 0
        cargados, _ = self.cargar_estudiantes_desde_csv(ruta)
        return cargados

    def registrar_bibliotecario(self, id_persona, nombre, documento_identidad, correo,
                                 turno="Mañana", telefono=""):
        if id_persona in self.bibliotecarios:
            raise ValueError(f"Ya existe un bibliotecario con id {id_persona}")
        bibliotecario = Bibliotecario(id_persona, nombre, documento_identidad, correo, turno, telefono)
        self.bibliotecarios[id_persona] = bibliotecario
        return bibliotecario


    def listar_libros(self):
        return sorted(self.libros.values(), key=lambda libro: libro.titulo.lower())

    def buscar_libros(self, texto):
        palabras = normalizar(texto).split()
        encontrados = []
        for libro in self.listar_libros():
            datos = normalizar(f"{libro.titulo} {libro.autor.nombre} {libro.categoria.nombre}")
            if all(palabra in datos for palabra in palabras):
                encontrados.append(libro)
        return encontrados

    def buscar_usuarios(self, texto):
        buscado = normalizar(texto)
        return [u for u in self.usuarios.values()
                if buscado in normalizar(u.nombre)
                or buscado in (u.id_persona.lower(), u.codigo_estudiante.lower())]

    def prestamos_vencidos(self):
        return [p for p in self.prestamos.values() if p.esta_vencido()]


    def prestamos_activos_de(self, usuario: Usuario):
        return [p for p in self.prestamos.values()
                if p.usuario.id_persona == usuario.id_persona and p.estado == "Activo"]

    def multas_pendientes_de(self, usuario: Usuario):
        return [p for p in self.prestamos.values()
                if p.usuario.id_persona == usuario.id_persona and p.monto_multa() > 0]

    def total_multas_de(self, usuario: Usuario) -> float:
        return sum(p.monto_multa() for p in self.multas_pendientes_de(usuario))

    def deudores(self):
        totales = {}
        for p in self.prestamos.values():
            if p.monto_multa() > 0:
                totales[p.usuario.id_persona] = totales.get(p.usuario.id_persona, 0.0) + p.monto_multa()
        lista = [(self.usuarios[i], monto) for i, monto in totales.items()]
        return sorted(lista, key=lambda par: (-par[1], par[0].nombre))

    def pagar_multas(self, usuario: Usuario) -> float:
        pendientes = self.multas_pendientes_de(usuario)
        if not pendientes:
            raise ValueError(f"{usuario.nombre} no tiene multas pendientes.")
        total = sum(p.monto_multa() for p in pendientes)
        for p in pendientes:
            p.pagar_multa()
        return total

    def registrar_prestamo(self, usuario: Usuario, isbn):
        libro = self.libros.get(isbn)
        if libro is None:
            raise ValueError(f"No existe un libro con ISBN {isbn}")

        multa = self.total_multas_de(usuario)
        if multa > 0:
            raise ValueError(
                f"{usuario.nombre} tiene multas pendientes por S/ {multa:.2f}. "
                f"Debe pagarlas antes de pedir otro libro."
            )

        if len(self.prestamos_activos_de(usuario)) >= usuario.limite_prestamos:
            raise ValueError(
                f"{usuario.nombre} ya tiene {usuario.limite_prestamos} prestamos activos "
                f"(su limite)."
            )

        ejemplar_libre = next((e for e in libro.ejemplares if e.estado == "Disponible"), None)
        if ejemplar_libre is None:
            raise ValueError(f"No hay ejemplares disponibles de '{libro.titulo}'")

        self._contador_prestamo += 1
        id_prestamo = self._contador_prestamo
        prestamo = Prestamo(id_prestamo, usuario, ejemplar_libre)
        ejemplar_libre.actualizar_estado("Prestado")
        self.prestamos[id_prestamo] = prestamo
        return prestamo


    def buscar_prestamo_activo(self, id_persona, isbn):
        return next((p for p in self.prestamos.values()
                     if p.usuario.id_persona == id_persona
                     and p.ejemplar.libro.isbn == isbn
                     and p.estado == "Activo"), None)

    def registrar_devolucion(self, id_prestamo):
        prestamo = self.prestamos.get(id_prestamo)
        if prestamo is None:
            raise ValueError(f"No existe el prestamo {id_prestamo}")
        if prestamo.estado == "Devuelto":
            raise ValueError(f"El prestamo {id_prestamo} ya fue devuelto")

        prestamo.registrar_devolucion()
        return prestamo


    def cargar_todo(self):
        os.makedirs(DATA_DIR, exist_ok=True)

        self._cargar_autores()
        self._cargar_categorias()
        self._cargar_libros()
        self._cargar_ejemplares()
        self._cargar_usuarios()
        self.nuevos_matriculados = self.cargar_matriculados()
        self._cargar_bibliotecarios()
        self._cargar_prestamos()


        if not self.bibliotecarios:
            self.registrar_bibliotecario("B1", "Bibliotecario Principal", "00000000",
                                          "biblioteca@lectocampus.edu.pe", "Mañana")

    def recargar(self):
        self.__init__()
        self.cargar_todo()

    def _leer_csv(self, clave):
        ruta = _ruta(ARCHIVOS[clave])
        if not os.path.exists(ruta):
            return []
        with open(ruta, newline="", encoding="utf-8-sig") as f:
            return list(csv.DictReader(f))

    def _cargar_autores(self):
        for fila in self._leer_csv("autores"):
            self.autores[fila["id_autor"]] = Autor(
                fila["id_autor"], fila["nombre"], fila.get("nacionalidad", ""))

    def _cargar_categorias(self):
        for fila in self._leer_csv("categorias"):
            self.categorias[fila["id_categoria"]] = Categoria(
                fila["id_categoria"], fila["nombre"], int(fila.get("plazo_dias_prestamo", 7)))

    def _cargar_libros(self):
        for fila in self._leer_csv("libros"):
            autor = self.autores.get(fila["id_autor"])
            categoria = self.categorias.get(fila["id_categoria"])
            if autor is None or categoria is None:
                continue
            self.libros[fila["isbn"]] = Libro(
                fila["isbn"], fila["titulo"], int(fila["anio_publicacion"]), autor, categoria)

    def _cargar_ejemplares(self):
        for fila in self._leer_csv("ejemplares"):
            libro = self.libros.get(fila["isbn"])
            if libro is None:
                continue
            ejemplar = Ejemplar(fila["codigo_ejemplar"], libro, fila.get("ubicacion", ""),
                                 fila.get("estado", "Disponible"))
            self.ejemplares[fila["codigo_ejemplar"]] = ejemplar

    def _cargar_usuarios(self):
        for fila in self._leer_csv("usuarios"):
            self.usuarios[fila["id_persona"]] = Usuario(
                fila["id_persona"], fila["nombre"], fila["documento_identidad"], fila["correo"],
                fila["codigo_estudiante"], int(fila.get("limite_prestamos", 3)),
                fila.get("telefono", ""))

    def _cargar_bibliotecarios(self):
        for fila in self._leer_csv("bibliotecarios"):
            self.bibliotecarios[fila["id_persona"]] = Bibliotecario(
                fila["id_persona"], fila["nombre"], fila["documento_identidad"], fila["correo"],
                fila.get("turno", "Mañana"), fila.get("telefono", ""))

    def _cargar_prestamos(self):
        maximo_id = 0
        for fila in self._leer_csv("prestamos"):
            usuario = self.usuarios.get(fila["id_persona"])
            ejemplar = self.ejemplares.get(fila["codigo_ejemplar"])
            if usuario is None or ejemplar is None:
                continue
            id_prestamo = int(fila["id_prestamo"])
            prestamo = Prestamo(id_prestamo, usuario, ejemplar,
                                 _parsear_fecha(fila["fecha_inicio"]))
            prestamo.fecha_limite = _parsear_fecha(fila["fecha_limite"])
            prestamo.fecha_devolucion = _parsear_fecha(fila.get("fecha_devolucion"))
            prestamo.estado = fila.get("estado", "Activo")
            prestamo.multa_pagada = (fila.get("multa_pagada") or "").strip().lower() in ("si", "sí", "1", "true")
            self.prestamos[id_prestamo] = prestamo
            maximo_id = max(maximo_id, id_prestamo)
        self._contador_prestamo = maximo_id


    def guardar_todo(self):
        os.makedirs(DATA_DIR, exist_ok=True)

        self._escribir_csv("autores", ["id_autor", "nombre", "nacionalidad"],
                            [(a.id_autor, a.nombre, a.nacionalidad) for a in self.autores.values()])

        self._escribir_csv("categorias", ["id_categoria", "nombre", "plazo_dias_prestamo"],
                            [(c.id_categoria, c.nombre, c.plazo_dias_prestamo)
                             for c in self.categorias.values()])

        self._escribir_csv("libros", ["isbn", "titulo", "anio_publicacion", "id_autor", "id_categoria"],
                            [(l.isbn, l.titulo, l.anio_publicacion, l.autor.id_autor, l.categoria.id_categoria)
                             for l in self.libros.values()])

        self._escribir_csv("ejemplares", ["codigo_ejemplar", "isbn", "ubicacion", "estado"],
                            [(e.codigo_ejemplar, e.libro.isbn, e.ubicacion, e.estado)
                             for e in self.ejemplares.values()])

        self._escribir_csv(
            "usuarios",
            ["id_persona", "nombre", "documento_identidad", "correo", "telefono",
             "codigo_estudiante", "limite_prestamos"],
            [(u.id_persona, u.nombre, u.documento_identidad, u.correo, u.telefono,
              u.codigo_estudiante, u.limite_prestamos) for u in self.usuarios.values()])

        self._escribir_csv(
            "bibliotecarios",
            ["id_persona", "nombre", "documento_identidad", "correo", "telefono", "turno"],
            [(b.id_persona, b.nombre, b.documento_identidad, b.correo, b.telefono, b.turno)
             for b in self.bibliotecarios.values()])

        self._escribir_csv(
            "prestamos",
            ["id_prestamo", "id_persona", "codigo_ejemplar", "fecha_inicio", "fecha_limite",
             "fecha_devolucion", "estado", "multa_pagada"],
            [(p.id_prestamo, p.usuario.id_persona, p.ejemplar.codigo_ejemplar,
              p.fecha_inicio.isoformat(), p.fecha_limite.isoformat(),
              p.fecha_devolucion.isoformat() if p.fecha_devolucion else "", p.estado,
              "Si" if p.multa_pagada else "No")
             for p in self.prestamos.values()])

    def _escribir_csv(self, clave, encabezados, filas):
        ruta = _ruta(ARCHIVOS[clave])
        temporal = ruta + ".tmp"
        with open(temporal, "w", newline="", encoding="utf-8") as f:
            escritor = csv.writer(f)
            escritor.writerow(encabezados)
            escritor.writerows(filas)
        os.replace(temporal, ruta)
