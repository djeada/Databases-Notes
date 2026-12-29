-- The four orders that the note on aggregate functions adds to the small shop, and its view.
INSERT INTO orders VALUES
    (104, 3, '2025-01-13', 'completed'), (105, 2, '2025-01-15', 'completed'),
    (106, 1, '2025-01-15', 'open'), (107, 3, '2025-01-18', 'cancelled');
INSERT INTO order_items VALUES
    (104, 1, 20, 1, 2500), (105, 1, 30, 1, 1800), (105, 2, 10, 1, 1500),
    (106, 1, 20, 1, 2500), (107, 1, 10, 3, 1500);
CREATE VIEW january AS
SELECT o.order_id, c.name, o.order_date, o.status, SUM(i.quantity * i.unit_price_cents) AS cents
FROM orders AS o
JOIN customers AS c ON c.customer_id = o.customer_id
JOIN order_items AS i ON i.order_id = o.order_id
GROUP BY o.order_id, c.name;
