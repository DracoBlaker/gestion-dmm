-- Versión 0.7.0: actividades.
--
-- Una actividad es el equivalente de un programa para algo que no se repite cada semana:
-- qué se hizo, dónde, cuándo, cuántas personas y qué lo comprueba. Pertenece a un programa
-- o, si no tiene, directamente a una oficina.
CREATE TABLE actividad (
    id TEXT PRIMARY KEY,
    codigo TEXT NOT NULL UNIQUE,         -- corto, para nombrar sus documentos y carpetas
    programa_id TEXT REFERENCES programa(id),
    oficina_id TEXT REFERENCES oficina(id),
    titulo TEXT NOT NULL CHECK (trim(titulo) <> ''),
    descripcion TEXT,
    forma TEXT NOT NULL DEFAULT 'cantidad' CHECK (forma IN ('cantidad', 'lista', 'grupos')),
    total INTEGER CHECK (total >= 0),    -- vacío = la suma de sus fechas
    estimada INTEGER NOT NULL DEFAULT 0 CHECK (estimada IN (0, 1)),
    reporta TEXT NOT NULL DEFAULT 'lista' CHECK (reporta IN ('lista', 'escrita')),  -- si la lista y lo escrito no coinciden
    alimentacion INTEGER NOT NULL DEFAULT 0 CHECK (alimentacion IN (0, 1)),  -- si lleva planilla de alimentación
    no_consta TEXT NOT NULL DEFAULT '',  -- datos que ya no se pueden conseguir, separados por comas
    version INTEGER NOT NULL DEFAULT 1,
    creado_en TEXT NOT NULL, modificado_en TEXT NOT NULL,
    anulado_en TEXT, anulado_motivo TEXT,
    CHECK (programa_id IS NOT NULL OR oficina_id IS NOT NULL)
);

-- Cada fecha tiene su lugar y su cantidad. Con «hasta» es un período de varios días.
CREATE TABLE actividad_fecha (
    id TEXT PRIMARY KEY,
    actividad_id TEXT NOT NULL REFERENCES actividad(id),
    fecha TEXT NOT NULL,
    hasta TEXT CHECK (hasta IS NULL OR hasta >= fecha),
    hora_inicio TEXT, hora_fin TEXT,
    lugar TEXT,
    personas INTEGER CHECK (personas >= 0),
    version INTEGER NOT NULL DEFAULT 1,
    creado_en TEXT NOT NULL, modificado_en TEXT NOT NULL,
    anulado_en TEXT, anulado_motivo TEXT
);
CREATE INDEX fecha_por_actividad ON actividad_fecha (actividad_id, fecha);

-- Desglose opcional de la cantidad.
CREATE TABLE actividad_publico (
    id TEXT PRIMARY KEY,
    actividad_id TEXT NOT NULL REFERENCES actividad(id),
    tipo TEXT NOT NULL,
    mujeres INTEGER, hombres INTEGER, sin_dato INTEGER,
    version INTEGER NOT NULL DEFAULT 1,
    creado_en TEXT NOT NULL, modificado_en TEXT NOT NULL,
    anulado_en TEXT, anulado_motivo TEXT
);
CREATE INDEX publico_por_actividad ON actividad_publico (actividad_id);

-- Quién asistió a cada fecha. La persona es la misma del registro común.
CREATE TABLE actividad_asistente (
    id TEXT PRIMARY KEY,
    actividad_id TEXT NOT NULL REFERENCES actividad(id),
    fecha_id TEXT NOT NULL REFERENCES actividad_fecha(id),
    persona_id TEXT NOT NULL REFERENCES persona(id),
    version INTEGER NOT NULL DEFAULT 1,
    creado_en TEXT NOT NULL, modificado_en TEXT NOT NULL,
    anulado_en TEXT, anulado_motivo TEXT
);
CREATE INDEX asistente_por_actividad ON actividad_asistente (actividad_id);
CREATE INDEX asistente_por_persona ON actividad_asistente (persona_id);

CREATE TABLE actividad_grupo (
    id TEXT PRIMARY KEY,
    actividad_id TEXT NOT NULL REFERENCES actividad(id),
    grupo_id TEXT NOT NULL REFERENCES grupo(id),
    version INTEGER NOT NULL DEFAULT 1,
    creado_en TEXT NOT NULL, modificado_en TEXT NOT NULL,
    anulado_en TEXT, anulado_motivo TEXT
);
CREATE INDEX grupo_por_actividad ON actividad_grupo (actividad_id);

-- Fotos y hojas firmadas.
CREATE TABLE actividad_archivo (
    id TEXT PRIMARY KEY,
    actividad_id TEXT NOT NULL REFERENCES actividad(id),
    clase TEXT NOT NULL CHECK (clase IN ('foto', 'asistencia', 'alimentacion', 'otro')),
    fecha_id TEXT REFERENCES actividad_fecha(id),
    orden INTEGER NOT NULL DEFAULT 0,
    huella TEXT NOT NULL REFERENCES archivo(huella),
    digitalizada INTEGER NOT NULL DEFAULT 0 CHECK (digitalizada IN (0, 1)),
    version INTEGER NOT NULL DEFAULT 1,
    creado_en TEXT NOT NULL, modificado_en TEXT NOT NULL,
    anulado_en TEXT, anulado_motivo TEXT
);
CREATE INDEX archivo_por_actividad ON actividad_archivo (actividad_id);

-- Las planillas de una actividad no dependen del programa, porque la actividad puede cambiar
-- de programa o no tener. Su referencia es el código de la actividad.
CREATE TABLE documento_nuevo (
    id TEXT PRIMARY KEY,
    programa_id TEXT REFERENCES programa(id),
    tipo TEXT NOT NULL CHECK (tipo IN ('planilla', 'informe', 'actividad')),
    referencia TEXT NOT NULL,            -- por ejemplo «L1 2027-02»
    numero_version INTEGER NOT NULL,
    archivo TEXT NOT NULL,               -- ruta relativa a la carpeta de datos
    huella TEXT NOT NULL,                -- SHA-256 al crearlo; si cambia, alguien lo editó
    creado_en TEXT NOT NULL,
    UNIQUE (programa_id, tipo, referencia, numero_version),
    CHECK (programa_id IS NOT NULL OR tipo = 'actividad')
);
INSERT INTO documento_nuevo
SELECT id, programa_id, tipo, referencia, numero_version, archivo, huella, creado_en
FROM documento_emitido ORDER BY rowid;
DROP TABLE documento_emitido;
ALTER TABLE documento_nuevo RENAME TO documento_emitido;

-- Quien presenta un informe mensual necesita registrar lo que hizo.
UPDATE programa SET herramientas = herramientas || ',actividades'
WHERE ',' || herramientas || ',' LIKE '%,informe,%' AND ',' || herramientas || ',' NOT LIKE '%,actividades,%';
