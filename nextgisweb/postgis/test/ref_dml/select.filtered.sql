SELECT
    id AS id,
    name AS fld_0
FROM "public"."features"
WHERE
    id IS NOT NULL
    AND (
        name <> 'hidden'
    )
    AND (
        geom IS NULL OR geometrytype(geom) = 'POINT' AND st_ndims(geom) = 2
    )
ORDER BY
    id;
