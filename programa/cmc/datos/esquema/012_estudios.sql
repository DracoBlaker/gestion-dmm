-- Versión 0.15.0: qué estudia la persona y a qué establecimientos se envían notas.

ALTER TABLE persona ADD COLUMN encargado_es TEXT;      -- «Padre o madre», «Encargado» o «El mismo estudiante»
ALTER TABLE persona ADD COLUMN estudia TEXT;           -- «Sí» si cursa un grado en educación ordinaria; «No» en los demás casos
ALTER TABLE persona ADD COLUMN grado TEXT;             -- el que cursará en el año o, si no estudia, el último que completó
ALTER TABLE persona ADD COLUMN establecimiento TEXT;

-- Los que ya se conocen, para elegirlos de una lista y saber a cuáles se les envían notas.
CREATE TABLE establecimiento (
    id TEXT PRIMARY KEY,
    nombre TEXT NOT NULL UNIQUE CHECK (trim(nombre) <> ''),
    recibe_notas INTEGER NOT NULL DEFAULT 0 CHECK (recibe_notas IN (0, 1)),
    version INTEGER NOT NULL DEFAULT 1,
    creado_en TEXT NOT NULL, modificado_en TEXT NOT NULL,
    anulado_en TEXT, anulado_motivo TEXT
);

-- La regla de los cursos según el grado es solo del Centro de Computación; en los demás proyectos queda apagada.
UPDATE programa SET parametros = json_set(coalesce(parametros, '{}'), '$.curso_por_grado', json('true'))
WHERE nombre = 'Centro de Computación';

CREATE INDEX IF NOT EXISTS inscripcion_por_persona ON inscripcion (persona_id);
