DELETE FROM "public"."features"
WHERE
    (
        name <> 'hidden'
    );
