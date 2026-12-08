"""Starter content: 4 subjects x 4 questions, each with tests and a working reference solution."""
import itertools
import sqlite3
from datetime import timedelta
from typing import Any, Dict, List

from sqlmodel import Session, select

from .models import Course, ExamResult, InterviewSession, Mentor, MentorSlot, Question, Setting, Subject, now


def _valid_parens(n: int) -> List[str]:  # brute force, independent of the reference solution
    out = []
    for combo in itertools.product("()", repeat=2 * n):
        depth = 0
        for ch in combo:
            depth += 1 if ch == "(" else -1
            if depth < 0:
                break
        else:
            if depth == 0:
                out.append("".join(combo))
    return out


def T(args, expected, edge=False, hidden=False, sql=None):
    t = {"args": args, "expected": expected, "edge": edge, "hidden": hidden}
    if sql:
        t["setup_sql"] = sql
    return t


COURSES = [
    ("Data Structures & Algorithms", "Problem solving with arrays, recursion, dynamic programming and graphs.", "🧩",
     [("Arrays & Strings", "Hashing, two pointers, sliding window, in-place array work."),
      ("Recursion", "Base cases, divide and conquer, backtracking."),
      ("Dynamic Programming", "Overlapping subproblems, memoisation, tabulation."),
      ("Graphs", "Traversal, shortest paths, cycle detection.")]),
    ("Python Programming", "Everyday Python: text handling, dictionaries, lists and data processing.", "🐍",
     [("Strings & Text", "String methods, counting, grouping and normalising text."),
      ("Collections & Data Processing", "Lists, sets, dicts and records: dedupe, group, merge.")]),
    ("SQL & Databases", "Write SQL queries against a relational database (SQLite).", "🗄️",
     [("SQL Querying", "SELECT, WHERE, JOIN, GROUP BY and subqueries."),
      ("SQL Aggregation", "Totals, ranking, top-N per group and correlated subqueries.")]),
]

LINE = {f"n{i}": [f"n{i + 1}"] for i in range(1999)}
LINE["n1999"] = []
CHAIN = {f"n{i}": {f"n{i + 1}": 1} for i in range(499)}
CHAIN["n499"] = {}

