# Requirements Analysis: What Must the Database Remember?

The owner of the bookshop has an idea. "We want to have reading evenings. An author comes, we put chairs between the shelves, and people sign up on our website. That can't be difficult."

It is not difficult. An hour later there are two tables, and the first evening has four sign-ups:

<!-- run: sqlite -->
```sql
CREATE TABLE first_evenings (evening_id INTEGER PRIMARY KEY, title TEXT, evening_date TEXT);
CREATE TABLE first_signups (evening_id INTEGER, name TEXT);

INSERT INTO first_evenings VALUES (1, 'An Evening with SQL', '2025-02-07');
INSERT INTO first_signups VALUES (1, 'Alice'), (1, 'Carol'), (1, 'Bob'), (1, 'Carol');
SELECT name FROM first_signups WHERE evening_id = 1;
```
```text
╭───────╮
│ name  │
╞═══════╡
│ Alice │
│ Carol │
│ Bob   │
│ Carol │
╰───────╯
```

Then the evening comes. Is Carol coming twice, or did she click twice, or are there two people called Carol? There are two chairs, because the room is really very small. Who gets them? Bob telephones in the afternoon and cannot come, so somebody deletes his line, and the next morning the owner asks how many people cancel at the last minute. Nobody knows, the line is gone. And if the author had fallen ill, to which address could the shop have written?

Not one of these is a programming error. Every statement ran. The tables have forgotten to remember something, because nobody had asked. This is what **requirements analysis** means: finding out what the database must know, and what it must refuse, before the first table exists.

![The four sign-ups of the first version with the question marks at the places where they are ambiguous: two lines Carol, no number of chairs, a deleted line for Bob, and no address anywhere](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/02_database_design/01_requirements_analysis_first.svg)

## Have the day told to you

The best question is not "what do you need?". People then answer with the solution that they imagine, a list with names. Ask instead: "Tell me about such an evening, from the first moment to the last." And at every sentence you ask on.

| She says | You ask | She answers |
|---|---|---|
| "Somebody signs up." | Anybody? Or only customers? | Only customers. We need the address. |
| "Then she has a chair." | How many chairs are there? | It depends. In the cellar two, upstairs twelve. |
| "And when it is full, it is full." | And if somebody cancels? | Oh. Then the next one should get the chair. |
| "Sometimes people cancel." | May they come back? | Of course, if there is room. |
| "In the evening I tick off the names." | What for? | I want to know who signs up and then stays away. |
| "And then it is over." | Do you look at old evenings again? | Yes, when I plan the next year. Also the ones that nobody wanted. |

Six sentences and six questions, and almost everything that had gone wrong has come up. Three habits help with asking. Ask about the exception ("and if not?"). Ask for the numbers ("how many at most?"). And ask everybody who has to do with it, not only the one who has ordered the work. The person who arranges the chairs knows other things from the one who pays for them. Those people are called **stakeholders**, and they will not always agree.

## From answers to tables

Now each answer can be turned into something that the database does by itself:

| Answer | Consequence |
|---|---|
| only customers, with an address | a sign-up refers to `customers`, and the name is not written down a second time |
| the number of chairs depends on the room | the chairs of an evening are data, not a number in the program |
| no chair for two people | a chair can occur once per evening |
| when it is full there is a waiting list | a sign-up may exist without a chair |
| who has cancelled may come back | a sign-up is not deleted but marked, and only the valid ones must be unique |
| who came? | three answers are possible: yes, no, and "not known yet" |

As a drawing, with the crow's feet from the note on [data models](https://github.com/djeada/Databases-Notes/blob/main/notes/01_introduction_to_databases/04_data_models.md):

![Customer, sign-up, evening and chair. A customer has none or many sign-ups, a sign-up has exactly one customer and one evening. An evening has one or many chairs. A sign-up has one chair or none, and a chair has one sign-up or none](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/02_database_design/01_requirements_analysis_model.svg)

And as tables:

```sql
CREATE TABLE evenings (
    evening_id INTEGER PRIMARY KEY,
    title      TEXT NOT NULL,
    starts_at  TEXT NOT NULL
);
CREATE TABLE seats (
    evening_id INTEGER NOT NULL REFERENCES evenings (evening_id),
    seat       INTEGER NOT NULL,
    PRIMARY KEY (evening_id, seat)
);
CREATE TABLE signups (
    signup_id    INTEGER PRIMARY KEY,
    evening_id   INTEGER NOT NULL REFERENCES evenings (evening_id),
    customer_id  INTEGER NOT NULL REFERENCES customers (customer_id),
    seat         INTEGER,                          -- NULL: on the waiting list
    cancelled_at TEXT,                             -- NULL: still valid
    came         INTEGER CHECK (came IN (0, 1)),   -- NULL: not known yet
    UNIQUE (evening_id, seat),
    FOREIGN KEY (evening_id, seat) REFERENCES seats (evening_id, seat),
    CHECK (cancelled_at IS NULL OR seat IS NULL)
);
CREATE UNIQUE INDEX one_valid_signup ON signups (evening_id, customer_id) WHERE cancelled_at IS NULL;

INSERT INTO evenings VALUES (1, 'An Evening with SQL', '2025-02-07 19:00'),
                            (2, 'Poems about Indexes', '2025-02-14 19:00');
INSERT INTO seats VALUES (1, 1), (1, 2), (2, 1), (2, 2);
```

