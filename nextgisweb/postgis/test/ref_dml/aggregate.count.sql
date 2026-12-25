SELECT
    count AS val,
    COUNT(*) AS count
FROM "public"."features"
WHERE
    id IS NOT NULL
    AND (
        geom IS NULL OR geometrytype(geom) = 'POINT' AND st_ndims(geom) = 2
    )
GROUP BY
    count
ORDER BY
    count ASC,
    val ASC NULLS FIRST
LIMIT :param_1;
