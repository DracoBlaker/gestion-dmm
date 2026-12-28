"""Sistema de gestión de personas, cursos y actividades para oficinas municipales.

Es general: un «proyecto» es el conjunto de herramientas de un curso o trabajo, y cada uno elige
las suyas y sus requisitos. En el código y en la base se llama «programa», su nombre hasta la 0.7.0. El Centro de Computación y el CECMERT traen los suyos ya
puestos porque tienen años de registros; no son la regla para los demás.

Las carpetas siguen las capas del diseño aprobado. Cada una solo usa las de abajo:

  pantallas   lo que se ve y se escribe
  tareas      acciones completas, como «emitir una planilla»
  reglas      normas y cálculos; no conocen ni la pantalla ni la base
  datos       lectura y escritura en la base SQLite
  documentos  llenado de Word y Excel, y conversión a PDF
"""

# También está en «empaquetado» (instalador y lanzador) y en la carpeta de datos (rutas.py).
NOMBRE = "Gestión DMM"
VERSION = "0.17.0"
ENTREGA = "Calendario y asistencia"