There are more of them than an hour ago, and one may well ask whether a table for chairs is exaggerated. It would do to write `chairs = 2` in the row of the evening and let the program count before each sign-up. But then two people can sign up at the same moment, both programs count one, and three guests sit on two chairs. That is a [famous mistake](https://github.com/djeada/Databases-Notes/blob/main/notes/07_concurrency_control/04_double_booking_problem.md). With a row for each chair the database refuses the third guest by itself.

## Try to break it

A requirement is worth something when one can test it. For each answer of the owner we write down a case and what should happen in it, before we try. These are **acceptance cases**, and the most useful ones are those that must fail.

Alice and Carol take the two chairs. Carol clicks a second time. Bob tries a chair that is taken, then a third one that does not exist, and at last goes on the waiting list:

```sql
INSERT INTO signups (evening_id, customer_id, seat) VALUES (1, 1, 1), (1, 3, 2);
INSERT INTO signups (evening_id, customer_id) VALUES (1, 3);
INSERT INTO signups (evening_id, customer_id, seat) VALUES (1, 2, 2);
INSERT INTO signups (evening_id, customer_id, seat) VALUES (1, 2, 3);
INSERT INTO signups (evening_id, customer_id) VALUES (1, 2);
```
```text
Error: UNIQUE constraint failed: signups.evening_id, signups.customer_id
Error: UNIQUE constraint failed: signups.evening_id, signups.seat
Error: FOREIGN KEY constraint failed
```

Three refusals and three sign-ups, as agreed. Now Alice cancels, the first one on the waiting list moves up, and then Alice changes her mind:

```sql
UPDATE signups SET cancelled_at = '2025-02-06 15:10', seat = NULL WHERE evening_id = 1 AND customer_id = 1;

UPDATE signups SET seat = 1
WHERE signup_id = (SELECT min(signup_id) FROM signups
                   WHERE evening_id = 1 AND seat IS NULL AND cancelled_at IS NULL);

INSERT INTO signups (evening_id, customer_id) VALUES (1, 1);

SELECT s.signup_id, c.name, c.email, s.seat, s.cancelled_at
FROM signups AS s JOIN customers AS c ON c.customer_id = s.customer_id
WHERE s.evening_id = 1 ORDER BY s.signup_id;
```
```text
╭───────────┬───────┬───────────────────┬──────┬──────────────────╮
│ signup_id │ name  │       email       │ seat │   cancelled_at   │
╞═══════════╪═══════╪═══════════════════╪══════╪══════════════════╡
│         1 │ Alice │ alice@example.com │ NULL │ 2025-02-06 15:10 │
│         2 │ Carol │ carol@example.com │    2 │ NULL             │
│         3 │ Bob   │ bob@example.com   │    1 │ NULL             │
│         4 │ Alice │ alice@example.com │ NULL │ NULL             │
╰───────────┴───────┴───────────────────┴──────┴──────────────────╯
```

Bob has the chair of Alice, and Alice is on the waiting list with a new line. The old one is still there with the time of the cancellation, so the question of the next morning has an answer. And everybody has an address, in case the author falls ill.

The last case was hidden in half a sentence: "also the ones that nobody wanted". Nobody has signed up for the poems. Two programmers have written the report on how many have signed up for each evening, and the results differ:

```sql
SELECT e.title, count(*) AS signups_a, count(s.signup_id) AS signups_b
FROM evenings AS e
LEFT JOIN signups AS s ON s.evening_id = e.evening_id AND s.cancelled_at IS NULL
GROUP BY e.evening_id;
```
```text
╭─────────────────────┬───────────┬───────────╮
│        title        │ signups_a │ signups_b │
╞═════════════════════╪═══════════╪═══════════╡
│ An Evening with SQL │         3 │         3 │
│ Poems about Indexes │         1 │         0 │
╰─────────────────────┴───────────┴───────────╯
```

`count(*)` counts rows, and the [`LEFT JOIN`](https://github.com/djeada/Databases-Notes/blob/main/notes/03_sql/06_joins_subqueries_and_views.md) has made one for the evening without sign-ups, with nothing in it. Only the second column is right. If you test a report with evenings that were full, you will not notice this. Test with the empty one.

And `came`? If the column had been "yes or no" with "no" as the default, then on the day before the evening everybody would already have failed to come. *Not yet known* is an answer of its own, and the database has [a mark for it](https://github.com/djeada/Databases-Notes/blob/main/notes/04_acid_properties_and_transactions/03_consistency.md).

## "It must be fast"

"The page must be fast, and there will be a lot of people." This is not yet a requirement, because nobody can say afterwards whether it has been met. How many are a lot? The shop has data about that. These are the days with the most orders in three years:

<!-- run: postgres big -->
```sql
SELECT order_date, count(*) AS orders FROM orders GROUP BY order_date ORDER BY orders DESC LIMIT 3;

SELECT round(avg(n)) AS on_an_average_day, max(n) AS on_the_busiest FROM (
    SELECT count(*) AS n FROM orders GROUP BY order_date);
```
```text
 order_date | orders
------------+--------
 2025-12-16 |   2067
 2025-12-17 |   2062
 2025-12-14 |   2049
(3 rows)

 on_an_average_day | on_the_busiest
-------------------+----------------
               912 |           2067
(1 row)
```

The busiest days lie shortly before Christmas, with 2,067 orders, a little more than twice the average. That sounds like a lot and is one order every 21 seconds, if they come in the course of twelve hours. Let us be careful and assume that half of them come in a single hour, and that every buyer looks at 30 pages before. That makes

$$
\frac{2{,}067}{2}\cdot\frac{30}{3{,}600\ \text{s}}\approx 9\ \text{pages per second}.
$$

The two assumptions are guesses, but they stand on paper, and somebody can correct them.

Now the sentence can be put in a form that one can measure:

> With 50,000 customers and 200 evenings in the database, and with 10 requests per second, 95 of 100 requests for the page of an evening are answered within 200 milliseconds.

It has a size of the data, a load, a limit and a share. The share matters, because an average hides the slow ones. [Such a test](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/11_benchmarking_load_testing_and_capacity.md) can be run before the first evening. The time for one request is called **latency**, the number of requests per second **throughput**, and a system can be good at one and bad at the other.

Beside the speed, collect the questions themselves. *Who sits where on this evening?* is asked at every click, *which evenings is Alice coming to?* now and then, *how many cancel at the last minute?* once a year. This list of **access patterns** decides later which [indexes](https://github.com/djeada/Databases-Notes/blob/main/notes/02_database_design/04_indexing_strategies.md) the tables get, and if the data ever have to be spread over several servers, it decides how. It is much easier to make now than to guess it afterwards.

## What nobody mentions

Some things no owner of a shop says by herself, because they are obvious to her, or because she has never thought of them. So go through them with her:

| Subject | A question to ask | What it leads to |
|---|---|---|
| history | If the price of a ticket changes, what do old bookings show? | the price is stored [with the booking](https://github.com/djeada/Databases-Notes/blob/main/notes/02_database_design/05_data_integrity.md) |
| access | Who may see the list of guests? | roles and [rights](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/08_identity_authentication_and_access_control.md), and a page that shows each customer only her own data |
| deletion | A customer wants to be forgotten. What happens to her sign-ups? | names that can be [removed](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/10_auditing_compliance_and_data_governance.md) without losing the numbers |
| loss | How many hours of sign-ups may be lost if the server burns down? | how often a [backup](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/01_backup_and_recovery_strategies.md) is made |
| other systems | The publisher sends a list of guests. By what do we recognize our customers in it? | a key for the exchange, and a rule for lines that do not fit |
| repetition | The network fails while somebody signs up, and the browser sends it again. Once or twice? | a rule that makes the second harmless, here the index `one_valid_signup` |

The question about deletion is not a small thing. If the sign-ups disappear together with the customer, the statistics of last year change. If they stay, her name must not. That is a decision for the owner, and perhaps for a lawyer. It must not be made in passing by a programmer who writes `ON DELETE CASCADE`.

## Write down who decided what

People leave, and memories differ. A short list is enough:

| Rule | Decided by | Example that shows it |
|---|---|---|
| Waiting list in the order of signing up | owner, 14 January | Alice cancels, Bob moves up |
| Who cancels and comes back goes to the end | owner, 14 January | Alice, 6 February |
| Guests are recognized by their e-mail address | staff, 15 January | two customers called Carol |
| May one sign up a friend? | **open** | Alice wants to bring her sister |

The last line is the most valuable. An open question that stands in the list will be asked again. An open question that nobody has written down is decided by the tables. At present they say no, and somebody will take this for a rule of the shop.

Beware also of rules that come from the data. All evenings so far had one author. This does not mean that two are forbidden, only that it has not happened yet.

When do you stop asking? When you can fill the tables with a normal evening, an empty one, a full one and a cancelled one, and the owner looks at the result and says "yes, that's how it is". Then build it, small, and show it to her. She will say something new at once, because now she sees it. Not everything has to be in the first version. Reminders by e-mail can wait. Rules that keep wrong data out cannot, because wrong data stay when the program has long been corrected.

What happens if a table mixes facts about different things is the subject of the [next note](https://github.com/djeada/Databases-Notes/blob/main/notes/02_database_design/02_normalization.md).

## Questions

<details>
<summary>1. The owner now says: "Members of our book club may sign up a day earlier." Which questions do you ask before you change a table?</summary>

At least these. How does one become a member, and can one stop being one? Then the membership has a beginning and an end, and is not just a mark at the customer. Earlier than what: does each evening have a day on which signing up begins? What happens on that day if the members have already taken all the chairs? And who has to check it, the website or also the staff at the counter? The first answer will probably add a table, the second a column of `evenings`.

</details>

<details>
<summary>2. In the table <code>signups</code> the seat is set to <code>NULL</code> when somebody cancels. What would happen if the program forgot that?</summary>

The statement would fail. `CHECK (cancelled_at IS NULL OR seat IS NULL)` does not allow a cancelled sign-up with a chair. Without this rule the chair would stay occupied by somebody who does not come. `UNIQUE (evening_id, seat)` would then refuse to give it to Bob, and the shop would have an empty chair and a waiting list on the same evening.

</details>

<details>
<summary>3. "The system must be secure." Turn this into two sentences that can be tested.</summary>

For example: "A customer who is signed in and changes the number in the address of the page to that of another customer gets an error and not the data." And: "The account that the website uses for the database cannot delete tables and cannot read the table with the salaries." Both name somebody, an action and a result. One can try them out and write the attempt down as an acceptance case.

</details>

<details>
<summary>4. A colleague wants to begin with the choice of the product: "Let us first decide whether we take MongoDB or PostgreSQL." What is wrong with that order?</summary>

The choice should follow from the questions and rules, and these are not known yet. In our case the list has turned out to be full of rules between things: one chair for one guest, one valid sign-up for each customer and evening, no guest without an address. A relational database checks all of these. If the analysis had shown millions of loose notes with different fields, the answer might be different. Whoever starts with the product will find requirements that suit it.

</details>