QUESTIONS: List[Dict[str, Any]] = [
    # ---- Arrays & Strings
    dict(subject="Arrays & Strings", title="Two Sum", fn="two_sum", b=-1.5, a=1.0, depth=1,
         prompt="Given a list of integers `nums` and an integer `target`, return the indices `[i, j]` (with i < j) of the two numbers that add up to `target`. Exactly one solution exists.\n\nExample: two_sum([2, 7, 11, 15], 9) -> [0, 1]",
         starter="def two_sum(nums, target):\n    # your code here\n    pass\n",
         tests=[T([[2, 7, 11, 15], 9], [0, 1]), T([[3, 2, 4], 6], [1, 2]), T([[3, 3], 6], [0, 1], edge=True),
                T([[-1, -2, -3, -4, -5], -8], [2, 4], hidden=True)],
         ref="def two_sum(nums, target):\n    seen = {}\n    for i, x in enumerate(nums):\n        if target - x in seen:\n            return [seen[target - x], i]\n        seen[x] = i\n    return []\n"),
    dict(subject="Arrays & Strings", title="Valid Palindrome", fn="is_palindrome", b=-1.0, a=1.0,
         prompt="Return True if the string `s` reads the same forwards and backwards after removing every non-alphanumeric character and ignoring case.\n\nExample: is_palindrome(\"A man, a plan, a canal: Panama\") -> True",
         starter="def is_palindrome(s):\n    # your code here\n    pass\n",
         tests=[T(["A man, a plan, a canal: Panama"], True), T(["race a car"], False), T([""], True, edge=True),
                T(["0P"], False, edge=True, hidden=True)],
         ref="def is_palindrome(s):\n    t = [c.lower() for c in s if c.isalnum()]\n    return t == t[::-1]\n"),
    dict(subject="Arrays & Strings", title="Longest Substring Without Repeating Characters", fn="length_of_longest_substring", b=0.2, a=1.2, depth=1,
         prompt="Return the length of the longest substring of `s` that contains no repeated character.\n\nExample: length_of_longest_substring(\"abcabcbb\") -> 3",
         starter="def length_of_longest_substring(s):\n    # your code here\n    pass\n",
         tests=[T(["abcabcbb"], 3), T(["bbbbb"], 1), T(["pwwkew"], 3), T([""], 0, edge=True), T(["dvdf"], 3, edge=True),
                T(["abcdefghij" * 3000], 10, hidden=True)],
         ref="def length_of_longest_substring(s):\n    last = {}\n    start = best = 0\n    for i, c in enumerate(s):\n        if c in last and last[c] >= start:\n            start = last[c] + 1\n        last[c] = i\n        best = max(best, i - start + 1)\n    return best\n"),
    dict(subject="Arrays & Strings", title="Product of Array Except Self", fn="product_except_self", b=0.8, a=1.3, depth=1, patterns={"max_loop_depth": 1},
         prompt="Return a list `out` where `out[i]` is the product of every element of `nums` except `nums[i]`. Do not use division and aim for O(n) time.\n\nExample: product_except_self([1, 2, 3, 4]) -> [24, 12, 8, 6]",
         starter="def product_except_self(nums):\n    # your code here\n    pass\n",
         tests=[T([[1, 2, 3, 4]], [24, 12, 8, 6]), T([[-1, 1, 0, -3, 3]], [0, 0, 9, 0, 0]), T([[2, 3]], [3, 2], edge=True),
                T([[1] * 3000], [1] * 3000, hidden=True)],
         ref="def product_except_self(nums):\n    n = len(nums)\n    out = [1] * n\n    p = 1\n    for i in range(n):\n        out[i] = p\n        p *= nums[i]\n    p = 1\n    for i in range(n - 1, -1, -1):\n        out[i] *= p\n        p *= nums[i]\n    return out\n"),
    # ---- Recursion
    dict(subject="Recursion", title="Factorial", fn="factorial", b=-1.8, a=1.0, patterns={"recursion": True},
         prompt="Write a recursive function that returns n! for a non-negative integer `n`.\n\nExample: factorial(5) -> 120",
         starter="def factorial(n):\n    # your code here\n    pass\n",
         tests=[T([0], 1, edge=True), T([1], 1), T([5], 120), T([10], 3628800), T([20], 2432902008176640000, hidden=True)],
         ref="def factorial(n):\n    return 1 if n <= 1 else n * factorial(n - 1)\n"),
    dict(subject="Recursion", title="Fibonacci", fn="fib", b=-0.8, a=1.1, patterns={"recursion": True},
         prompt="Return the n-th Fibonacci number (fib(0)=0, fib(1)=1). Your solution must stay fast for n up to 40.\n\nExample: fib(10) -> 55",
         starter="def fib(n):\n    # your code here\n    pass\n",
         tests=[T([0], 0, edge=True), T([1], 1, edge=True), T([10], 55), T([30], 832040), T([40], 102334155, hidden=True)],
         ref="def fib(n, memo={}):\n    if n < 2:\n        return n\n    if n not in memo:\n        memo[n] = fib(n - 1, memo) + fib(n - 2, memo)\n    return memo[n]\n"),
    dict(subject="Recursion", title="Generate Parentheses", fn="generate_parentheses", b=0.3, a=1.2, compare="sorted", patterns={"recursion": True},
         prompt="Return every valid combination of `n` pairs of parentheses (any order).\n\nExample: generate_parentheses(2) -> [\"(())\", \"()()\"]",
         starter="def generate_parentheses(n):\n    # your code here\n    pass\n",
         tests=[T([1], ["()"]), T([2], ["(())", "()()"]), T([3], _valid_parens(3)), T([4], _valid_parens(4), hidden=True)],
         ref="def generate_parentheses(n):\n    res = []\n    def go(s, o, c):\n        if len(s) == 2 * n:\n            res.append(s)\n            return\n        if o < n:\n            go(s + '(', o + 1, c)\n        if c < o:\n            go(s + ')', o, c + 1)\n    go('', 0, 0)\n    return res\n"),
    dict(subject="Recursion", title="Permutations", fn="permutations", b=0.9, a=1.3, compare="sorted", patterns={"recursion": True},
         secondary=[("Arrays & Strings", 0.2)],
         prompt="Return all permutations of a list of distinct integers `nums` (any order).\n\nExample: permutations([0, 1]) -> [[0, 1], [1, 0]]",
         starter="def permutations(nums):\n    # your code here\n    pass\n",
         tests=[T([[1, 2, 3]], [list(p) for p in itertools.permutations([1, 2, 3])]), T([[0, 1]], [[0, 1], [1, 0]]),
                T([[1]], [[1]], edge=True), T([[1, 2, 3, 4]], [list(p) for p in itertools.permutations([1, 2, 3, 4])], hidden=True)],
         ref="def permutations(nums):\n    res = []\n    def go(cur, rest):\n        if not rest:\n            res.append(cur)\n            return\n        for i in range(len(rest)):\n            go(cur + [rest[i]], rest[:i] + rest[i + 1:])\n    go([], nums)\n    return res\n"),
    # ---- Dynamic Programming
    dict(subject="Dynamic Programming", title="Climbing Stairs", fn="climb_stairs", b=-1.0, a=1.0, depth=1,
         prompt="You can climb 1 or 2 steps at a time. Return the number of distinct ways to climb `n` stairs. It must run fast for n = 45.\n\nExample: climb_stairs(5) -> 8",
         starter="def climb_stairs(n):\n    # your code here\n    pass\n",
         tests=[T([1], 1, edge=True), T([2], 2), T([5], 8), T([45], 1836311903, hidden=True)],
         ref="def climb_stairs(n):\n    a, b = 1, 1\n    for _ in range(n - 1):\n        a, b = b, a + b\n    return b\n"),
    dict(subject="Dynamic Programming", title="House Robber", fn="rob", b=0.0, a=1.2, depth=1,
         prompt="Each house holds some money, but you cannot rob two adjacent houses. Return the maximum amount you can rob from the list `nums`.\n\nExample: rob([2, 7, 9, 3, 1]) -> 12",
         starter="def rob(nums):\n    # your code here\n    pass\n",
         tests=[T([[1, 2, 3, 1]], 4), T([[2, 7, 9, 3, 1]], 12), T([[]], 0, edge=True), T([[5]], 5, edge=True), T([[2, 1, 1, 2]], 4, hidden=True)],
         ref="def rob(nums):\n    a = b = 0\n    for x in nums:\n        a, b = b, max(b, a + x)\n    return b\n"),
    dict(subject="Dynamic Programming", title="Coin Change", fn="coin_change", b=0.9, a=1.3, depth=2, secondary=[("Arrays & Strings", 0.2)],
         prompt="Given coin denominations `coins` and a target `amount`, return the fewest coins needed to make the amount, or -1 if it is impossible.\n\nExample: coin_change([1, 2, 5], 11) -> 3",
         starter="def coin_change(coins, amount):\n    # your code here\n    pass\n",
         tests=[T([[1, 2, 5], 11], 3), T([[2], 3], -1), T([[1], 0], 0, edge=True), T([[186, 419, 83, 408], 6249], 20, hidden=True)],
         ref="def coin_change(coins, amount):\n    INF = amount + 1\n    dp = [0] + [INF] * amount\n    for a in range(1, amount + 1):\n        for c in coins:\n            if c <= a and dp[a - c] + 1 < dp[a]:\n                dp[a] = dp[a - c] + 1\n    return dp[amount] if dp[amount] != INF else -1\n"),
    dict(subject="Dynamic Programming", title="Longest Common Subsequence", fn="lcs", b=1.4, a=1.4, depth=2,
         prompt="Return the length of the longest common subsequence of strings `a` and `b`.\n\nExample: lcs(\"abcde\", \"ace\") -> 3",
         starter="def lcs(a, b):\n    # your code here\n    pass\n",
         tests=[T(["abcde", "ace"], 3), T(["abc", "abc"], 3), T(["abc", "def"], 0, edge=True), T(["", "abc"], 0, edge=True),
                T(["ab" * 300 + "c", "ab" * 300 + "c"], 601, hidden=True)],
         ref="def lcs(a, b):\n    m, n = len(a), len(b)\n    dp = [[0] * (n + 1) for _ in range(m + 1)]\n    for i in range(m):\n        for j in range(n):\n            dp[i + 1][j + 1] = dp[i][j] + 1 if a[i] == b[j] else max(dp[i][j + 1], dp[i + 1][j])\n    return dp[m][n]\n"),
    # ---- Graphs
    dict(subject="Graphs", title="Number of Islands", fn="num_islands", b=-0.2, a=1.2, secondary=[("Recursion", 0.3)],
         prompt="`grid` is a 2D list of 1s (land) and 0s (water). Return the number of islands (groups of land connected horizontally or vertically).\n\nExample: num_islands([[1,1,0],[0,1,0],[0,0,1]]) -> 2",
         starter="def num_islands(grid):\n    # your code here\n    pass\n",
         tests=[T([[[1, 1, 0], [0, 1, 0], [0, 0, 1]]], 2), T([[[0]]], 0, edge=True), T([[[1, 1, 1], [1, 1, 1]]], 1), T([[]], 0, edge=True),
                T([[[1 if (r + c) % 2 == 0 else 0 for c in range(60)] for r in range(60)]], 1800, hidden=True)],
         ref="def num_islands(grid):\n    if not grid:\n        return 0\n    R, C = len(grid), len(grid[0])\n    seen = set()\n    count = 0\n    for r in range(R):\n        for c in range(C):\n            if grid[r][c] == 1 and (r, c) not in seen:\n                count += 1\n                stack = [(r, c)]\n                seen.add((r, c))\n                while stack:\n                    x, y = stack.pop()\n                    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):\n                        nx, ny = x + dx, y + dy\n                        if 0 <= nx < R and 0 <= ny < C and grid[nx][ny] == 1 and (nx, ny) not in seen:\n                            seen.add((nx, ny))\n                            stack.append((nx, ny))\n    return count\n"),
    dict(subject="Graphs", title="Shortest Path (BFS)", fn="shortest_path", b=0.3, a=1.2,
         prompt="`graph` maps each node (string) to a list of neighbours. Return the minimum number of edges from `start` to `end`, or -1 if `end` is unreachable.\n\nExample: shortest_path({\"A\": [\"B\"], \"B\": []}, \"A\", \"B\") -> 1",
         starter="def shortest_path(graph, start, end):\n    # your code here\n    pass\n",
         tests=[T([{"A": ["B", "C"], "B": ["D"], "C": ["D"], "D": ["E"], "E": []}, "A", "E"], 3), T([{"A": ["B"]}, "A", "A"], 0, edge=True),
                T([{"A": ["B"], "B": [], "C": []}, "A", "C"], -1), T([LINE, "n0", "n1999"], 1999, hidden=True)],
         ref="from collections import deque\n\ndef shortest_path(graph, start, end):\n    if start == end:\n        return 0\n    seen = {start}\n    q = deque([(start, 0)])\n    while q:\n        node, d = q.popleft()\n        for nb in graph.get(node, []):\n            if nb == end:\n                return d + 1\n            if nb not in seen:\n                seen.add(nb)\n                q.append((nb, d + 1))\n    return -1\n"),
    dict(subject="Graphs", title="Course Schedule", fn="can_finish", b=0.9, a=1.3,
         prompt="There are `num_courses` courses (0..n-1). `prerequisites[i] = [a, b]` means you must take b before a. Return True if every course can be finished (no cycle).\n\nExample: can_finish(2, [[1, 0], [0, 1]]) -> False",
         starter="def can_finish(num_courses, prerequisites):\n    # your code here\n    pass\n",
         tests=[T([2, [[1, 0]]], True), T([2, [[1, 0], [0, 1]]], False), T([1, []], True, edge=True),
                T([4, [[1, 0], [2, 1], [3, 2]]], True), T([3, [[0, 1], [1, 2], [2, 0]]], False, hidden=True)],
         ref="from collections import deque\n\ndef can_finish(num_courses, prerequisites):\n    indeg = [0] * num_courses\n    adj = [[] for _ in range(num_courses)]\n    for a, b in prerequisites:\n        adj[b].append(a)\n        indeg[a] += 1\n    q = deque(i for i in range(num_courses) if indeg[i] == 0)\n    done = 0\n    while q:\n        x = q.popleft()\n        done += 1\n        for y in adj[x]:\n            indeg[y] -= 1\n            if indeg[y] == 0:\n                q.append(y)\n    return done == num_courses\n"),
    dict(subject="Graphs", title="Dijkstra Shortest Paths", fn="dijkstra", b=1.5, a=1.4,
         prompt="`graph` maps each node to a dict of {neighbour: positive weight}. Return a dict of shortest distances from `source` to every node; unreachable nodes get -1.\n\nExample: dijkstra({\"A\": {\"B\": 2}, \"B\": {}}, \"A\") -> {\"A\": 0, \"B\": 2}",
         starter="def dijkstra(graph, source):\n    # your code here\n    pass\n",
         tests=[T([{"A": {"B": 1, "C": 4}, "B": {"C": 2, "D": 5}, "C": {"D": 1}, "D": {}}, "A"], {"A": 0, "B": 1, "C": 3, "D": 4}),
                T([{"A": {"B": 2}, "B": {}, "E": {}}, "A"], {"A": 0, "B": 2, "E": -1}, edge=True),
                T([CHAIN, "n0"], {f"n{i}": i for i in range(500)}, hidden=True)],
         ref="import heapq\n\ndef dijkstra(graph, source):\n    dist = {n: -1 for n in graph}\n    dist[source] = 0\n    pq = [(0, source)]\n    while pq:\n        d, u = heapq.heappop(pq)\n        if d > dist[u]:\n            continue\n        for v, w in graph[u].items():\n            nd = d + w\n            if dist[v] == -1 or nd < dist[v]:\n                dist[v] = nd\n                heapq.heappush(pq, (nd, v))\n    return dist\n"),
]



