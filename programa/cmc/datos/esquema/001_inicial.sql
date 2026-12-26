-- Primera versión de la base.
--
-- Todas las tablas de trabajo llevan las mismas columnas de control:
--   id            identificador único universal; nunca es el DPI ni el código MINEDUC
--   version       sube en cada cambio; servirá para sincronizar varios equipos
--   creado_en, modificado_en
--   anulado_en, anulado_motivo   nada se borra: se anula con su motivo
--
-- Las tablas de asistencia, notas y actividades llegan en sus entregas, cada una
-- con su propio archivo de esquema (002, 003…).

CREATE TABLE configuracion (
    clave TEXT PRIMARY KEY,
    valor TEXT NOT NULL
);

-- CMC, CECMERT u otro. Así los cursos nuevos usan los mismos grupos,
-- inscripciones, asistencia y notas.
CREATE TABLE programa (
    id TEXT PRIMARY KEY,
    nombre TEXT NOT NULL UNIQUE,
    version INTEGER NOT NULL DEFAULT 1,
    creado_en TEXT NOT NULL, modificado_en TEXT NOT NULL,
    anulado_en TEXT, anulado_motivo TEXT
);

CREATE TABLE curso (
    id TEXT PRIMARY KEY,
    programa_id TEXT NOT NULL REFERENCES programa(id),
    nombre TEXT NOT NULL,
    lleva_notas INTEGER NOT NULL DEFAULT 1 CHECK (lleva_notas IN (0, 1)),
    nota_minima INTEGER NOT NULL DEFAULT 60 CHECK (nota_minima BETWEEN 0 AND 100),
    version INTEGER NOT NULL DEFAULT 1,
    creado_en TEXT NOT NULL, modificado_en TEXT NOT NULL,
    anulado_en TEXT, anulado_motivo TEXT,
    UNIQUE (programa_id, nombre)
);

CREATE TABLE periodo (
    id TEXT PRIMARY KEY,
    nombre TEXT NOT NULL UNIQUE,
    anio INTEGER NOT NULL,
    inicio TEXT NOT NULL,
    fin TEXT NOT NULL CHECK (fin >= inicio),
    estado TEXT NOT NULL DEFAULT 'abierto' CHECK (estado IN ('abierto', 'cerrado')),
    version INTEGER NOT NULL DEFAULT 1,
    creado_en TEXT NOT NULL, modificado_en TEXT NOT NULL,
    anulado_en TEXT, anulado_motivo TEXT
);

-- El nivel que se imparte es del grupo y no se deduce del curso de cada alumno.
CREATE TABLE grupo (
    id TEXT PRIMARY KEY,
    periodo_id TEXT NOT NULL REFERENCES periodo(id),
    programa_id TEXT NOT NULL REFERENCES programa(id),
    codigo TEXT NOT NULL,
    nombre_curso TEXT NOT NULL,          -- como aparece en la planilla
    nivel TEXT NOT NULL,
    dia_semana INTEGER NOT NULL CHECK (dia_semana BETWEEN 0 AND 6),  -- 0 = lunes
    hora_inicio TEXT NOT NULL,
    hora_fin TEXT NOT NULL CHECK (hora_fin > hora_inicio),
    lugar TEXT NOT NULL,
    cupo INTEGER NOT NULL DEFAULT 30 CHECK (cupo > 0),
    version INTEGER NOT NULL DEFAULT 1,
    creado_en TEXT NOT NULL, modificado_en TEXT NOT NULL,
    anulado_en TEXT, anulado_motivo TEXT,
    UNIQUE (periodo_id, programa_id, codigo)
);

