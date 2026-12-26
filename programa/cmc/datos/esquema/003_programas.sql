-- Versión 0.3.0: programas con sus propias herramientas.
--
-- Un programa agrupa las herramientas, los grupos y los documentos de un proyecto, por
-- ejemplo el Centro de Computación o el CECMERT. Las personas son comunes a todos.

ALTER TABLE programa ADD COLUMN descripcion TEXT;
-- Herramientas que usa, separadas por comas. Los nombres están en reglas/catalogos.py.
ALTER TABLE programa ADD COLUMN herramientas TEXT NOT NULL DEFAULT 'resumen,grupos,planilla,informe';

-- En la base están todos los programas; cada equipo muestra solo los suyos.
CREATE TABLE programa_oculto (
    instalacion TEXT NOT NULL,           -- equipo donde no se muestra
    programa_id TEXT NOT NULL REFERENCES programa(id),
    PRIMARY KEY (instalacion, programa_id)
);

UPDATE programa SET nombre = 'Centro de Computación'
WHERE nombre = 'CMC' AND NOT EXISTS (SELECT 1 FROM programa WHERE nombre = 'Centro de Computación');
UPDATE programa SET herramientas = 'grupos,planilla'
WHERE NOT EXISTS (SELECT 1 FROM grupo g WHERE g.programa_id = programa.id) AND nombre = 'CECMERT';

-- Toda oficina necesita al menos un programa para recibir sus documentos.
INSERT INTO programa (id, nombre, oficina_id, creado_en, modificado_en)
SELECT lower(hex(randomblob(4)) || '-' || hex(randomblob(2)) || '-4' || substr(hex(randomblob(2)), 2)
             || '-a' || substr(hex(randomblob(2)), 2) || '-' || hex(randomblob(6))),
       o.nombre, o.id, o.creado_en, o.modificado_en
FROM oficina o WHERE NOT EXISTS (SELECT 1 FROM programa p WHERE p.oficina_id = o.id);

-- Los documentos, borradores e imágenes eran de una oficina y pasan a su programa
-- principal: el que tiene grupos o, si ninguno tiene, el primero.
CREATE TABLE principal AS
SELECT o.id AS oficina_id,
       (SELECT p.id FROM programa p WHERE p.oficina_id = o.id
        ORDER BY EXISTS (SELECT 1 FROM grupo g WHERE g.programa_id = p.id) DESC, p.rowid LIMIT 1) AS programa_id
FROM oficina o;

CREATE TABLE documento_nuevo (
    id TEXT PRIMARY KEY,
    programa_id TEXT NOT NULL REFERENCES programa(id),
    tipo TEXT NOT NULL CHECK (tipo IN ('planilla', 'informe')),
    referencia TEXT NOT NULL,            -- por ejemplo «L1 2027-02»
    numero_version INTEGER NOT NULL,
    archivo TEXT NOT NULL,               -- ruta relativa a la carpeta de datos
    huella TEXT NOT NULL,                -- SHA-256 al crearlo; si cambia, alguien lo editó
    creado_en TEXT NOT NULL,
    UNIQUE (programa_id, tipo, referencia, numero_version)
);
INSERT INTO documento_nuevo
SELECT d.id, p.programa_id, d.tipo, d.referencia, d.numero_version, d.archivo, d.huella, d.creado_en
FROM documento_emitido d JOIN principal p ON p.oficina_id = d.oficina_id ORDER BY d.rowid;
DROP TABLE documento_emitido;
ALTER TABLE documento_nuevo RENAME TO documento_emitido;

CREATE TABLE borrador_nuevo (
    programa_id TEXT NOT NULL REFERENCES programa(id),
    anio INTEGER NOT NULL,
    mes INTEGER NOT NULL CHECK (mes BETWEEN 1 AND 12),
    campo TEXT NOT NULL,
    valor TEXT NOT NULL,
    PRIMARY KEY (programa_id, anio, mes, campo)
);
INSERT INTO borrador_nuevo
SELECT p.programa_id, b.anio, b.mes, b.campo, b.valor
FROM borrador_informe b JOIN principal p ON p.oficina_id = b.oficina_id;
DROP TABLE borrador_informe;
ALTER TABLE borrador_nuevo RENAME TO borrador_informe;

CREATE TABLE imagen_nueva (
    programa_id TEXT NOT NULL REFERENCES programa(id),
    anio INTEGER NOT NULL,
    mes INTEGER NOT NULL CHECK (mes BETWEEN 1 AND 12),
    clase TEXT NOT NULL CHECK (clase IN ('foto', 'planilla')),
    orden INTEGER NOT NULL,
    huella TEXT NOT NULL REFERENCES archivo(huella),
    PRIMARY KEY (programa_id, anio, mes, clase, orden)
);
INSERT INTO imagen_nueva
SELECT p.programa_id, i.anio, i.mes, i.clase, i.orden, i.huella
FROM imagen_informe i JOIN principal p ON p.oficina_id = i.oficina_id;
DROP TABLE imagen_informe;
ALTER TABLE imagen_nueva RENAME TO imagen_informe;
DROP TABLE principal;

-- Quien elabora y revisa la planilla ahora se recuerda para cada programa.
UPDATE configuracion SET clave = clave || ' ' || (
    SELECT p.id FROM programa p ORDER BY EXISTS (SELECT 1 FROM grupo g WHERE g.programa_id = p.id) DESC, p.rowid LIMIT 1)
WHERE clave IN ('planilla_elabora', 'planilla_revisa') AND EXISTS (SELECT 1 FROM programa);

-- Si un nombre se escribió dos veces de forma distinta, el que sobra apunta al correcto.
ALTER TABLE responsable ADD COLUMN unida_a TEXT REFERENCES responsable(id);
