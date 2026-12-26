"""Nombres y apellidos comunes que llevan tilde o diéresis, para sugerirla cuando falta.

Es solo una sugerencia: si el documento de identidad lo trae sin tilde, vale el documento.
"""

CON_TILDE = """
Adán Adrián Agustín Amílcar Andrés Ángel Ángela Ángeles Angélica Aníbal Bárbara Belén Benjamín Cándida Cándido César
Concepción Cristóbal Darío Débora Efraín Elías Encarnación Esaú Fabián Fátima Félix Gastón Germán Héctor Hernán Hilarión
Inés Isaías Iván Jazmín Jeremías Jerónimo Jesús Joaquín José Josías Josué Julián Lázaro León Leónidas Lucía María Martín
Matías Moisés Mónica Nahúm Neftalí Noé Noemí Óscar Pánfilo Ramón Raúl René Rocío Román Rubén Salomón Sebastián Simón Sofía
Tomás Úrsula Valentín Verónica Víctor Zacarías
Álvarez Amézquita Ávalos Ávila Beltrán Benítez Bermúdez Cáceres Calderón Cárcamo Cárdenas Chacón Chávez Colón Cordón
Córdova Cortés Díaz Domínguez Durán Espínola Estévez Farfán Fernández Gálvez García Gómez González Guillén Gutiérrez Guzmán
Hernández Ibáñez Jácome Jiménez Juárez López Marín Márquez Martínez Mejía Meléndez Méndez Menéndez Millán Núñez Ordóñez Páez
Pérez Pinzón Ramírez Rodríguez Roldán Sáenz Sánchez Solís Solórzano Suárez Téllez Vásquez Vázquez Velásquez Vélez Yáñez
""".split()

# Palabras que van en minúscula dentro de un nombre: «María de los Ángeles», «Pérez y Pérez».
UNIONES = {"de", "del", "la", "las", "los", "y", "e", "da", "das", "do", "dos", "van", "von", "di"}
