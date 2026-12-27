"""Textos que describen a un proyecto en su informe mensual y casi nunca cambian.

Se proponen la primera vez. Lo que cada proyecto escriba en la pantalla «Informe mensual» queda guardado y es lo que vale.
"""

DE_CUALQUIERA = {"proyecto.nog": "N/A", "proyecto.unidad": "Dirección de la Oficina Municipal de la Mujer"}
DE_CADA_UNO = {
    "Centro de Computación": {
        "proyecto.nombre": "APOYO INSTITUCIONAL A ESTUDIANTES DEL CICLO BASICO ATENDIDOS EN EL SISTEMA ESCOLAR",
        "proyecto.snip": "361301",
        "proyecto.nog": "N/A",
        "proyecto.unidad": "Dirección de la Oficina Municipal de la Mujer",
        "proyecto.objetivo": (
            "Incrementar la alfabetización digital de adolescentes, jóvenes y adultos del municipio de Esquipulas, mediante el "
            "fortalecimiento del Centro Municipal de Computación como espacio formativo que promueva la inclusión digital, el "
            "desarrollo académico y la competitividad laboral."),
        "proyecto.descripcion": (
            "El proyecto tiene como objetivo primordial incrementar la alfabetización digital de adolescentes, jóvenes y adultos "
            "del municipio de Esquipulas, mediante el fortalecimiento del Centro Municipal de Computación como un espacio de "
            "formación accesible, inclusivo y de calidad.\n"
            "Desde el ámbito municipalista, la propuesta busca responder de manera efectiva a la necesidad de reducir la brecha "
            "digital que limita el acceso equitativo a oportunidades educativas, laborales y sociales. Para ello, contempla la "
            "ampliación de cobertura de atención, el mejoramiento del equipamiento tecnológico y la implementación de procesos "
            "formativos que promuevan competencias digitales aplicadas a la vida académica, al empleo y al emprendimiento.\n"
            "El proyecto contribuirá a la formación de ciudadanos más competitivos e incluidos en la sociedad digital, "
            "fortaleciendo las capacidades locales y promoviendo el desarrollo social y económico del municipio. Se trata de una "
            "intervención estratégica, institucional y sostenible que transformará las condiciones de exclusión digital en "
            "oportunidades de desarrollo, impulsando una mayor participación ciudadana y equidad en el acceso a las tecnologías de "
            "la información."),
        "proyecto.eje": "Cursos certificados de Técnico en Computación, nivel inicial, intermedio y avanzado.",
        "proyecto.producto": "Cursos de Computación Inicial e Intermedio.",
        "proyecto.titulo_clases": "Cursos “Técnico en Computación” Inicial e Intermedio.",
        "proyecto.clases": (
            "Cada grupo recibe una clase por semana orientada al desarrollo de habilidades informáticas acordes a su nivel en el "
            "uso de las herramientas de Microsoft Office, fortaleciendo conocimientos prácticos para el estudio, el trabajo y la "
            "vida cotidiana. Las capacitaciones son impartidas en el Centro Municipal de Computación, ubicado en el Edificio "
            "Municipal, 6ta. Av. 2-43 zona 1, Barrio San Joaquín."),
    },
}


def propuestos(nombre_del_proyecto: str) -> dict[str, str]:
    return {"proyecto.nombre": nombre_del_proyecto.upper()} | DE_CUALQUIERA | DE_CADA_UNO.get(nombre_del_proyecto, {})
