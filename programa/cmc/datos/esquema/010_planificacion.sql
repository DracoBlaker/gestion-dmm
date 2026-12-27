-- Versión 0.13.0: actividades en planificación.
-- Una planificada todavía no se ha hecho: no entra en los informes ni se le piden fotos.
-- «clase» dice qué es: una actividad, un proyecto por iniciar u otra cosa.

ALTER TABLE actividad ADD COLUMN clase TEXT NOT NULL DEFAULT 'actividad' CHECK (clase IN ('actividad', 'proyecto', 'otro'));
ALTER TABLE actividad ADD COLUMN planificada INTEGER NOT NULL DEFAULT 0 CHECK (planificada IN (0, 1));
