-- Versión 0.16.0: el informe mensual deja de ser de un proyecto y pasa a ser de un SNIP, las etiquetas
-- y los documentos que se usan en varios lugares.

-- La Dirección es una oficina que ve lo de todas.
ALTER TABLE oficina ADD COLUMN es_direccion INTEGER NOT NULL DEFAULT 0 CHECK (es_direccion IN (0, 1));
UPDATE oficina SET es_direccion = 1 WHERE nombre = 'Dirección Municipal de la Mujer';
-- La oficina de quien usa el sistema. Vacía: ve lo de todas.
ALTER TABLE responsable ADD COLUMN oficina_id TEXT REFERENCES oficina(id);

-- El informe mensual: uno por SNIP. Puede reunir varios proyectos y actividades sueltas.
CREATE TABLE informe (
    id TEXT PRIMARY KEY,
    nombre TEXT NOT NULL UNIQUE,
    oficina_id TEXT REFERENCES oficina(id),
    version INTEGER NOT NULL DEFAULT 1,
    creado_en TEXT NOT NULL, modificado_en TEXT NOT NULL,
    anulado_en TEXT, anulado_motivo TEXT
);
-- Cada proyecto que ya hacía el suyo lo conserva, con el mismo identificador: así, los textos y las firmas
-- que se guardaron en «configuracion» siguen siendo de ese informe.
INSERT INTO informe (id, nombre, oficina_id, creado_en, modificado_en)
SELECT p.id, p.nombre, p.oficina_id, p.creado_en, p.modificado_en FROM programa p
WHERE ',' || p.herramientas || ',' LIKE '%,informe,%'
      OR EXISTS (SELECT 1 FROM borrador_informe b WHERE b.programa_id = p.id)
      OR EXISTS (SELECT 1 FROM imagen_informe i WHERE i.programa_id = p.id)
      OR EXISTS (SELECT 1 FROM documento_emitido d WHERE d.programa_id = p.id AND d.tipo = 'informe')
ORDER BY p.rowid;
UPDATE informe SET anulado_en = (SELECT anulado_en FROM programa p WHERE p.id = informe.id), anulado_motivo = 'Su proyecto está anulado'
WHERE id IN (SELECT id FROM programa WHERE anulado_en IS NOT NULL);

-- En qué informe va cada proyecto. Una actividad va en el de su proyecto, salvo que se elija otro.
ALTER TABLE programa ADD COLUMN informe_id TEXT REFERENCES informe(id);
UPDATE programa SET informe_id = id WHERE ',' || herramientas || ',' LIKE '%,informe,%' AND id IN (SELECT id FROM informe);
ALTER TABLE actividad ADD COLUMN informe_id TEXT REFERENCES informe(id);

-- Qué se hizo, de «reglas/actividades.py»: charla, entrega, reunión… Vacío en las anteriores.
ALTER TABLE actividad ADD COLUMN tipo TEXT;

CREATE TABLE borrador_nuevo (
    informe_id TEXT NOT NULL REFERENCES informe(id),
    anio INTEGER NOT NULL,
    mes INTEGER NOT NULL CHECK (mes BETWEEN 1 AND 12),
    campo TEXT NOT NULL,
    valor TEXT NOT NULL,
    PRIMARY KEY (informe_id, anio, mes, campo)
);
INSERT INTO borrador_nuevo SELECT programa_id, anio, mes, campo, valor FROM borrador_informe;
DROP TABLE borrador_informe;
ALTER TABLE borrador_nuevo RENAME TO borrador_informe;

CREATE TABLE imagen_nueva (
    informe_id TEXT NOT NULL REFERENCES informe(id),
    anio INTEGER NOT NULL,
    mes INTEGER NOT NULL CHECK (mes BETWEEN 1 AND 12),
    clase TEXT NOT NULL CHECK (clase IN ('foto', 'planilla')),
    orden INTEGER NOT NULL,
    huella TEXT NOT NULL REFERENCES archivo(huella),
    PRIMARY KEY (informe_id, anio, mes, clase, orden)
);
INSERT INTO imagen_nueva SELECT programa_id, anio, mes, clase, orden, huella FROM imagen_informe;
DROP TABLE imagen_informe;
ALTER TABLE imagen_nueva RENAME TO imagen_informe;

-- Un documento creado es de un proyecto (planilla), de un informe o de una actividad.
CREATE TABLE documento_nuevo (
    id TEXT PRIMARY KEY,
    programa_id TEXT REFERENCES programa(id),
    informe_id TEXT REFERENCES informe(id),
    tipo TEXT NOT NULL CHECK (tipo IN ('planilla', 'informe', 'actividad')),
    referencia TEXT NOT NULL,            -- por ejemplo «L1 2027-02»
    numero_version INTEGER NOT NULL,
    archivo TEXT NOT NULL,               -- ruta relativa a la carpeta de datos
    huella TEXT NOT NULL,                -- SHA-256 al crearlo; si cambia, alguien lo editó
    creado_en TEXT NOT NULL,
    CHECK ((tipo = 'planilla') = (programa_id IS NOT NULL) AND (tipo = 'informe') = (informe_id IS NOT NULL))
);
INSERT INTO documento_nuevo
SELECT id, CASE WHEN tipo = 'planilla' THEN programa_id END, CASE WHEN tipo = 'informe' THEN programa_id END, tipo, referencia, numero_version,
       archivo, huella, creado_en