CREATE TABLE persona (
    id TEXT PRIMARY KEY,
    nombres TEXT NOT NULL CHECK (trim(nombres) <> ''),
    apellidos TEXT NOT NULL CHECK (trim(apellidos) <> ''),
    apellido_casada TEXT,
    nacimiento TEXT,
    sexo TEXT CHECK (sexo IN ('M', 'F')),
    nacionalidad TEXT,
    etnia TEXT,
    comunidad_linguistica INTEGER,       -- número de la lista impresa en la planilla
    en_grupo_whatsapp INTEGER NOT NULL DEFAULT 0 CHECK (en_grupo_whatsapp IN (0, 1)),
    version INTEGER NOT NULL DEFAULT 1,
    creado_en TEXT NOT NULL, modificado_en TEXT NOT NULL,
    anulado_en TEXT, anulado_motivo TEXT
);

-- La persona puede tener varios documentos. El número es texto: conserva los ceros.
CREATE TABLE documento_persona (
    id TEXT PRIMARY KEY,
    persona_id TEXT NOT NULL REFERENCES persona(id),
    tipo TEXT NOT NULL,                  -- DPI, partida, pasaporte, código MINEDUC…
    numero TEXT NOT NULL,
    version INTEGER NOT NULL DEFAULT 1,
    creado_en TEXT NOT NULL, modificado_en TEXT NOT NULL,
    anulado_en TEXT, anulado_motivo TEXT
);
CREATE INDEX documento_por_numero ON documento_persona (numero);

-- El curso oficial (papeles) y el cursado (práctica) son datos distintos.
CREATE TABLE inscripcion (
    id TEXT PRIMARY KEY,
    persona_id TEXT NOT NULL REFERENCES persona(id),
    periodo_id TEXT NOT NULL REFERENCES periodo(id),
    curso_oficial_id TEXT NOT NULL REFERENCES curso(id),
    curso_cursado_id TEXT NOT NULL REFERENCES curso(id),
    numero TEXT,                         -- el «No.» que se escribe a mano cada año
    grado TEXT,
    establecimiento TEXT,
    fecha TEXT NOT NULL,
    estado TEXT NOT NULL DEFAULT 'en curso'
        CHECK (estado IN ('en curso', 'graduado', 'finalizado', 'retirado')),
    version INTEGER NOT NULL DEFAULT 1,
    creado_en TEXT NOT NULL, modificado_en TEXT NOT NULL,
    anulado_en TEXT, anulado_motivo TEXT
);

-- Un cambio de grupo cierra un paso y abre otro, y así se conserva la historia.
CREATE TABLE paso_grupo (
    id TEXT PRIMARY KEY,
    inscripcion_id TEXT NOT NULL REFERENCES inscripcion(id),
    grupo_id TEXT NOT NULL REFERENCES grupo(id),
    desde TEXT NOT NULL,
    hasta TEXT CHECK (hasta IS NULL OR hasta >= desde),   -- vacío = sigue en el grupo
    motivo TEXT,
    version INTEGER NOT NULL DEFAULT 1,
    creado_en TEXT NOT NULL, modificado_en TEXT NOT NULL,
    anulado_en TEXT, anulado_motivo TEXT
);
CREATE INDEX paso_por_grupo ON paso_grupo (grupo_id, desde);

-- Cada planilla o informe generado. Volver a generarlo crea otra versión.
CREATE TABLE documento_emitido (
    id TEXT PRIMARY KEY,
    tipo TEXT NOT NULL CHECK (tipo IN ('planilla', 'informe')),
    referencia TEXT NOT NULL,            -- por ejemplo «L1 2027-02»
    numero_version INTEGER NOT NULL,
    archivo TEXT NOT NULL,               -- ruta relativa a la carpeta de datos
    huella TEXT NOT NULL,                -- SHA-256 del archivo
    creado_en TEXT NOT NULL,
    UNIQUE (tipo, referencia, numero_version)
);

-- Lo escrito en un informe se guarda mientras se trabaja en él.
CREATE TABLE borrador_informe (
    anio INTEGER NOT NULL,
    mes INTEGER NOT NULL CHECK (mes BETWEEN 1 AND 12),
    campo TEXT NOT NULL,
    valor TEXT NOT NULL,
    PRIMARY KEY (anio, mes, campo)
);
