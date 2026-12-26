-- Versión 0.5.0: el cupo de un grupo es opcional. Vacío = sin límite.
--
-- SQLite no deja quitar un «NOT NULL», así que se pasa a una columna nueva con el mismo nombre.
ALTER TABLE grupo ADD COLUMN cupo_nuevo INTEGER CHECK (cupo_nuevo > 0);
UPDATE grupo SET cupo_nuevo = cupo;
ALTER TABLE grupo DROP COLUMN cupo;
ALTER TABLE grupo RENAME COLUMN cupo_nuevo TO cupo;

-- Un programa sin cupo anotado usaba 30. Se escribe, para que siga igual ahora que
-- «sin cupo» significa que no tiene límite.
UPDATE programa SET parametros = json_set(parametros, '$.cupo', 30)
WHERE ',' || herramientas || ',' LIKE '%,cupos,%' AND json_extract(parametros, '$.cupo') IS NULL;
