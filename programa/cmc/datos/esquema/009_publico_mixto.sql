-- Versión 0.11.0: en cada tipo de público, las personas de otro país se cuentan aparte.
-- «mujeres» y «hombres» siguen siendo las demás: el total es la suma de las cinco cantidades.

ALTER TABLE actividad_publico ADD COLUMN extranjeras INTEGER;
ALTER TABLE actividad_publico ADD COLUMN extranjeros INTEGER;
