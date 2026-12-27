-- Versión 0.14.0: ficha sencilla o detallada.
-- Cada proyecto dice cuál usa. La sencilla es la de siempre para los nuevos; los que ya pedían
-- la edad de los cursos municipales (Computación y CECMERT) conservan la detallada.

UPDATE programa SET parametros = json_set(parametros, '$.ficha', 'detallada')
WHERE nombre IN ('Centro de Computación', 'CECMERT')
   OR (json_extract(parametros, '$.edad_minima') = 14 AND json_extract(parametros, '$.mes_limite') = 11);

-- Registros de años anteriores, traídos de un Excel. De esos años no se conocen los horarios,
-- así que el grupo queda como texto y no se inventa uno. «origen» dice de qué archivo vino.
ALTER TABLE inscripcion ADD COLUMN nota REAL;
ALTER TABLE inscripcion ADD COLUMN grupo_anterior TEXT;
ALTER TABLE inscripcion ADD COLUMN origen TEXT;
ALTER TABLE inscripcion ADD COLUMN por_revisar TEXT;

-- Fichas parecidas que alguien ya revisó y son de personas distintas: no se vuelven a proponer.
CREATE TABLE no_es_la_misma (
    una TEXT NOT NULL REFERENCES persona(id),
    otra TEXT NOT NULL REFERENCES persona(id),   -- siempre una < otra
    creado_en TEXT NOT NULL,
    PRIMARY KEY (una, otra)
);

-- Los archivos de «Documentos de trabajo» se quedan en su carpeta. Aquí solo va cómo se clasificaron.
CREATE TABLE documento_trabajo (
    id TEXT PRIMARY KEY,
    ruta TEXT NOT NULL,                  -- desde la carpeta de trabajo, con «/»
    huella TEXT NOT NULL,                -- para reconocerlo si se movió o se le cambió el nombre
    tipo TEXT,
    programa_id TEXT REFERENCES programa(id),
    nota TEXT,
    copiado INTEGER NOT NULL DEFAULT 0 CHECK (copiado IN (0, 1)),   -- ya se copiaron todos sus nombres
    grupo_id TEXT REFERENCES grupo(id),
    actividad_id TEXT REFERENCES actividad(id),
    version INTEGER NOT NULL DEFAULT 1,
    creado_en TEXT NOT NULL, modificado_en TEXT NOT NULL,
    anulado_en TEXT, anulado_motivo TEXT
);

-- Personas que aparecen en el documento.
CREATE TABLE documento_trabajo_persona (
    documento_id TEXT NOT NULL REFERENCES documento_trabajo(id),
    persona_id TEXT NOT NULL REFERENCES persona(id),
    PRIMARY KEY (documento_id, persona_id)
);
