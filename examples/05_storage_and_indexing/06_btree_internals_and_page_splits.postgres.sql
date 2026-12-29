-- pageinspect shows a key as bytes, the lowest first: "d9 5d 06 00 00 00 00 00".
-- This function turns the first four of them into the integer that they stand for.
CREATE EXTENSION pageinspect;
CREATE EXTENSION pgstattuple;

CREATE FUNCTION btree_key(data TEXT) RETURNS INTEGER LANGUAGE SQL IMMUTABLE AS $$
    SELECT CASE WHEN data <> '' THEN
        ('x' || substr(b, 7, 2) || substr(b, 5, 2) || substr(b, 3, 2) || substr(b, 1, 2))::BIT(32)::INTEGER
    END
    FROM replace(data, ' ', '') AS b
$$;