FROM documento_emitido ORDER BY rowid;
DROP TABLE documento_emitido;
ALTER TABLE documento_nuevo RENAME TO documento_emitido;
CREATE UNIQUE INDEX version_de_documento ON documento_emitido (coalesce(programa_id, informe_id, ''), tipo, referencia, numero_version);

ALTER TABLE pdf_creado ADD COLUMN informe_id TEXT REFERENCES informe(id);
UPDATE pdf_creado SET informe_id = programa_id, programa_id = NULL WHERE tipo = 'informe';

-- Etiquetas: una palabra para agrupar y buscar personas, actividades, proyectos y documentos.
CREATE TABLE etiqueta (
    id TEXT PRIMARY KEY,
    nombre TEXT NOT NULL,
    clase TEXT,                          -- «Eje de trabajo», «Papel de una persona» u otra que se escriba
    color TEXT NOT NULL DEFAULT 'gris',  -- de «reglas/etiquetas.py»
    version INTEGER NOT NULL DEFAULT 1,
    creado_en TEXT NOT NULL, modificado_en TEXT NOT NULL,
    anulado_en TEXT, anulado_motivo TEXT
);
CREATE TABLE etiqueta_puesta (
    id TEXT PRIMARY KEY,
    etiqueta_id TEXT NOT NULL REFERENCES etiqueta(id),
    tabla TEXT NOT NULL CHECK (tabla IN ('persona', 'actividad', 'programa', 'documento_trabajo')),
    registro_id TEXT NOT NULL,
    creado_en TEXT NOT NULL, modificado_en TEXT NOT NULL,
    UNIQUE (etiqueta_id, tabla, registro_id)
);
CREATE INDEX etiqueta_por_registro ON etiqueta_puesta (tabla, registro_id);

-- Un documento puede servir a varias actividades, proyectos y grupos sin copiarse.
CREATE TABLE documento_enlace (
    documento_id TEXT NOT NULL REFERENCES documento_trabajo(id),
    tabla TEXT NOT NULL CHECK (tabla IN ('programa', 'actividad', 'grupo', 'persona')),
    registro_id TEXT NOT NULL,
    creado_en TEXT NOT NULL,
    PRIMARY KEY (documento_id, tabla, registro_id)
);
INSERT INTO documento_enlace SELECT id, 'programa', programa_id, modificado_en FROM documento_trabajo WHERE programa_id IS NOT NULL;
INSERT INTO documento_enlace SELECT id, 'actividad', actividad_id, modificado_en FROM documento_trabajo WHERE actividad_id IS NOT NULL;
INSERT INTO documento_enlace SELECT id, 'grupo', grupo_id, modificado_en FROM documento_trabajo WHERE grupo_id IS NOT NULL;
ALTER TABLE documento_trabajo DROP COLUMN programa_id;
ALTER TABLE documento_trabajo DROP COLUMN actividad_id;
ALTER TABLE documento_trabajo DROP COLUMN grupo_id;
-- Lo que le ha pasado a cada documento: cuándo se agregó, cambió, renombró, enlazó o quitó, y quién lo hizo.
CREATE TABLE documento_historia (
    id INTEGER PRIMARY KEY,
    documento_id TEXT NOT NULL REFERENCES documento_trabajo(id),
    momento TEXT NOT NULL,
    que TEXT NOT NULL,                   -- de «HECHOS», en «datos/trabajo.py»
    detalle TEXT,
    responsable_id TEXT REFERENCES responsable(id)
);
CREATE INDEX historia_por_documento ON documento_historia (documento_id);
ALTER TABLE documento_trabajo ADD COLUMN tamano INTEGER;       -- para notar que cambió sin leerlo completo
ALTER TABLE documento_trabajo ADD COLUMN fecha_archivo TEXT;   -- la última vez que se guardó
-- Los tipos de la 0.15.0 pasan a los nuevos.
UPDATE documento_trabajo SET tipo = CASE tipo
    WHEN 'Planilla de asistencia' THEN 'Planillas firmadas' WHEN 'Planilla de alimentación' THEN 'Planillas firmadas'
    WHEN 'Lista de personas' THEN 'Listados y notas' WHEN 'Informe' THEN 'Informes y estadísticas'
    WHEN 'Carta u oficio' THEN 'Solicitudes y correspondencia' WHEN 'Compra o presupuesto' THEN 'Solicitudes y correspondencia'
    WHEN 'Certificado o diploma' THEN 'Diplomas y certificados' WHEN 'Foto' THEN 'Fotografías' WHEN 'Otro' THEN NULL ELSE tipo END;
-- Lo que estudia ahora va aparte de lo último que aprobó. A quien no estudia, su grado pasa a ser el aprobado.
ALTER TABLE persona ADD COLUMN grado_aprobado TEXT;
UPDATE persona SET grado_aprobado = grado, grado = NULL WHERE estudia = 'No' AND trim(coalesce(grado, '')) <> '';
