"""Explicaciones del sistema, todas en un solo lugar para corregirlas con facilidad.

EXPLICACIONES son las de cada pantalla: los tres primeros puntos aparecen la primera vez que una
persona la abre, así que ahí va lo más importante. Todos se pueden consultar con «¿Cómo funciona?». DATOS son las del «?» que está junto a un campo.
"""

SELECCION = ("Para marcar a una persona, haga clic en su casilla o doble clic en su fila. Para marcar a varias, arrastre el "
             "ratón sobre ellas, o marque la primera y luego, con la tecla Shift presionada, haga clic en la última.")
DERECHO = "Con el botón derecho del ratón sobre una fila aparecen las opciones para editarla."
RUEDA = ("Para mover una lista con la rueda del ratón, haga clic en ella primero. Mientras el ratón siga sobre ella, la pantalla "
         "no se mueve. Sin ese clic, la rueda mueve toda la pantalla.")
ORDENAR = ("Un clic en el título de una columna ordena la lista por ella; otro clic la invierte y un tercero la deja como estaba. "
           "Arrastre la orilla del título para cambiar el ancho: se recuerda la próxima vez.")

EXPLICACIONES = {
    "programas": (
        "Un proyecto reúne los grupos, las planillas y los informes de un curso o de cualquier otro trabajo que se hace durante el año.",
        "Cada proyecto usa solo las herramientas que necesita. Se eligen al crearlo y se pueden cambiar después.",
        "Aquí y en el menú de la izquierda aparecen los proyectos que se usan en este equipo. En «Ajustes» se elige cuáles; ocultar uno no borra sus datos.",
        DERECHO,
    ),
    "personas": (
        "Cada persona se registra una sola vez, aunque participe en varios proyectos o grupos.",
        "Antes de registrar a alguien, escriba su nombre o su número de documento en el buscador para comprobar que no exista.",
        "Un doble clic en una fila abre su ficha. Al marcar casillas aparecen los botones para unir, anular o imprimir la ficha de "
        "inscripción de esas personas. Siempre están también en «Más».",
        "«Filtros» reduce la lista por edad, sexo y otros datos. Puede marcar varias opciones en cada uno; la ✕ de un botón quita ese filtro.",
        "La ficha puede ser sencilla, con lo básico, o detallada. La detallada tiene todo lo que pide la ficha de inscripción.",
        "Cuando hay fichas parecidas, un aviso sobre la lista permite revisarlas. Se unen, se indica que son personas distintas o se dejan para después.",
        "«Importar personas», en «Más», registra o actualiza a varias a la vez, con sus cursos de otros años. Se trae un Excel, se pega o se escribe en la tabla, y se compara con las fichas que ya existen antes de guardar.",
        "Para marcar a varias seguidas, arrastre el ratón sobre ellas o use Shift. Lo marcado se conserva al buscar a otra persona.",
        "«Exportar» reúne todas las formas: la lista en Excel o en PDF, los teléfonos en una tabla y los contactos para el teléfono, que sirven para un grupo de WhatsApp.",
        "Dentro de una ficha, «Anterior» y «Siguiente» siguen el orden de esta lista.",
        ORDENAR,
        DERECHO, RUEDA,
    ),
    "grupos": (
        "Un grupo es un horario del proyecto, con su lugar, sus fechas y las personas inscritas.",
        "La primera tabla contiene los grupos del año. Al elegir uno, abajo aparecen sus personas.",
        "Una persona puede estar en varios grupos a la vez. En ese caso, la columna «También está en» indica cuáles.",
        "Al marcar personas aparecen los botones para cambiarlas de grupo, quitarlas o imprimir su ficha de inscripción.",
        "La barra de «Inscritos» muestra qué tan lleno está cada grupo. Ponga el ratón encima, o haga clic en la fila, para ver la cantidad.",
        "«Duplicar grupo» crea otro con los mismos datos y sin personas, para cambiarle solo lo distinto.",
        SELECCION, ORDENAR, DERECHO, RUEDA,
    ),
    "asistencia": (
        "Aquí se registra quién asistió a cada sesión de un grupo. Las sesiones salen solas del día y las fechas del grupo.",
        "Elija la sesión y presione «Asistieron todos». Después haga clic en la casilla de quien no llegó. Cada clic cambia la marca: X, asistió; A, faltó; P, permiso; y en blanco.",
        "También puede usar el teclado: las flechas para moverse, las letras X, A y P para marcar, y Suprimir para borrar.",
        "Todo se guarda de inmediato. Una marca se puede corregir cualquier otro día, y la planilla del mes se puede crear de nuevo con la corrección.",
        "Si un día no se trabajó, use «No hubo sesión» y escriba el motivo. Los feriados solo se señalan: si hubo sesión, se registra igual.",
        "«Agregar sesión» registra una reposición o una sesión en otra fecha. En «Tema y documentos» se anota lo que se vio y se enlazan los archivos que se usaron.",
        "El informe cuenta lo que ocurrió: los grupos con asistencia en el período y las personas que llegaron al menos una vez.",
    ),
    "planilla": (
        "Esta pantalla crea la planilla mensual de asistencia en Excel, con el encabezado y los nombres ya escritos.",
        "La planilla se puede crear en cualquier momento: al inicio del mes sale en blanco para firmar, y después, con la X de la asistencia ya registrada.",
        "Elija el mes y marque uno o varios grupos. Con varios, al presionar «Crear planillas» se elige un solo documento o un archivo por grupo.",
        "En una hoja caben hasta 35 personas. Mientras menos sean, más altas salen las líneas para firmar. Si hay más, siguen en otra hoja unida a la primera.",
        "El puesto que escriba junto a cada nombre sale debajo de su firma. Se recuerda para la próxima vez.",
        "Los archivos quedan en la lista de abajo, también los PDF. Desde ahí se abren, se imprimen o se convierten a PDF.",
    ),
    "informe": (
        "Esta pantalla llena la plantilla de Word del informe mensual con lo que ya está registrado y con lo que usted escriba.",
        "Se entrega un informe por cada SNIP. Arriba se elige cuál, y en «Editar informe» se indica qué proyectos van en él.",
        "Las actividades del mes entran solas, las de sus proyectos y las sueltas de la oficina, con su descripción, lugar, fecha, personas, fotos y planillas firmadas. Desmarque las que no deban aparecer.",
        "Las cantidades son de lo que ocurrió. Si un grupo tiene su asistencia registrada, se cuentan solo las personas que llegaron al menos una vez.",
        "«Informe de otro período» reúne varios meses en un documento: un bimestre, un trimestre, un semestre o las fechas que elija.",
        "Lo escrito se guarda para cada mes, aunque todavía no cree el informe. Puede continuar otro día.",
        "«Textos frecuentes», debajo de cada dato, ofrece lo escrito en otros meses y lo que usted guarde, para no redactarlo otra vez.",
        "«Llenar lo vacío con lo de…» usa lo del último mes en que se trabajó, sin tocar lo ya escrito. Después solo se corrige.",
        "Debajo de cada persona que firma se puede escribir su puesto. Se recuerda para los meses siguientes.",
        "Al terminar, «Crear informe» genera el documento de Word. Los cambios que después haga en Word no regresan "
        "a esta pantalla.",
    ),
    "direccion": (
        "Aquí se ven juntos los informes mensuales de todas las oficinas: cuáles ya se crearon, con qué proyectos y con cuántas actividades y personas.",
        "«Abrir el informe» lleva a su pantalla, donde se completa y se crea. Se puede hacer cualquier día, no solo al terminar el mes.",
        "La lista se imprime o se exporta como se ve. Esta pantalla aparece en el menú al ver todas las oficinas.",
        DERECHO,
    ),
    "actividades": (
        "Una actividad es algo que no se repite cada semana: un taller, una jornada, una inauguración o una entrega.",
        "Si ya se realizó, se pide su nombre, qué se hizo y cuántas personas llegaron. La fecha, el lugar, las fotos y lo demás se pueden completar otro día.",
        "La columna «Por completar» indica qué le falta para los informes. Dentro de la actividad, junto a cada dato que falta "
        "se puede marcar que no consta.",
        "Si pasa a otra pantalla sin guardar, lo escrito espera en la actividad. Un punto en el menú lo recuerda. Si se va la luz, Inicio "
        "ofrece recuperarlo.",
        "«Planificar» registra lo que se hará más adelante: una actividad o un proyecto por iniciar. Solo pide el nombre. Se ve en el calendario y no entra en los informes "
        "hasta que se marque como realizado.",
        "Al seleccionar una actividad se ve lo que tiene: sus datos, fotos y planillas.",
        "«Filtros» abre las opciones para reducir la lista. Los que estén en uso se ven siempre al lado, y con su ✕ se quitan.",
        "«Tipo de vista» cambia entre la tabla, las tarjetas y el calendario. «Tarjetas con foto» muestra la misma lista con su primera foto. La orilla verde indica que está completa y la amarilla, que algo falta.",
        "En el calendario puede elegir varios días: haga clic en uno y arrastre, o use Ctrl y clic para días sueltos. Después presione «Planificar una actividad» o «Planificar un proyecto».",
        "Los feriados aparecen señalados para que los tome en cuenta, pero no impiden planificar. En «Feriados y días especiales» se quitan o se agregan los propios de su trabajo.",
        "«Planificación semanal o mensual» crea el documento en Word o PDF con lo que ya está planificado.",
        "«Duplicar», en «Más», copia el nombre, la descripción y el público, y pide la fecha nueva.",
        ORDENAR, DERECHO,
    ),
    "trabajo": (
        "«Agregar documentos» copia aquí archivos de otra carpeta, de una memoria o de una descarga. El original se queda donde estaba.",
        "También aparece solo lo que ponga en la carpeta «Documentos de trabajo», que está en Documentos, dentro de «Gestión DMM». Puede usar las subcarpetas que quiera.",
        "Los archivos se quedan en su carpeta. «Clasificar» indica de qué tipo y de qué proyecto es cada uno, y puede moverlo a otra carpeta. "
        "Con las casillas se clasifican varios a la vez.",
        "Un archivo se guarda una sola vez, aunque sirva para varias actividades, proyectos o personas. La columna «Se usa en» dice cuáles son. "
        "Si agrega uno que ya estaba, el sistema lo reconoce y usa el mismo.",
        "En «Más» están las opciones para cambiarle el nombre, ponerle etiquetas, mostrarlo en su carpeta y ver su historial.",
        "«Solicitar eliminación» no borra el archivo: lo deja marcado «En proceso de eliminación», con el motivo y la fecha. Se puede cancelar en cualquier momento.",
        "De una planilla en foto o en PDF, «Copiar los nombres» muestra la hoja a un lado para buscar o registrar a cada persona. Si es un Excel, abre «Importar personas».",
        "Con los nombres copiados, «Inscribir en un grupo» o «Agregar a una actividad» los lleva todos de una vez. También puede hacerlo otro día.",
        "Si mueve un archivo o le cambia el nombre desde Windows, el sistema lo reconoce y conserva su clasificación.",
        "El respaldo del sistema guarda la clasificación, pero no los archivos de esta carpeta. Los que agrega a una actividad sí se copian y se respaldan.",
        ORDENAR, DERECHO,
    ),
    "resumen": (
        "Este es un resumen de lo registrado en el proyecto durante un año. Se actualiza solo. Arriba se elige otro año o todos juntos.",
        "En el calendario, un clic en el número de un día permite planificar algo para esa fecha, y un clic en una actividad la abre.",
        "Un proyecto puede durar los años que haga falta: sus grupos, planillas, informes y actividades se separan por año y no se "
        "mezclan. Un grupo que empieza en un año y termina en otro aparece en los dos.",
        "Una actividad que dura más de un mes entra en el informe de cada mes que abarca, aunque pase de un año a otro.",
        "«Lugares libres» suma los espacios disponibles de los grupos que tienen un cupo máximo.",
    ),
    "respaldos": (
        "Un respaldo es una copia de todos los datos, las fotos y los documentos del sistema.",
        "Al cerrar el sistema se hace uno en este equipo. Si el equipo se daña, esa copia también se perdería.",
        "Por eso conviene guardar otro en una memoria USB, en otra carpeta o en la nube personal. En «Programar respaldos y avisos» elija cada cuánto.",
        "La copia automática en una carpeta se hace con el sistema abierto. Se conservan las 10 más recientes de esa carpeta.",
        "Los demás respaldos son archivos nuevos, con su fecha y su hora. Ninguno reemplaza al anterior. El historial los muestra todos.",
    ),
    "ajustes": (
        "«Apariencia» tiene los colores, la letra, el logotipo y los atajos del teclado. Todo es solo para este equipo.",
        "«Proyectos» decide cuáles aparecen en el menú. Los demás se conservan.",
        "«Personas que lo usan» tiene los nombres del historial, y «Equipo», las carpetas, la comprobación y las actualizaciones.",
        "El tema, la letra y los renglones cambian de inmediato. «Como el equipo» usa el claro o el oscuro, según Windows.",
        "«Buscar actualizaciones» revisa si hay una versión nueva. El sistema nunca la busca por su cuenta.",
    ),
}