FIXTURE = """CREATE TABLE departments (id INTEGER PRIMARY KEY, name TEXT);
CREATE TABLE employees (id INTEGER PRIMARY KEY, name TEXT, dept_id INTEGER, salary INTEGER, manager_id INTEGER);
CREATE TABLE orders (id INTEGER PRIMARY KEY, employee_id INTEGER, amount INTEGER, order_date TEXT);
INSERT INTO departments VALUES (1,'Engineering'),(2,'Sales'),(3,'HR');
INSERT INTO employees VALUES (1,'Asha',1,120,NULL),(2,'Ben',1,100,1),(3,'Chen',1,90,1),(4,'Dina',2,80,NULL),(5,'Eli',2,70,4),(6,'Farah',3,60,NULL),(7,'Gus',2,70,4);
INSERT INTO orders VALUES (1,4,200,'2024-01-05'),(2,5,150,'2024-01-20'),(3,5,50,'2024-02-02'),(4,7,300,'2024-02-10'),(5,4,100,'2024-02-15');
"""
FIXTURE2 = """CREATE TABLE departments (id INTEGER PRIMARY KEY, name TEXT);
CREATE TABLE employees (id INTEGER PRIMARY KEY, name TEXT, dept_id INTEGER, salary INTEGER, manager_id INTEGER);
CREATE TABLE orders (id INTEGER PRIMARY KEY, employee_id INTEGER, amount INTEGER, order_date TEXT);
INSERT INTO departments VALUES (1,'Design'),(2,'Support'),(3,'Legal'),(4,'Ops');
INSERT INTO employees VALUES (1,'Zed',1,150,NULL),(2,'Yan',1,150,1),(3,'Xia',2,95,NULL),(4,'Wes',2,88,3),(5,'Vic',3,130,NULL),(6,'Uma',3,70,5),(7,'Tia',2,95,3);
INSERT INTO orders VALUES (1,3,500,'2024-03-01'),(2,4,100,'2024-03-02'),(3,3,250,'2024-03-09'),(4,6,75,'2024-04-01'),(5,4,100,'2024-04-03');
"""


