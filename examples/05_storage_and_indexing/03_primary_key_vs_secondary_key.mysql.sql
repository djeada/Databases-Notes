-- The first 250,000 orders four times, each time with another key of the customer.
CREATE TABLE customer_keys (number INT PRIMARY KEY, uuid BINARY(16) NOT NULL, email VARCHAR(100) NOT NULL);
INSERT INTO customer_keys SELECT customer_id, UNHEX(LEFT(SHA2(email, 256), 32)), email FROM customers;

CREATE TABLE by_number (order_id INT PRIMARY KEY, customer INT NOT NULL, order_date DATE NOT NULL,
                        status VARCHAR(20) NOT NULL, KEY (customer));
CREATE TABLE by_big_number (order_id INT PRIMARY KEY, customer BIGINT NOT NULL, order_date DATE NOT NULL,
                            status VARCHAR(20) NOT NULL, KEY (customer));
CREATE TABLE by_uuid (order_id INT PRIMARY KEY, customer BINARY(16) NOT NULL, order_date DATE NOT NULL,
                      status VARCHAR(20) NOT NULL, KEY (customer));
CREATE TABLE by_email (order_id INT PRIMARY KEY, customer VARCHAR(100) NOT NULL, order_date DATE NOT NULL,
                       status VARCHAR(20) NOT NULL, KEY (customer));

INSERT INTO by_number SELECT order_id, number, order_date, status
FROM orders JOIN customer_keys ON number = customer_id WHERE order_id <= 250000 ORDER BY order_id;
INSERT INTO by_big_number SELECT order_id, number, order_date, status
FROM orders JOIN customer_keys ON number = customer_id WHERE order_id <= 250000 ORDER BY order_id;
INSERT INTO by_uuid SELECT order_id, uuid, order_date, status
FROM orders JOIN customer_keys ON number = customer_id WHERE order_id <= 250000 ORDER BY order_id;
INSERT INTO by_email SELECT order_id, email, order_date, status
FROM orders JOIN customer_keys ON number = customer_id WHERE order_id <= 250000 ORDER BY order_id;

ANALYZE TABLE by_number, by_big_number, by_uuid, by_email;
