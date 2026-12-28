-- Versión 0.17.0: sesiones y asistencia en digital, días especiales, lo que necesita una actividad planificada
-- y los documentos en proceso de eliminación.

-- Cada reunión de un grupo. Solo se guarda cuando se anota algo en ella; las demás se calculan con el día del grupo.
CREATE TABLE sesion (
    id TEXT PRIMARY KEY,
    grupo_id TEXT NOT NULL REFERENCES grupo(id),
    fecha TEXT NOT NULL,
    estado TEXT NOT NULL DEFAULT 'normal' CHECK (estado IN ('normal', 'suspendida')),
    motivo TEXT,                         -- por qué no hubo sesión
    tema TEXT,
    observaciones TEXT,
    version INTEGER NOT NULL DEFAULT 1,
    creado_en TEXT NOT NULL, modificado_en TEXT NOT NULL,
    anulado_en TEXT, anulado_motivo TEXT,
    UNIQUE (grupo_id, fecha)
);
CREATE TABLE asistencia (
    id TEXT PRIMARY KEY,
    sesion_id TEXT NOT NULL REFERENCES sesion(id),
    persona_id TEXT NOT NULL REFERENCES persona(id),
    marca TEXT CHECK (marca IN ('presente', 'ausente', 'permiso')),   -- vacía: se borró lo anotado
    version INTEGER NOT NULL DEFAULT 1,
    creado_en TEXT NOT NULL, modificado_en TEXT NOT NULL,
    UNIQUE (sesion_id, persona_id)
);
CREATE INDEX asistencia_por_persona ON asistencia (persona_id);

-- Feriados y días de trabajo municipal que agrega la oficina. Los nacionales están en «reglas/feriados.py».
CREATE TABLE dia_especial (
    id TEXT PRIMARY KEY,
    nombre TEXT NOT NULL,
    fecha TEXT NOT NULL,
    hasta TEXT,                          -- último día, si dura varios
    cada_anio INTEGER NOT NULL DEFAULT 0 CHECK (cada_anio IN (0, 1)),
    version INTEGER NOT NULL DEFAULT 1,
    creado_en TEXT NOT NULL, modificado_en TEXT NOT NULL,
    anulado_en TEXT, anulado_motivo TEXT
);

-- Para la planificación semanal y mensual.
ALTER TABLE actividad ADD COLUMN recursos TEXT;
ALTER TABLE actividad ADD COLUMN vehiculo INTEGER NOT NULL DEFAULT 0 CHECK (vehiculo IN (0, 1));

-- Nada se borra: el documento queda marcado hasta que se autorice.
ALTER TABLE documento_trabajo ADD COLUMN eliminacion_en TEXT;
ALTER TABLE documento_trabajo ADD COLUMN eliminacion_motivo TEXT;
ALTER TABLE documento_trabajo ADD COLUMN eliminacion_responsable_id TEXT REFERENCES responsable(id);

-- Un documento también puede ser el material de una sesión.
CREATE TABLE enlace_nuevo (
    documento_id TEXT NOT NULL REFERENCES documento_trabajo(id),
    tabla TEXT NOT NULL CHECK (tabla IN ('programa', 'actividad', 'grupo', 'persona', 'sesion')),
    registro_id TEXT NOT NULL,
    creado_en TEXT NOT NULL,
    PRIMARY KEY (documento_id, tabla, registro_id)
);
INSERT INTO enlace_nuevo SELECT documento_id, tabla, registro_id, creado_en FROM documento_enlace ORDER BY rowid;
DROP TABLE documento_enlace;
ALTER TABLE enlace_nuevo RENAME TO documento_enlace;

-- Los proyectos que ya usaban la planilla tienen también la asistencia en digital. Se puede quitar en cada proyecto.
UPDATE programa SET herramientas = replace(',' || herramientas || ',', ',planilla,', ',asistencia,planilla,')
WHERE ',' || herramientas || ',' LIKE '%,planilla,%';
UPDATE programa SET herramientas = trim(herramientas, ',');