def _rows(setup: str, sql: str):  # expected rows for hidden SQL tests, computed with an independent sqlite run
    conn = sqlite3.connect(":memory:")
    conn.executescript(setup)
    return [list(r) for r in conn.execute(sql).fetchall()]


SQL_STARTER = "def {fn}(conn):\n    # conn is an open sqlite3 connection (see the schema on the left)\n    cur = conn.execute(\"SELECT 1\")\n    return cur.fetchall()\n"
_Q = {
    "high": "SELECT name FROM employees WHERE salary > 85 ORDER BY name",
    "head": "SELECT d.name, COUNT(*) FROM departments d JOIN employees e ON e.dept_id = d.id GROUP BY d.id ORDER BY d.name",
    "noord": "SELECT name FROM employees e WHERE NOT EXISTS (SELECT 1 FROM orders o WHERE o.employee_id = e.id) ORDER BY name",
    "sales": "SELECT e.name, SUM(o.amount) AS total FROM employees e JOIN orders o ON o.employee_id = e.id GROUP BY e.id ORDER BY total DESC, e.name",
    "second": "SELECT MAX(salary) FROM employees WHERE salary < (SELECT MAX(salary) FROM employees)",
    "top": "SELECT d.name, e.name, e.salary FROM employees e JOIN departments d ON d.id = e.dept_id WHERE e.salary = (SELECT MAX(salary) FROM employees x WHERE x.dept_id = e.dept_id) ORDER BY d.name, e.name",
}


