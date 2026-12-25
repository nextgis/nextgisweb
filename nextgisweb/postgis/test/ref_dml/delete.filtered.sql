DELETE FROM "public"."features"
WHERE
    id = :id_1 AND (
        name <> 'hidden'
    );
