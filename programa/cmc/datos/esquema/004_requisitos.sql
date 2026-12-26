-- Versión 0.4.0: requisitos de cada programa, datos del grupo para la planilla y
-- programas que cada equipo decide mostrar.

-- Edades, datos que debe tener la ficha y valores habituales, en formato JSON.
-- Los nombres están en reglas/requisitos.py.
ALTER TABLE programa ADD COLUMN parametros TEXT NOT NULL DEFAULT '{}';
UPDATE programa SET parametros = '{"edad_minima": 14, "mes_sin_aviso": 3, "mes_limite": 11}'
WHERE nombre IN ('Centro de Computación', 'CECMERT');

-- Las herramientas se separan en partes más pequeñas. Todos conservan lo que ya tenían.
UPDATE programa SET herramientas = replace(herramientas, 'grupos', 'grupos,niveles,cupos,edades');
UPDATE programa SET herramientas = replace(herramientas, 'informe', 'informe,fotos,firmadas');

-- Antes se anotaba qué programas ocultar; ahora, cuáles mostrar. Así, uno que llega de
-- otro equipo queda oculto hasta que alguien lo pida.
CREATE TABLE programa_visible (
    instalacion TEXT NOT NULL,           -- equipo donde se muestra
    programa_id TEXT NOT NULL REFERENCES programa(id),
    PRIMARY KEY (instalacion, programa_id)
);
INSERT INTO programa_visible
SELECT c.valor, p.id FROM configuracion c JOIN programa p
WHERE c.clave = 'instalacion' AND NOT EXISTS (
    SELECT 1 FROM programa_oculto o WHERE o.instalacion = c.valor AND o.programa_id = p.id);
DROP TABLE programa_oculto;

-- Datos del curso que pide el encabezado de la planilla.
ALTER TABLE grupo ADD COLUMN inicio TEXT;             -- vacío = las fechas del período
ALTER TABLE grupo ADD COLUMN fin TEXT;
ALTER TABLE grupo ADD COLUMN municipio TEXT NOT NULL DEFAULT 'Esquipulas';
ALTER TABLE grupo ADD COLUMN departamento TEXT NOT NULL DEFAULT 'Chiquimula';
ALTER TABLE grupo ADD COLUMN responsable TEXT NOT NULL DEFAULT 'Municipalidad de Esquipulas';
-- 'mes' y 'curso' se calculan con las fechas; 'escrita' usa los tres números de abajo.
ALTER TABLE grupo ADD COLUMN duracion TEXT NOT NULL DEFAULT 'mes' CHECK (duracion IN ('mes', 'curso', 'escrita'));
ALTER TABLE grupo ADD COLUMN semanas INTEGER;
ALTER TABLE grupo ADD COLUMN dias INTEGER;
ALTER TABLE grupo ADD COLUMN horas INTEGER;
ALTER TABLE grupo ADD COLUMN hombres INTEGER;         -- vacíos = se cuentan los inscritos
ALTER TABLE grupo ADD COLUMN mujeres INTEGER;