def _sqlq(subject, title, fn, b, a, prompt, key, visible, edge_hint=False):
    ref = f"def {fn}(conn):\n    return conn.execute(\n        \"{_Q[key]}\"\n    ).fetchall()\n"
    tests = [T([], visible)] + [T([], _rows(FIXTURE2, _Q[key]), hidden=True, sql=FIXTURE2)]
    return dict(subject=subject, title=title, fn=fn, b=b, a=a, prompt=prompt, starter=SQL_STARTER.format(fn=fn), tests=tests,
                ref=ref, setup=FIXTURE)


QUESTIONS += [
    # ---- Python Programming
    dict(subject="Strings & Text", title="Count Vowels", fn="count_vowels", b=-1.8, a=1.0,
         prompt="Return how many vowels (a, e, i, o, u, in either case) the string `s` contains.\n\nExample: count_vowels(\"Hello World\") -> 3",
         starter="def count_vowels(s):\n    # your code here\n    pass\n",
         tests=[T(["Hello World"], 3), T([""], 0, edge=True), T(["rhythm"], 0, edge=True), T(["AEIOU"], 5),
                T(["The quick brown fox jumps over the lazy dog"], 11, hidden=True)],
         ref="def count_vowels(s):\n    return sum(1 for c in s.lower() if c in 'aeiou')\n"),
    dict(subject="Strings & Text", title="Word Frequency", fn="word_freq", b=-0.8, a=1.1,
         prompt="Return a dict mapping each lowercase word in `text` to how many times it appears. A word is a run of letters a-z (case-insensitive); every other character separates words.\n\nExample: word_freq(\"Hello, hello!\") -> {\"hello\": 2}",
         starter="def word_freq(text):\n    # your code here\n    pass\n",
         tests=[T(["the cat and the hat"], {"the": 2, "cat": 1, "and": 1, "hat": 1}), T(["Hello, hello!"], {"hello": 2}),
                T([""], {}, edge=True), T(["It's a dog's life, a dog's life!"], {"it": 1, "s": 3, "a": 2, "dog": 2, "life": 2}, hidden=True)],
         ref="import re\n\ndef word_freq(text):\n    out = {}\n    for w in re.findall(r'[a-z]+', text.lower()):\n        out[w] = out.get(w, 0) + 1\n    return out\n"),
    dict(subject="Strings & Text", title="Group Anagrams", fn="group_anagrams", b=0.3, a=1.2, compare="sorted",
         prompt="Group the words that are anagrams of each other. Return a list of groups (any order); sort the words inside each group alphabetically.\n\nExample: group_anagrams([\"eat\", \"tea\", \"bat\"]) -> [[\"bat\"], [\"eat\", \"tea\"]]",
         starter="def group_anagrams(words):\n    # your code here\n    pass\n",
         tests=[T([["eat", "tea", "tan", "ate", "nat", "bat"]], [["ate", "eat", "tea"], ["bat"], ["nat", "tan"]]), T([[]], [], edge=True),
                T([["a"]], [["a"]], edge=True),
                T([["listen", "silent", "enlist", "google", "gogole"]], [["enlist", "listen", "silent"], ["gogole", "google"]], hidden=True)],
         ref="def group_anagrams(words):\n    groups = {}\n    for w in words:\n        groups.setdefault(''.join(sorted(w)), []).append(w)\n    return [sorted(g) for g in groups.values()]\n"),
    dict(subject="Collections & Data Processing", title="Remove Duplicates, Keep Order", fn="dedupe", b=-1.3, a=1.0, depth=1,
         prompt="Return a new list with duplicates removed, keeping the first occurrence of each item and the original order.\n\nExample: dedupe([1, 2, 2, 3, 1]) -> [1, 2, 3]",
         starter="def dedupe(items):\n    # your code here\n    pass\n",
         tests=[T([[1, 2, 2, 3, 1]], [1, 2, 3]), T([["a", "b", "a"]], ["a", "b"]), T([[]], [], edge=True),
                T([[i % 50 for i in range(2000)]], list(range(50)), hidden=True)],
         ref="def dedupe(items):\n    seen = set()\n    out = []\n    for x in items:\n        if x not in seen:\n            seen.add(x)\n            out.append(x)\n    return out\n"),
    dict(subject="Collections & Data Processing", title="Group Records By Key", fn="group_by", b=-0.2, a=1.2,
         prompt="`records` is a list of dicts. Return a dict that maps each value of `record[key]` to the list of records with that value, keeping their original order.\n\nExample: group_by([{\"n\": 1, \"t\": \"x\"}, {\"n\": 2, \"t\": \"x\"}], \"t\") -> {\"x\": [{\"n\": 1, \"t\": \"x\"}, {\"n\": 2, \"t\": \"x\"}]}",
         starter="def group_by(records, key):\n    # your code here\n    pass\n",
         tests=[T([[{"name": "a", "team": "x"}, {"name": "b", "team": "y"}, {"name": "c", "team": "x"}], "team"],
                  {"x": [{"name": "a", "team": "x"}, {"name": "c", "team": "x"}], "y": [{"name": "b", "team": "y"}]}),
                T([[], "team"], {}, edge=True),
                T([[{"id": 1, "k": "p"}, {"id": 2, "k": "q"}, {"id": 3, "k": "p"}, {"id": 4, "k": "p"}], "k"],
                  {"p": [{"id": 1, "k": "p"}, {"id": 3, "k": "p"}, {"id": 4, "k": "p"}], "q": [{"id": 2, "k": "q"}]}, hidden=True)],
         ref="def group_by(records, key):\n    out = {}\n    for r in records:\n        out.setdefault(r[key], []).append(r)\n    return out\n"),
    dict(subject="Collections & Data Processing", title="Merge Intervals", fn="merge_intervals", b=0.8, a=1.3, depth=1,
         prompt="Merge all overlapping intervals (touching intervals such as [1,4] and [4,5] also merge). Return the merged intervals sorted by start.\n\nExample: merge_intervals([[1,3],[2,6],[8,10]]) -> [[1,6],[8,10]]",
         starter="def merge_intervals(intervals):\n    # your code here\n    pass\n",
         tests=[T([[[1, 3], [2, 6], [8, 10], [15, 18]]], [[1, 6], [8, 10], [15, 18]]), T([[[1, 4], [4, 5]]], [[1, 5]], edge=True),
                T([[]], [], edge=True), T([[[5, 6], [1, 2]]], [[1, 2], [5, 6]]),
                T([[[1, 10], [2, 3], [4, 8], [20, 25], [24, 30]]], [[1, 10], [20, 30]], hidden=True)],
         ref="def merge_intervals(intervals):\n    out = []\n    for s, e in sorted(intervals):\n        if out and s <= out[-1][1]:\n            out[-1][1] = max(out[-1][1], e)\n        else:\n            out.append([s, e])\n    return out\n"),
    # ---- SQL & Databases
    _sqlq("SQL Querying", "High Earners", "high_earners", -1.5, 1.0,
          "Return the names of employees earning more than 85, ordered by name. Each row has one column.\n\nTables: `departments(id, name)`, `employees(id, name, dept_id, salary, manager_id)`, `orders(id, employee_id, amount, order_date)`.",
          "high", [["Asha"], ["Ben"], ["Chen"]]),
    _sqlq("SQL Querying", "Headcount per Department", "dept_headcount", -0.3, 1.1,
          "Return `(department name, number of employees)` for every department that has at least one employee, ordered by department name.",
          "head", [["Engineering", 3], ["HR", 1], ["Sales", 3]]),
    _sqlq("SQL Querying", "Employees Without Orders", "no_orders", 0.3, 1.2,
          "Return the names of employees who have no rows in `orders`, ordered by name.",
          "noord", [["Asha"], ["Ben"], ["Chen"], ["Farah"]]),
    _sqlq("SQL Aggregation", "Sales Total per Employee", "sales_totals", 0.5, 1.2,
          "Return `(employee name, total order amount)` for employees who have orders, ordered by total descending and then by name.",
          "sales", [["Dina", 300], ["Gus", 300], ["Eli", 200]]),
    _sqlq("SQL Aggregation", "Second Highest Salary", "second_highest", 0.9, 1.3,
          "Return the second highest distinct salary as a single row with a single column.",
          "second", [[100]]),
    _sqlq("SQL Aggregation", "Top Earner per Department", "top_earner_per_dept", 1.4, 1.4,
          "For each department return `(department name, employee name, salary)` for the highest-paid employee. If several employees tie for the highest salary, return all of them. Order by department name, then employee name.",
          "top", [["Engineering", "Asha", 120], ["HR", "Farah", 60], ["Sales", "Dina", 80]]),
]


