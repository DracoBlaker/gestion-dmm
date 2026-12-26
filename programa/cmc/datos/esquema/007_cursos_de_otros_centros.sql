-- Versión 0.8.0: cursos que la persona aprobó en otro centro.
--
-- El centro no es el único que certifica: alguien puede traer Inicial aprobado de otra parte.
-- No es una inscripción, porque no estuvo en un grupo de aquí. El papel queda en el expediente.
CREATE TABLE curso_externo (
    id TEXT PRIMARY KEY,
    persona_id TEXT NOT NULL REFERENCES persona(id),
    curso TEXT NOT NULL CHECK (trim(curso) <> ''),   -- como dice el certificado
    centro TEXT NOT NULL CHECK (trim(centro) <> ''),
    anio INTEGER,
    detalle TEXT,                        -- por ejemplo, el número del certificado
    version INTEGER NOT NULL DEFAULT 1,
    creado_en TEXT NOT NULL, modificado_en TEXT NOT NULL,
    anulado_en TEXT, anulado_motivo TEXT
);
CREATE INDEX curso_externo_por_persona ON curso_externo (persona_id);
