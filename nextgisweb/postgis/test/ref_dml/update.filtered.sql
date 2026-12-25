UPDATE "public"."features" SET name = :name
WHERE
    id = :id_1 AND (
        name <> 'hidden'
    );