def _mark(db: Session, key: str) -> bool:
    row = db.get(Setting, "seeded")
    done = list(row.value) if row and row.value else []
    return key in done


def _set_mark(db: Session, key: str) -> None:
    row = db.get(Setting, "seeded") or Setting(key="seeded", value=[])
    row.value = list(row.value or []) + [key]
    db.add(row)
    db.flush()


def migrate_data(db: Session) -> None:
    """Runs on every start: attaches old subjects to a course and back-fills exam results."""
    orphans = db.exec(select(Subject).where(Subject.course_id == None)).all()  # noqa: E711
    if orphans:
        dsa = db.exec(select(Course).where(Course.name == COURSES[0][0])).first()
        if not dsa:
            dsa = Course(name=COURSES[0][0], description=COURSES[0][1], icon=COURSES[0][2])
            db.add(dsa)
            db.flush()
        for sub in orphans:
            sub.course_id = dsa.id
            db.add(sub)
        if not _mark(db, "course:" + COURSES[0][0]):
            _set_mark(db, "course:" + COURSES[0][0])
    dsa_course = db.exec(select(Course).where(Course.name == COURSES[0][0])).first()
    if dsa_course:  # sessions recorded before courses existed all belonged to the original DSA bank
        for sess in db.exec(select(InterviewSession).where(InterviewSession.course_id == None)).all():  # noqa: E711
            sess.course_id = dsa_course.id
            db.add(sess)
        db.flush()
    from . import services
    from .security import hash_password
    done = {r for r in db.exec(select(ExamResult.session_id)).all()}
    for sess in db.exec(select(InterviewSession).where(InterviewSession.status == "completed")).all():
        if sess.id not in done:
            services.compute_result(db, sess)
    # Ensure existing mentors have login credentials for the dedicated Mentor Portal (default: mentor123)
    for m in db.exec(select(Mentor)).all():
        changed = False
        if not m.email:
            slug = "".join(ch for ch in m.name.lower() if ch.isalnum()) or f"mentor{m.id}"
            m.email = f"{slug}@mentor.local"
            changed = True
        if not m.password_hash:
            m.password_hash = hash_password("mentor123")
            changed = True
        if changed:
            db.add(m)
    db.commit()


