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
