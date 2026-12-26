-- Entrega 1: varias oficinas, ficha de la persona, historial de cambios e imágenes.

-- Cada oficina tiene sus programas, cursos, grupos y documentos. La persona, en
-- cambio, es una sola aunque participe en varias oficinas.
CREATE TABLE oficina (
    id TEXT PRIMARY KEY,
    nombre TEXT NOT NULL UNIQUE CHECK (trim(nombre) <> ''),
    nombre_corto TEXT NOT NULL,          -- como se ve en el menú
    version INTEGER NOT NULL DEFAULT 1,
    creado_en TEXT NOT NULL, modificado_en TEXT NOT NULL,
    anulado_en TEXT, anulado_motivo TEXT
);

-- Lo que ya existía era del Centro de Computación.
INSERT INTO oficina (id, nombre, nombre_corto, creado_en, modificado_en)
SELECT lower(hex(randomblob(4)) || '-' || hex(randomblob(2)) || '-4' || substr(hex(randomblob(2)), 2)
             || '-a' || substr(hex(randomblob(2)), 2) || '-' || hex(randomblob(6))),
       'Centro Municipal de Computación', 'Centro de Computación',
       strftime('%Y-%m-%dT%H:%M:%S+00:00', 'now'), strftime('%Y-%m-%dT%H:%M:%S+00:00', 'now')
WHERE EXISTS (SELECT 1 FROM programa);

ALTER TABLE programa ADD COLUMN oficina_id TEXT REFERENCES oficina(id);
UPDATE programa SET oficina_id = (SELECT id FROM oficina);

-- Datos de contacto de la ficha. Los de documentos siguen en documento_persona.
ALTER TABLE persona ADD COLUMN telefono TEXT;
ALTER TABLE persona ADD COLUMN correo TEXT;
ALTER TABLE persona ADD COLUMN departamento TEXT;
ALTER TABLE persona ADD COLUMN municipio TEXT;
ALTER TABLE persona ADD COLUMN direccion TEXT;
ALTER TABLE persona ADD COLUMN encargado TEXT;
ALTER TABLE persona ADD COLUMN encargado_telefono TEXT;
ALTER TABLE persona ADD COLUMN observaciones TEXT;
-- Si dos registros eran la misma persona, el que se deja de usar apunta al otro.
ALTER TABLE persona ADD COLUMN unida_a TEXT REFERENCES persona(id);

-- Quién usa el programa. Se elige de una lista, sin contraseña.
CREATE TABLE responsable (
    id TEXT PRIMARY KEY,
    nombre TEXT NOT NULL UNIQUE CHECK (trim(nombre) <> ''),
    version INTEGER NOT NULL DEFAULT 1,
    creado_en TEXT NOT NULL, modificado_en TEXT NOT NULL,
    anulado_en TEXT, anulado_motivo TEXT
);

-- Cada dato que cambia deja aquí su valor anterior. Esta tabla solo crece.
CREATE TABLE cambio (
    id TEXT PRIMARY KEY,
    lote TEXT NOT NULL,                  -- une los cambios que se hicieron en una misma acción
    momento TEXT NOT NULL,
    accion TEXT NOT NULL,                -- crear, corregir, anular, unir…
    tabla TEXT NOT NULL,
    registro_id TEXT NOT NULL,
    persona_id TEXT REFERENCES persona(id),
    campo TEXT NOT NULL,
    anterior TEXT,
    nuevo TEXT,
    motivo TEXT,
    responsable_id TEXT REFERENCES responsable(id),
    instalacion TEXT NOT NULL            -- equipo donde se hizo
);
CREATE INDEX cambio_por_persona ON cambio (persona_id, momento);
CREATE INDEX cambio_por_lote ON cambio (lote);

-- Fotos y escaneos. El archivo se guarda una sola vez, con su huella como nombre.
CREATE TABLE archivo (
    huella TEXT PRIMARY KEY,             -- SHA-256 del contenido
    nombre TEXT NOT NULL,                -- nombre que traía el original
    ruta TEXT NOT NULL,                  -- relativa a la carpeta de datos
    creado_en TEXT NOT NULL
);

CREATE TABLE imagen_informe (
    oficina_id TEXT NOT NULL REFERENCES oficina(id),
    anio INTEGER NOT NULL,
    mes INTEGER NOT NULL CHECK (mes BETWEEN 1 AND 12),
    clase TEXT NOT NULL CHECK (clase IN ('foto', 'planilla')),
    orden INTEGER NOT NULL,
    huella TEXT NOT NULL REFERENCES archivo(huella),
    PRIMARY KEY (oficina_id, anio, mes, clase, orden)
);

-- Los documentos y borradores pasan a ser de una oficina. SQLite no permite cambiar
-- la llave de una tabla, así que se crea la nueva, se copia y se quita la anterior.
CREATE TABLE documento_nuevo (
    id TEXT PRIMARY KEY,
    oficina_id TEXT NOT NULL REFERENCES oficina(id),
    tipo TEXT NOT NULL CHECK (tipo IN ('planilla', 'informe')),
    referencia TEXT NOT NULL,            -- por ejemplo «L1 2027-02»
    numero_version INTEGER NOT NULL,
    archivo TEXT NOT NULL,               -- ruta relativa a la carpeta de datos
    huella TEXT NOT NULL,                -- SHA-256 al crearlo; si cambia, alguien lo editó
    creado_en TEXT NOT NULL,
    UNIQUE (oficina_id, tipo, referencia, numero_version)
);
INSERT INTO documento_nuevo
SELECT id, (SELECT id FROM oficina), tipo, referencia, numero_version, archivo, huella, creado_en
FROM documento_emitido;
DROP TABLE documento_emitido;
ALTER TABLE documento_nuevo RENAME TO documento_emitido;

CREATE TABLE borrador_nuevo (
    oficina_id TEXT NOT NULL REFERENCES oficina(id),
    anio INTEGER NOT NULL,
    mes INTEGER NOT NULL CHECK (mes BETWEEN 1 AND 12),
    campo TEXT NOT NULL,
    valor TEXT NOT NULL,
    PRIMARY KEY (oficina_id, anio, mes, campo)
);
INSERT INTO borrador_nuevo SELECT (SELECT id FROM oficina), anio, mes, campo, valor FROM borrador_informe;
DROP TABLE borrador_informe;
ALTER TABLE borrador_nuevo RENAME TO borrador_informe;
