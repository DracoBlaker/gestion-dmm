-- Versión 0.10.0: cada cuánto se reunieron en una fecha o un período, y los PDF que crea el sistema.

ALTER TABLE actividad_fecha ADD COLUMN observaciones TEXT;   -- por ejemplo «Cada martes y jueves»

-- Se anotan para mostrarlos en la lista de documentos. Si se crea otra vez el mismo, se reemplaza.
CREATE TABLE pdf_creado (
    archivo TEXT PRIMARY KEY,            -- ruta relativa a la carpeta de datos
    programa_id TEXT REFERENCES programa(id),
    tipo TEXT NOT NULL CHECK (tipo IN ('planilla', 'informe', 'actividad')),
    referencia TEXT NOT NULL,            -- la de los documentos que contiene, por ejemplo «L1, M1 2027-02»
    huella TEXT NOT NULL,
    creado_en TEXT NOT NULL
);
