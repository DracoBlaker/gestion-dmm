-- Versión 0.15.0: el lugar es de la actividad y ya no se escribe en cada fecha.
-- Una fecha que fue en otra parte conserva el suyo en actividad_fecha.lugar.

ALTER TABLE actividad ADD COLUMN lugar TEXT;
