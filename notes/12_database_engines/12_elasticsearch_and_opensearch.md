# Elasticsearch and OpenSearch

A customer types "database history" into the search box of the bookshop. There is no book with this title. There is *A Short History of Databases and Database People*, and that is what he wants. There are also *Database Basics* and *History of Computing*, which are not quite wrong. A database that compares strings finds nothing here. A search engine has to do two things that the other notes do not talk about. It has to understand that "databases" is the same word as "database", and it has to say which of the hits is the best.

OpenSearch and Elasticsearch are servers built for this. They are siblings: OpenSearch [began as a copy](https://opensearch.org/faq/) of Elasticsearch 7.10.2, when the original left its open license. Elasticsearch has since [added an open one](https://www.elastic.co/blog/elasticsearch-is-open-source-again) again, and both build on the same library, Lucene. What this note shows has been run with OpenSearch 3.10. The ideas hold for both.

## Turning the text around

Such a server stores **documents**, pieces of JSON, in an **index**, which is roughly what a table is elsewhere. Everything goes over HTTP. The little module [`search.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/12_database_engines/search.py) sends the requests for us and prints the hits. We create an index with a field `title` and say that it contains English:

<!-- run: opensearch big -->
```python
from search import ask, search

title = {"type": "text", "analyzer": "english", "fields": {"exact": {"type": "keyword"}}}
ask("PUT", "/books", {"mappings": {"properties": {"title": title}}})

books = [
    "Database Basics",
    "SQL Practice",
    "History of Computing",
    "The Art of the Relational Database",
    "A Short History of Databases and Database People",
    "Cooking for Beginners",
]
for number, title in enumerate(books, 1):
    ask("PUT", f"/books/_doc/{number}", {"title": title})
ask("POST", "/books/_refresh")

search("books", "database history")
```
```text
0.6923     5  A Short History of Databases and Database People
0.5213     3  History of Computing
0.3510     1  Database Basics
0.2997     4  The Art of the Relational Database
```

The right book is at the top. How was it found? When a document arrives, an **analyzer** takes its text apart. We can watch it:

```python
def words(text):
    answer = ask("GET", "/books/_analyze", {"field": "title", "text": text})
    return [token["token"] for token in answer["tokens"]]

for title in books:
    print(words(title))
```
```text
['databas', 'basic']
['sql', 'practic']
['histori', 'comput']
['art', 'relat', 'databas']
['short', 'histori', 'databas', 'databas', 'peopl']
['cook', 'beginn']
```

Everything is in small letters, the endings are gone, and so are words like *the* and *of*. Whether the results look like English does not matter. All that matters is that "database" and "databases" become the same thing, for the question passes through the same analyzer. Then the server turns the table around and notes for each word in which documents it occurs, and how often:

```python
index = {}
for number, title in enumerate(books, 1):
    for word in words(title):
        index.setdefault(word, {}).setdefault(number, 0)
        index[word][number] += 1

print("databas:", index["databas"])
print("histori:", index["histori"])
```
```text
databas: {1: 1, 4: 1, 5: 2}
histori: {3: 1, 5: 1}
```

This is the **inverted index**. It answers the question with two lookups and never touches the books about cooking, no matter how many there are. PostgreSQL has the same thing under the name [GIN](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/10_specialized_index_structures.md#pieces-of-text). Finding is therefore not the difference. The difference is what follows.

## Which one is the best?

Four books contain one of the words. The numbers in front of them are their scores, and they are not a secret of the engine. The formula is called **BM25**, and it can be calculated by hand. It adds up one contribution for each word of the question, and each contribution is a product of two factors.

The first says how rare the word is. If $n$ of $N$ documents contain it, then

$$
\text{idf}=\ln\left(1+\frac{N-n+0.5}{n+0.5}\right).
$$

"Database" is in 3 of our 6 books, which gives $\ln(1+3.5/3.5)=0.6931$. "History" is in 2 of 6, $\ln(1+4.5/2.5)=1.0296$. So the rarer word counts for half as much again.

The second factor says how much this document is about the word. If the word occurs $f$ times in it, and the document has $d$ words where the average is $a$, then

$$
\text{tf}=\frac{f}{f+1.2\cdot\left(0.25+0.75\cdot\frac{d}{a}\right)}.
$$

Let us take the winner. It has 5 words left after the analysis. All six books together have 16, so $a=16/6=2.667$, and the bracket is $0.25+0.75\cdot 1.875=1.65625$. Multiplied by 1.2 this makes 1.9875. "Databas" occurs twice, "histori" once:

$$
0.6931\cdot\frac{2}{2+1.9875}+1.0296\cdot\frac{1}{1+1.9875}=0.3477+0.3446=0.6923 .
$$

The engine says the same. So that nobody has to believe in a lucky coincidence, here is the same for all books in Python:

```python
import math

lengths = {number: len(words(title)) for number, title in enumerate(books, 1)}
average = sum(lengths.values()) / len(books)

def score(number, question):
    total = 0
    for word in words(question):
        found = index[word]
        rare = math.log(1 + (len(books) - len(found) + 0.5) / (len(found) + 0.5))
        often = found.get(number, 0)
        total += rare * often / (often + 1.2 * (0.25 + 0.75 * lengths[number] / average))
    return total

for number in (5, 3, 1, 4):
    print(f"{score(number, 'database history'):.4f}  {number}")
```
```text
0.6923  5
0.5213  3
0.3510  1
0.2997  4
```

All four agree to the last digit. If you ever wonder why a hit is where it is, the server will show this calculation for any document with `GET /books/_explain/5`.

![Left: the scores of the four hits, put together from the contributions of the two words. Right: the second factor against the number of occurrences, for titles of 2, 5 and 20 words](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/12_database_engines/12_elasticsearch_and_opensearch_score.svg)

The right side of the figure shows why the second factor is not just the number of occurrences. It never exceeds 1. The first occurrence brings a lot, the tenth almost nothing, so it does not help to write "database" fifty times into a description. And the longer the text, the less a single occurrence says about it. PostgreSQL's `ts_rank` uses [no information about the other documents](https://www.postgresql.org/docs/18/textsearch-controls.html#TEXTSEARCH-RANKING), so there a rare word counts no more than a common one. For a shop with 500 titles that is often good enough. For 100,000 descriptions and words of very different weight the difference can be felt.

## Text that is not text

The next step usually goes wrong. Somebody wants the book with exactly this title and uses the query `term`, which looks for a value as it is:

```python
search("books", "Database Basics", kind="term")
search("books", "Database Basics", kind="term", field="title.exact")
```
```text
nothing found
1.0000     1  Database Basics
```

In the index there are only `databas` and `basic`. There is no entry "Database Basics", and so nothing is found. For values that are to be compared, sorted or counted as a whole, there is the type **keyword**, which keeps them as they are. An order number, a status and a category belong there. Our title is stored in both ways, once as text and once under the name `title.exact`.

Typing errors need another trick. The word "databse" is not in the index, and no analyzer can guess it. With `fuzziness` the server also accepts words that differ in one or two letters:

```python
search("books", "databse")
search("books", "databse", fuzziness="AUTO")
```
```text
nothing found
0.2925     1  Database Basics
0.2897     5  A Short History of Databases and Database People
0.2498     4  The Art of the Relational Database
```

## The same shop, another order

Now to the real shop with its 500 titles. We load them twice, once into an index of one piece and once into one with five **shards**. A shard is a complete little search engine with a part of the documents, and shards can lie on different servers. That is how these systems grow. The question is the same both times:

```python
import csv

with open("big_shop/products.csv") as file:
    products = list(csv.DictReader(file))

for name, shards in (("one_piece", 1), ("five_shards", 5)):
    kind = {"type": "text", "analyzer": "english"}
    ask("PUT", f"/{name}", {
        "settings": {"number_of_shards": shards},
        "mappings": {"properties": {"title": kind}},
    })
    lines = []
    for row in products:
        lines += [{"index": {"_id": row["product_id"]}}, {"title": row["title"]}]
    ask("POST", f"/{name}/_bulk?refresh=true", lines)
    print(name)
    search(name, "history basics", options="size=7")
```
```text
one_piece
2.4752    50  History Basics
2.1505  1040  History Basics for Beginners
2.1505  2040  History Basics in Depth
1.9011  3040  History Basics Made Simple
1.9011  4040  History Basics, Second Edition
1.2537    10  Database Basics
1.2537    40  Algorithms Basics
five_shards
2.2950    50  History Basics
2.1370  3040  History Basics Made Simple
2.0506  1040  History Basics for Beginners
1.9866  2040  History Basics in Depth
1.7573  4040  History Basics, Second Edition
1.5254   140  History Practice
1.5254   540  History Puzzles
```

The best hit is the same, and then the orders differ. *History Basics Made Simple* has jumped from fourth place to second, past two shorter titles that fit better. Has the engine miscalculated? No, but it has calculated five times. Each shard knows only its own hundred books, and so its own $N$, $n$ and $a$. If by chance only a few titles with "history" have ended up in a shard, the word is rare there and counts for more. The scores are then compared as if they came from one calculation.

![The first places for the same question in one piece and in five shards, connected by lines that cross](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/12_database_engines/12_elasticsearch_and_opensearch_shards.svg)

With millions of documents the shares even out and nobody notices. With few documents one sees it, and usually during a demonstration. There are two remedies. One can ask the server to collect the numbers of all shards first, which costs one more round trip:

```python
search("five_shards", "history basics", options="size=5&search_type=dfs_query_then_fetch")
```
```text
2.4752    50  History Basics
2.1505  1040  History Basics for Beginners
2.1505  2040  History Basics in Depth
1.9011  4040  History Basics, Second Edition
1.9011  3040  History Basics Made Simple
```

Better still, do not split what is not large. One shard is [the default](https://docs.opensearch.org/latest/install-and-configure/configuring-opensearch/index-settings/), and the number cannot be changed later without building a new index.

## What surprises people who come from SQL

*It is stored, but it cannot be found.* A new document goes into a buffer and becomes visible to searches only with the next **refresh**, by default [once per second](https://docs.opensearch.org/latest/api-reference/index-apis/refresh/). If you ask for it by its number, it is there at once. We switch the automatic refresh off, so that the second does not run out while you read:

```python
ask("PUT", "/books/_settings", {"index": {"refresh_interval": "-1"}})
ask("PUT", "/books/_doc/10", {"title": "Gardening at Night"})
print("by number:", ask("GET", "/books/_doc/10")["found"])
search("books", "gardening")
ask("POST", "/books/_refresh")
search("books", "gardening")
```
```text
by number: True
nothing found
0.8370    10  Gardening at Night
```

A program that creates a book and then shows the list of books will not show the new one, at least now and then. In tests one uses `?refresh=true`. In production that would create a tiny file with every document, so one shows the new book from the answer instead.

*Half of it has worked.* Many documents are sent with one `_bulk` request. This is not a transaction:

```python
answer = ask("POST", "/books/_bulk?refresh=true", [
    {"index": {"_id": 11}}, {"title": "Trees", "published": "2025-01-10"},
    {"index": {"_id": 12}}, {"title": "Old Maps", "published": "unknown"},
    {"index": {"_id": 13}}, {"title": "New Maps", "published": "2025-03-01"},
])
for item in answer["items"]:
    reason = item["index"].get("error", {}).get("reason", "")
    print(item["index"]["_id"], item["index"]["status"], reason[:62])
```
```text
11 201
12 400 failed to parse field [published] of type [date] in document w
13 201
```

The request as a whole was answered with 200, everything in order. Only if you look into the answer do you see that one book is missing. So check the field `errors` after each bulk request.

The error itself is instructive as well. We have never said that `published` is a date. The server guessed it from the first document, and since then it holds. That is convenient until the first value is an exception. And a type that has been fixed stays fixed:

```python
answer = ask("PUT", "/books/_mapping", {"properties": {"published": {"type": "keyword"}}})
print(answer["error"]["reason"])
```
```text
mapper [published] cannot be changed from type [date] to [keyword]
```

To change it, one creates a new index and copies everything. So define the **mapping** before the first document, and forbid guessing with `"dynamic": "strict"`. Programs should ask not for `books_1` but for an alias `books`, which can be pointed to the new index in one step.

*An update is a new document.* The files of the index are never changed. If the stock of a book is updated fifty times, there are fifty dead versions beside the live one, until the server merges its files:

```python
for stock in range(50):
    ask("POST", "/one_piece/_update/20?refresh=true", {"doc": {"stock": stock}})
print(ask("GET", "/one_piece/_stats/docs")["_all"]["total"]["docs"])
```
```text
{'count': 500, 'deleted': 50}
```

That sounds like [PostgreSQL](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/03_postgresql.md#two-numbers-on-every-row), but it weighs more here, for the whole document is analyzed and indexed again even if only one number has changed. A number that changes with each sale does not belong in a search index.

## Not the original

There are no transactions over several documents, no foreign keys and no joins as in SQL. So the books live in PostgreSQL or MySQL, and the search engine holds a copy that can be rebuilt at any time. This is the most important rule for its use, and it raises the question of how the copy stays up to date.

The obvious way is to let the program write to both. It fails when the program dies between the two, or when two changes arrive in a different order in the two places. Then the old price is in the search forever. A better way is to write the intention to change the index in the same transaction as the book, into an [outbox](https://github.com/djeada/Databases-Notes/blob/main/notes/04_acid_properties_and_transactions/02_atomicity.md#the-mail-that-cannot-be-taken-back), and to have a second program carry it over. A change may then be transferred twice, but it is not lost. And because errors happen anyway, somebody compares both sides at night. The page of the book itself, the price and the stock always come from the original.

Do you need it at all? If the search box covers some thousands of titles, PostgreSQL with full-text search and [`pg_trgm`](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/10_specialized_index_structures.md#pieces-of-text) finds the same books, and there is no copy that could be out of date. A search server pays off when the order of the hits earns money, when there are many languages, synonyms, suggestions while typing and counts per category, or when billions of log lines are to be searched. Then it wants a cluster of at least three nodes, a lot of memory, and somebody who knows it.

A server to play with starts with the [compose file](https://github.com/djeada/Databases-Notes/blob/main/scripts/opensearch/docker-compose.yml) in this repository. It has no password, so its ports are bound to `127.0.0.1` and can be reached from this computer only. Leave it like that.

## Questions

<details>
<summary>1. A seller writes "database database database database database" as the title of a cookbook. How much does he gain compared to a book with the title "Database", if 100 of 10,000 books contain the word and the average title has 5 words?</summary>

The first factor is the same for both. The second is $5/(5+1.2\cdot(0.25+0.75\cdot 1))=5/6.2=0.81$ for the five words and $1/(1+1.2\cdot(0.25+0.75\cdot 0.2))=1/1.48=0.68$ for the honest title. He gains 19% for five times the shouting, and with any second word in the question he loses, because his title does not contain it.
</details>

<details>
<summary>2. What is the contribution of a word that is in every document? And what does that mean for removing words like "the"?</summary>

With $n=N$ the first factor is $\ln(1+0.5/(N+0.5))$, which for 10,000 documents is 0.00005. Such words have practically no influence on the order. They can be left in the index, where they cost some space and time, and then a search for "The Who" still finds something. Our analyzer has removed them, and with it that search would look for "who" only.
</details>

<details>
<summary>3. The search shows a book for 25 dollars, and in the cart it costs 27. Is that an error?</summary>

It is what one has to expect from a copy, for a second or for as long as the transfer is late. It becomes an error if the cart trusts the search. The price for the order has to be read in the transaction that places the order. How late the copy is should be measured, and an alarm should go off if it is minutes.
</details>

<details>
<summary>4. Two employees correct the description of the same book in the search index at the same time. Is one of the changes lost?</summary>

If both read the document, change it and write it back, the later one wins, as in the [lost update](https://github.com/djeada/Databases-Notes/blob/main/notes/07_concurrency_control/01_shared_vs_exclusive_locks.md). The server offers a protection. Each document has a sequence number, and a write with `?if_seq_no=549&if_primary_term=1` is refused with status 409 if the number has changed in the meantime.
</details>
