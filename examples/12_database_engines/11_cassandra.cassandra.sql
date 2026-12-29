-- The products of the small bookshop. There are no foreign keys and no CHECK in Cassandra.
CREATE TABLE products (product_id int PRIMARY KEY, title text, price_cents int, stock int);
INSERT INTO products (product_id, title, price_cents, stock) VALUES (10, 'Database Basics', 1500, 5);
INSERT INTO products (product_id, title, price_cents, stock) VALUES (20, 'SQL Practice', 2500, 1);
INSERT INTO products (product_id, title, price_cents, stock) VALUES (30, 'History of Computing', 1800, 0);
