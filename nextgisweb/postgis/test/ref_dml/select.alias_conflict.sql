SELECT
    fld_fid AS id,
    id AS fld_0
FROM "public"."features"
WHERE
    fld_fid IS NOT NULL
    AND (
        geom IS NULL OR geometrytype(geom) = 'POINT' AND st_ndims(geom) = 2
    )
ORDER BY
    CASE WHEN TRUE THEN id END DESC,
    fld_fid;