DATOS = {
    "informe_del_proyecto": "Un informe mensual puede reunir varios proyectos. Casi siempre hay uno por cada SNIP. Los nombres, el SNIP y los textos de cada informe "
                            "se cambian en «Informes mensuales».",
    "actividad_total": "Es la cantidad que va en los informes. Si detalla abajo a las mujeres y los hombres, o usa la lista de asistentes o los grupos, déjela vacía: el sistema la calcula. "
                       "Cuente a cada persona una sola vez, aunque haya llegado a varias fechas.",
    "actividad_estado": "«En planificación» es para lo que se hará después: aparece en el calendario, no entra en los informes y no se le piden "
                        "fotos. Al llegar su fecha, el sistema recuerda confirmar si ya se realizó.",
    "actividad_codigo": "Cuatro letras o números que el sistema da a cada actividad para distinguirla de otra con el mismo nombre. "
                        "Aparece en el nombre de sus planillas y se puede escribir en el buscador de actividades. No hay que "
                        "memorizarlo ni se escribe en los informes.",
    "actividad_alimentacion": "Aplica cuando la municipalidad compró y entregó comida, porque DAFIN pide la planilla firmada. "
                              "Mientras no la adjunte, la actividad aparecerá con ese dato por completar.",
    "actividad_publicos": "Describe a quiénes se atendió: estudiantes, maestros, vecinos u otro público. Use «Mixto» si llegó gente "
                          "de todo tipo. Las personas de otro país se anotan solo en «Extranjeros». Detallar no es obligatorio: basta con "
                          "escribir arriba la cantidad, exacta o aproximada.",
    "orden_sireex": "«Como en SIREEX» ordena a las personas igual que ese sistema, para pasar las notas de arriba hacia abajo. "
                    "Compare el código del MINEDUC de cada fila: si a un nombre le falta una tilde, puede salir en otro lugar.",
    "curso_externo": "Escriba el curso como aparece en el certificado. El papel, o su copia, se guarda en el expediente de la persona.",
    "cupo": "Cantidad máxima de personas en el grupo. Al pasarse, el sistema lo advierte y permite continuar. "
            "Sin marcar, el grupo no tiene límite.",
    "minimo": "Cantidad de personas inscritas que se necesita para comenzar un grupo. El resumen indica cuántas faltan.",
    "nivel": "Nivel que se imparte en este grupo, por ejemplo Inicial o Intermedio. Si el curso no se divide en niveles, "
             "escriba «Único».",
    "duracion": "Semanas, días y horas que aparecen en el encabezado de la planilla. El sistema puede calcularlos con el "
                "horario y las fechas de todo el curso, calcular solo los del mes de cada planilla, o usar los que usted escriba.",
    "participantes": "Cantidad de hombres y mujeres del encabezado de la planilla. Con la casilla marcada, se cuenta a las "
                     "personas inscritas. Sin marcar, se usan los números que usted escriba.",
    "margen_libre": "Quien cumple la edad mínima hasta este mes, en el año del curso, se inscribe sin ninguna advertencia.",
    "margen_limite": "Quien cumple la edad mínima antes de este mes se puede inscribir, pero queda señalado. Quien la cumple "
                     "en este mes o después no se puede inscribir.",
    "MINEDUC": "Código que el Ministerio de Educación asigna a cada estudiante. Aparece en los certificados de estudio.",
    "DPI": "Número de 13 cifras del Documento Personal de Identificación. En menores de edad es el CUI, que aparece en la "
           "partida de nacimiento.",
    "Extranjero": "Número de pasaporte o de la identificación de otro país.",
    "comunidad_linguistica": "Idioma o pueblo con el que se identifica la persona, según el catálogo oficial. En la planilla "
                             "de asistencia se escribe solo su número.",
    "en_grupo_whatsapp": "Indica si la persona ya está en el grupo de WhatsApp del proyecto, para saber a quién falta agregar.",
    "estudia": "Marque «Sí» si este año cursa un grado en un instituto o colegio. Marque «No» si ya terminó, dejó de estudiar o lo hace en "
               "un programa para adultos. Si marca «No», basta con llenar «Estudios completados».",
    "contrasena": "Sin contraseña, cualquier persona que encuentre la memoria puede ver los datos. Con contraseña, nadie puede "
                  "abrir el respaldo si esta se olvida. Anótela y guárdela en la oficina.",
}