def _seed_mentors(db: Session) -> None:
    from .security import hash_password
    courses = {c.name: c.id for c in db.exec(select(Course)).all()}
    day0 = now().replace(hour=0, minute=0, second=0, microsecond=0)
    sample = [("Aarav Mehta", "aarav@mentor.local", "Senior backend engineer. Sample mentor: edit or replace in Admin > Mentors.",
               [courses.get("Data Structures & Algorithms"), courses.get("Python Programming")], [5, 10]),
              ("Priya Nair", "priya@mentor.local", "Data engineer and SQL coach. Sample mentor: edit or replace in Admin > Mentors.",
               [courses.get("SQL & Databases"), courses.get("Python Programming")], [7, 12])]
    for name, email, bio, cids, hours in sample:
        m = Mentor(name=name, email=email, password_hash=hash_password("mentor123"), bio=bio, course_ids=[c for c in cids if c])
        db.add(m)
        db.flush()
        for d in range(1, 6):
            for h in hours:
                for mins in (0, 30, 60, 90):
                    db.add(MentorSlot(mentor_id=m.id, start_at=day0 + timedelta(days=d, hours=h, minutes=mins), duration_min=30))


def seed(db: Session) -> None:
    by_subject = {}
    for cname, cdesc, icon, subjects in COURSES:
        key = "course:" + cname
        course = db.exec(select(Course).where(Course.name == cname)).first()
        if _mark(db, key) and course:
            continue
        if not course:
            course = Course(name=cname, description=cdesc, icon=icon)
            db.add(course)
            db.flush()
        for sname, sdesc in subjects:
            sub = db.exec(select(Subject).where(Subject.name == sname)).first()
            if not sub:
                sub = Subject(name=sname, description=sdesc, course_id=course.id)
                db.add(sub)
                db.flush()
            by_subject[sname] = sub.id
        names = {n for n, _ in subjects}
        for q in QUESTIONS:
            if q["subject"] not in names or db.exec(select(Question).where(Question.subject_id == by_subject[q["subject"]],
                                                                           Question.title == q["title"])).first():
                continue
            db.add(Question(
                subject_id=by_subject[q["subject"]], title=q["title"], prompt=q["prompt"], function_name=q["fn"],
                starter_code=q["starter"], difficulty=q["b"], discrimination=q["a"], test_cases=q["tests"],
                compare=q.get("compare", "exact"), approach_patterns=q.get("patterns", {}), setup_sql=q.get("setup", ""),
                reference_loop_depth=q.get("depth"), reference_solution=q["ref"],
                secondary=[{"subject_id": by_subject.get(n) or db.exec(select(Subject).where(Subject.name == n)).first().id, "lambda": lam}
                           for n, lam in q.get("secondary", [])]))
        _set_mark(db, key)
    if not _mark(db, "mentors") and not db.exec(select(Mentor)).first():
        _seed_mentors(db)
        _set_mark(db, "mentors")
    db.commit()
