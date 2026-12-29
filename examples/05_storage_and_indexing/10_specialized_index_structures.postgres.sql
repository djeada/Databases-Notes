-- The bookings of 20 reading rooms: three years, every day, six periods of two hours.
CREATE TABLE room_bookings (
    room_id     INTEGER NOT NULL,
    during      TSRANGE NOT NULL,
    customer_id INTEGER NOT NULL
);

INSERT INTO room_bookings
SELECT room,
       tsrange(day + make_interval(hours => hour), day + make_interval(hours => hour + 2)),
       1 + (room * 7919 + hour * 31 + extract(doy FROM day)::integer) % 50000
FROM generate_series(1, 20) AS room,
     generate_series(TIMESTAMP '2023-01-01', '2025-12-31', '1 day') AS day,
     generate_series(9, 19, 2) AS hour;

VACUUM ANALYZE room_bookings;

-- Loads the table orders into the memory of the server, so that the plans of the note
-- say "shared hit" for its pages, whatever was read before.
CREATE EXTENSION pg_prewarm;
SELECT pg_prewarm('orders');
