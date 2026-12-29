# Database Design Quiz

Notes: [Data Models](https://github.com/djeada/Databases-Notes/blob/main/notes/01_introduction_to_databases/04_data_models.md), [Requirements Analysis: What Must the Database Remember?](https://github.com/djeada/Databases-Notes/blob/main/notes/02_database_design/01_requirements_analysis.md), [Normalization: Every Fact in One Place](https://github.com/djeada/Databases-Notes/blob/main/notes/02_database_design/02_normalization.md), [Denormalization: Storing Something Twice on Purpose](https://github.com/djeada/Databases-Notes/blob/main/notes/02_database_design/03_denormalization.md), [Indexing Strategies: Design for a Specific Query](https://github.com/djeada/Databases-Notes/blob/main/notes/02_database_design/04_indexing_strategies.md), [Data Integrity: Rules That Keep the Data True](https://github.com/djeada/Databases-Notes/blob/main/notes/02_database_design/05_data_integrity.md)

Find out what the shop has to remember, put each fact in one place, and let the database refuse what cannot be true. The tables are those of the bookshop: `customers`, `products`, `orders` and `order_items`.

#### Q. The shop keeps a single table `sales` with one row per order and book, and every row repeats the customer's email address. Alice's new address is written only into the row of order 102. What has happened, and what is the cure?

* [x] An update anomaly; store the address once, in `customers`
* [ ] A deletion anomaly; mark old rows instead of removing them
* [ ] An insertion anomaly; allow `NULL` in the column `email`
* [ ] A lost update; run the change at Serializable isolation

> **Explanation:** The address is written down three times, and the change reached one of the three places. A query for customer 1 now returns two addresses, and nothing in the table says which one is newer. With the address in `customers`, a new one is a change of one row, and every order shows it through the customer's number.

#### Q. In the same single table `sales`, Bob's only order is cancelled and its row is deleted. What else does the shop lose?

* [ ] The primary key of the other rows
* [x] Bob's name and email address
* [ ] All other orders of the same day
* [ ] Nothing, a primary key prevents that

> **Explanation:** This is a deletion anomaly. The only place that knew Bob was the row of his order. The counterpart is the insertion anomaly: a new book cannot be written down until somebody orders it. Both disappear when customers, books and orders have tables of their own.

#### Q. A column `books` holds lists such as `'10x2, 20x1'`, which means two copies of book 10 and one of book 20. Why is `WHERE books LIKE '%10%'` a bad way to find the orders with book 10?

* [ ] It misses every order in which book 10 comes second
* [ ] `LIKE` stops reading the list at the first comma
* [ ] `LIKE` gives exact results only with an index
* [x] It also finds ten copies of another book, `'20x10'`

> **Explanation:** For the database the cell is a piece of text and not a list of books. In first normal form each book gets a row of its own in `order_items`, with the number and the quantity in separate columns. Then `WHERE product_id = 10` finds the right rows and `sum(quantity)` works too.

#### Q. A date has a year, a month and a day in it. Does the column `order_date DATE` violate first normal form?

* [ ] Yes, it needs three separate columns
* [ ] Yes, unless the date is stored as text
* [x] No, the shop uses it as one value
* [ ] No, normal forms apply only to keys

> **Explanation:** What counts as one value depends on what you do with it. First normal form is about several facts in one cell, such as a list of books that you want to search. A date is one fact, even though a function can take the month out of it.

#### Q. You search 1.8 million order lines and find no title that belongs to two different book numbers. Is "the title determines the book" now a rule of the shop?

* [x] No, a second edition next month may have the same title
* [ ] Yes, 1.8 million rows without a counterexample prove it
* [ ] Yes, if the same query finds nothing next week either
* [ ] No, because a text column can never determine a number

> **Explanation:** Data can disprove a dependency and never prove one. In the four rows of the small shop a name belongs to one customer; in the big shop several customers share a name. Whether a dependency holds is a question for the owner.

#### Q. `order_items` has the primary key `(order_id, line_number)`. Somebody adds the column `order_date` to it. Which is the lowest normal form that the table now violates?

* [ ] First normal form
* [x] Second normal form
* [ ] Third normal form
* [ ] Boyce-Codd normal form

> **Explanation:** The date depends on `order_id` alone, which is only a part of the key. Second normal form forbids that. An order with five lines would store its date five times, and one of them could be wrong. The date belongs in `orders`.

#### Q. The table `orders(order_id, customer_id, customer_name)` has the key `order_id`. What does third normal form ask for?

* [x] Move `customer_name` to the table `customers`
* [ ] Add `customer_name` to the primary key
* [ ] Copy `customer_name` to `order_items` as well
* [ ] Replace `customer_id` by `customer_name`

> **Explanation:** The name depends on the customer, and the customer on the order. This detour over a column that is not a key is what third normal form forbids. Each table should hold facts about its own key, and a join brings the name back for the page of an order.

#### Q. `products` has a `price_cents`, and `order_items` has a `unit_price_cents`. In the shop both are 1500 for book 10. Is the second column redundant?

* [ ] No, but a trigger must keep both columns equal
* [x] No, it records what the customer paid on that day
* [ ] Yes, third normal form removes it from the lines
* [ ] Yes, it only saves the join with `products`

> **Explanation:** Two columns repeat a fact only if they must be the same forever. If book 10 goes up to 17 dollars, an invoice for order 101 that is calculated with today's price shows 59 dollars, although Alice paid 55. The price in the line is a fact of its own.

#### Q. The number `customer_id` alone identifies a customer. What is the pair `(customer_id, email)`?

* [ ] A candidate key
* [ ] A foreign key
* [x] A superkey
* [ ] A partial key

> **Explanation:** The pair identifies a customer, but it contains more than is needed: without the address it still does. Such a set is a superkey. A candidate key is one from which nothing can be left out, here `customer_id` and also `email`, which is unique.

#### Q. Customers get advice. In `advice(customer, topic, adviser)` the key is `(customer, topic)`, and every adviser knows exactly one topic. Which is the lowest normal form that this table violates?

* [ ] Second normal form
* [ ] Third normal form
* [x] Boyce-Codd normal form
* [ ] Fourth normal form

> **Explanation:** The adviser determines the topic, but the adviser is not a key. Third normal form lets this pass because `topic` is part of a key. Boyce-Codd normal form does not: whatever determines something must be a key or contain one. Otherwise an `UPDATE` can give one adviser two topics.

#### Q. The table `advice` is cut into `advisers(adviser, topic)` with the key `adviser`, and `advised(customer, adviser)`. Which rule can no key check any more?

* [ ] An adviser knows exactly one topic
* [ ] An adviser appears only once in `advisers`
* [ ] A customer has the same adviser only once
* [x] A customer has only one adviser for each topic

> **Explanation:** The customer now stands in one table and the topic in the other, so Alice can get two advisers for SQL. The cut loses no rows, but it does not preserve this dependency. If you need both rules, keep the topic in the table and guard it with a foreign key over `(adviser, topic)`.

#### Q. Alice reads two languages and likes three subjects, and the two lists have nothing to do with each other. How many rows does she need in one table `(customer, language, subject)`, and how many in two separate tables?

* [ ] 3 rows, and 5 in two tables
* [ ] 5 rows, and 6 in two tables
* [x] 6 rows, and 5 in two tables
* [ ] 6 rows, and 6 in two tables

> **Explanation:** Every language needs a row with every subject, which makes $2 \cdot 3 = 6$ rows. Two tables need $2 + 3 = 5$. A third language costs three rows in the first design and one in the second. Fourth normal form asks for the cut, but only if the lists are really independent.

#### Q. The four rows of `sales` are cut into `placed(order_id, customer_id)` and `bought(customer_id, product_id, copies)`. A join over `customer_id` returns seven rows. What has been lost?

* [x] The knowledge which purchase belongs to which order
* [ ] Three of the original rows, which must be loaded again
* [ ] Nothing, a `DISTINCT` in the join removes the surplus
* [ ] The rule that every order has exactly one customer

> **Explanation:** Alice's two orders are combined with all three of her purchases, and three of these combinations never happened. Too many rows are a loss too, because nobody can tell the true ones from the false ones. `DISTINCT` does not help, since the false rows are all different.

#### Q. You cut one table into two. Which condition guarantees that a join gives back exactly the old rows?

* [ ] Each column of the old table is in one of the parts
* [ ] Both parts have as many rows as the old table
* [ ] No column of the old table occurs in both parts
* [x] The common columns are a key of at least one part

> **Explanation:** `purchases` and `people` share `customer_id`, which is the key of `people`, so each purchase finds exactly one person. That all columns are still there is not enough: `placed` and `bought` have them all and return seven rows instead of four.

#### Q. Suppliers may deliver certain books to certain branches. Allowed are `(Lee, 10, North)`, `(Lee, 20, South)` and `(Rao, 10, South)`. You store only the three tables of pairs and join them. Which triple appears that nobody has allowed?

* [ ] `(Rao, 20, North)`
* [x] `(Lee, 10, South)`
* [ ] `(Rao, 10, North)`
* [ ] `(Lee, 20, North)`

> **Explanation:** The pairs (Lee, 10), (Lee, South) and (10, South) all exist, each from a different triple, and the join puts them together. Fifth normal form asks whether a table of triples may be replaced by its pairs. Here it may not.

#### Q. The big shop has a million orders and all useful indexes. For which page does a stored copy, such as a column with the total of each order, save the most work?

* [x] The ten largest orders of all time
* [ ] One order with its books and its customer
* [ ] The name and the address of one customer
* [ ] The seven orders of Alice, newest first

> **Explanation:** The size of an order is written down nowhere, so PostgreSQL has to add up 1.8 million lines: 16,578 pages, against 13 with a stored total and an index on it. One order with its books costs 16 pages, and 4 with a copy. A copy pays when you search, sort or add up by something that no table contains.

#### Q. Order 102 has a stored total of 2,400 cents. Program A adds a line for 2,500 and program B at the same moment one for 1,800. Each inserts its line, adds up all lines that it sees, and writes the sum into `orders`. A commits first, after B has already added up. Which total is stored in PostgreSQL at Read Committed?

* [ ] 2,400
* [x] 4,200
* [ ] 4,900
* [ ] 6,700

> **Explanation:** B could not see A's line, because A had not committed when B added up. B then waits for the row of the order and writes $2400 + 1800 = 4200$ over A's 4,900. The real sum is 6,700. No statement failed, and nobody gets a message.

#### Q. Two programs may add lines to the same order at the same moment. Which statement keeps the stored total right in PostgreSQL, without any other precaution?

* [x] `UPDATE orders SET total_cents = total_cents + 1800 WHERE order_id = 102;`
* [ ] `UPDATE orders SET total_cents = 4200 WHERE order_id = 102 AND total_cents < 4200;`
* [ ] `UPDATE orders SET total_cents = (SELECT sum(quantity * unit_price_cents) FROM order_items WHERE order_id = 102) WHERE order_id = 102;`
* [ ] `UPDATE orders SET total_cents = 4200 WHERE order_id = 102;`

> **Explanation:** An `UPDATE` that adds the difference works with the latest version of the row, even if it had to wait for another program. A sum that was calculated before the wait does not contain the other line. The alternative is to lock the order with `SELECT ... FOR UPDATE` before touching its lines.

#### Q. For the sake of an index each line should also carry the day of its order. How can the database itself make sure that the copy never differs from `orders.order_date`?

* [ ] With a `CHECK` that looks the day up in `orders`
* [ ] With a generated column that reads it from `orders`
* [ ] With a `UNIQUE` over `(order_id, order_date)` in the lines
* [x] With a foreign key over `(order_id, order_date)`

> **Explanation:** The foreign key refers to a unique pair in `orders`, so a line with another day is refused, and `ON UPDATE CASCADE` carries a correction over. A `CHECK` in PostgreSQL may not contain a subquery, and a generated column sees only its own row. That makes it right for the price of a line, `quantity * unit_price_cents`.

#### Q. `settings` refers to `customers` with `ON DELETE CASCADE`, and `reviews` with `ON DELETE SET NULL`. Carol has settings and one review but no orders. What is left after her row in `customers` is deleted?

* [ ] Her settings, without a customer
* [x] Her review, without a customer
* [ ] Her settings and her review
* [ ] Neither settings nor review

> **Explanation:** `CASCADE` deletes the row that refers to her, `SET NULL` keeps it and empties the reference. That fits the meaning: nobody misses the settings, but a review is worth something without its author. The column of the reference must allow `NULL` for this.

#### Q. Alice has settings (`ON DELETE CASCADE`) and two orders, whose foreign key has no `ON DELETE` clause. What does `DELETE FROM customers WHERE customer_id = 1;` do?

* [ ] It fails, but her settings are already gone
* [ ] It deletes Alice, her settings and her orders
* [ ] It deletes Alice and leaves two orders of nobody
* [x] It fails, and her settings are still there

> **Explanation:** Without a clause the deletion is refused as long as an order refers to her, and a statement that fails takes back everything it has done. That is the right setting for orders, which have to be kept for the accounts. To forget a customer with orders, remove the name and the address and keep the row.

#### Q. In SQLite a foreign key is declared `DEFERRABLE INITIALLY DEFERRED`. In one transaction you insert an order line, then the order that it refers to, and then you commit. What happens?

* [ ] The first `INSERT` fails, since the order is missing
* [x] All of it succeeds, the check happens at `COMMIT`
* [ ] The `COMMIT` fails, since the sequence was wrong
* [ ] It succeeds, and would do so without the order too

> **Explanation:** A deferred constraint is checked at the end of the transaction. In between the line may be without an order. If the order never came, the `COMMIT` would fail. PostgreSQL knows the same words; MySQL checks foreign keys at once.

#### Q. The table of sign-ups for a reading evening has `UNIQUE (evening_id, seat)`. Whoever is on the waiting list has `NULL` in `seat`. How many people can wait for the same evening in PostgreSQL, MySQL and SQLite?

* [ ] Nobody, `UNIQUE` implies `NOT NULL`
* [ ] One, a second `NULL` is a duplicate
* [ ] As many as there are seats
* [x] Any number, two `NULL`s do not collide

> **Explanation:** `NULL` means "not known", and two unknown values are not regarded as equal. So each seat can be given away once, and the waiting list has no limit. The same friendliness is a trap where a value should be there: then add `NOT NULL`.

#### Q. Before it creates an account, the website looks whether the email address is already in use. Why does the table still need `UNIQUE (email)`?

* [x] Two requests can both look before either of them inserts
* [ ] A constraint is always faster than a `SELECT` with an index
* [ ] A `SELECT` cannot see rows of transactions that have ended
* [ ] Without it the foreign key in `orders` could not be created

> **Explanation:** Between the look and the insert another process can do the same thing. The website is also not the only program that writes: there are imports and people with a console. The constraint is checked for every insert, whoever makes it. The look before is still good for a friendly message.

#### Q. In SQLite the shop's column is `stock INTEGER NOT NULL CHECK (stock >= 0)`, and the table is not `STRICT`. What happens to a product with the stock `'many'`?

* [ ] It is refused because `'many'` is not a number
* [ ] It is stored with the stock 0
* [x] It is stored with the text `'many'`
* [ ] It is stored with `NULL` as the stock

> **Explanation:** In SQLite the type of a column is a preference, not a rule. A text that does not look like a number stays a text, and since any text counts as greater than any number, even the `CHECK` lets it through. A `STRICT` table refuses it, and so does PostgreSQL.

#### Q. A model can be conceptual, logical or physical. Which sentence belongs to the physical one?

* [ ] An order belongs to exactly one customer
* [x] There is an index on `orders.customer_id`
* [ ] `orders` has a column `customer_id`, a foreign key
* [ ] The shop knows a customer by the email address

> **Explanation:** The conceptual model says what is true in the business, the logical one which tables express it, and the physical one how it lies in the files. An index can be added on any afternoon without a change to the tables or to a query. What an order is cannot.

#### Q. The table `settings` uses `customer_id` as its primary key and at the same time as a foreign key to `customers`. How many rows of settings can Alice have?

* [ ] Exactly one
* [x] None or one
* [ ] One or more
* [ ] Any number

> **Explanation:** A key cannot occur twice, so there cannot be a second row. But nothing demands that there is a first one: Alice may never have told the shop which language she wants. If every customer needed settings, the columns could stand in `customers` as `NOT NULL`.

#### Q. An order lists several books, and a book occurs in several orders. Where does the shop write down which book is in which order?

* [ ] In a column `product_ids` of `orders`
* [ ] In a column `order_id` of `products`
* [x] In a table with one row per order and book
* [ ] In one column for each book in `orders`

> **Explanation:** There is no room on either side, because the number of partners is not known. The relationship gets a table of its own, `order_items`. It is also the only right place for facts about the pair: how many copies, and at which price.

#### Q. The owner says that every order lists at least one book. The tables of the shop have all their foreign keys. What happens to an order without lines?

* [ ] The foreign key of `order_items` refuses it
* [ ] The primary key of `order_items` refuses it
* [x] It is stored, since no rule speaks about it
* [ ] It is stored, but no query can return it

> **Explanation:** A foreign key can demand that a line belongs to an order. It cannot demand that an order has a line. Such a rule needs a second, deferred foreign key from the order to its first line, or a transaction that every program goes through.

#### Q. "The page of an evening must be fast." Which version of this sentence can be tested before the opening?

* [ ] All queries behind the page use an index, and none reads a whole table
* [ ] The page is at least as fast as the pages of comparable bookshops
* [ ] On average the page takes less than 200 ms on a normal working day
* [x] With 50,000 customers and 10 requests per second, 95 of 100 requests take under 200 ms

> **Explanation:** A requirement that can be measured names the size of the data, the load, a limit and a share of the requests. An average hides the slow ones, and "normal" is not a number. Whether an index is used is a means and not what the visitor notices.

#### Q. In PostgreSQL 100,000 calendars were sold at 19.99 dollars. `SELECT sum(price)` returns `1.9998366e+06`, which is 836.60 dollars too much. Which type does the column have?

* [x] `real`
* [ ] `numeric(10, 2)`
* [ ] `integer`, in cents
* [ ] `money`

> **Explanation:** A `real` keeps a binary number with about six decimal digits, and 19.99 has no exact form in it. Each single price looks right, and the errors add up. Money is counted, not measured: store whole cents in an integer or use `numeric`. Both return exactly 1,999,000 dollars here.

#### Q. Alice orders at 20:30 in New York. What does PostgreSQL keep in a column of the type `timestamptz`?

* [ ] The time 20:30 and the name `America/New_York`
* [ ] The time 20:30 and the offset of five hours
* [ ] The time 20:30, and the zone of the server
* [x] The moment in UTC, and no time zone at all

> **Explanation:** In spite of its name the type stores no zone. It converts to UTC when storing and to the zone of the reader when showing, so an accountant in Berlin sees 02:30 on the next day. That is right for things that have happened. For a future event store the local time and the name of the zone.

#### Q. PostgreSQL has `email` as `UNIQUE`, and `alice@example.com` is stored. How many of these three are accepted as new addresses: `'Alice@example.com'`, `'alice@example.com '` (with a space at the end) and `'alice@example.com'`?

* [ ] None
* [ ] One
* [x] Two
* [ ] Three

> **Explanation:** `UNIQUE` compares the texts exactly, so a capital letter or a space makes a new address, and Alice has three accounts. Decide on one form and let the database guard it, for example with `CREATE UNIQUE INDEX one_account ON customers (lower(trim(email)));`.

#### Q. In PostgreSQL `parcels` has a foreign key over `(order_id, order_date)` to `orders`. There is no order 999. What happens to a parcel with the values `(999, NULL)`?

* [x] It is accepted, since one column of the key is empty
* [ ] It is refused, since there is no order with this number
* [ ] It is refused, since a foreign key never allows `NULL`
* [ ] It is accepted, and the order 999 is created with it

> **Explanation:** By default a foreign key over several columns is not checked as soon as one of them is `NULL`. `MATCH FULL` forbids the half-empty key. The simplest protection is `NOT NULL` on both columns, and to leave it out only where you can say what the gap means.

#### Q. The four tables of the shop are created in PostgreSQL with their primary keys, foreign keys and the `UNIQUE` email address, but without any `CREATE INDEX`. Which search has no index to use?

* [ ] The customer with the address `bob@example.com`
* [ ] The order with the number 103
* [ ] The lines of the order 103
* [x] The orders of the customer 2

> **Explanation:** Primary keys and `UNIQUE` bring an index, because the database could not check them otherwise, and `(order_id, line_number)` begins with the order. A foreign key brings none in PostgreSQL and SQLite; MySQL creates one. Without it, deleting a customer reads all orders as well.

#### Q. The column `came` shall record who really appeared at a reading evening. Which definition also gives the right answer on the day before the evening?

* [ ] `came BOOLEAN NOT NULL DEFAULT false`
* [ ] `came BOOLEAN NOT NULL DEFAULT true`
* [x] `came BOOLEAN`, with `NULL` until it is known
* [ ] `came TEXT NOT NULL DEFAULT ''`

> **Explanation:** There are three answers: yes, no, and not known yet. With `DEFAULT false` everybody has already failed to come on the day before. This is one of the cases in which you can say in one sentence what the gap means, and then `NULL` is the honest value.
