-- Writes the file orders.csv of this folder into the folder where the examples run.
.mode list
.headers on
.separator ","
.once orders.csv
SELECT o.order_id, o.order_date, c.name AS customer, c.email, p.title,
       printf('%.2f', i.unit_price_cents / 100.0) AS price, i.quantity AS copies
FROM order_items AS i JOIN orders AS o USING (order_id)
     JOIN customers AS c USING (customer_id) JOIN products AS p USING (product_id)
ORDER BY o.order_id, i.line_number;
