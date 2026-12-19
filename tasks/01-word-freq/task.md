---
title: Word frequency
tags: easy, strings, hashing, sorting
time_limit: 5
---
Count word frequencies in a text and print the most frequent words.

A *word* is a maximal run of ASCII letters `A-Z` / `a-z`. Every other byte (digits, punctuation, apostrophes, whitespace, underscores) separates words. Words are case-insensitive: convert them to lowercase.

## Input

The first line contains only the integer `K` (1 ≤ K ≤ 1000). Everything after the first line is the text (ASCII, up to 4 MB, possibly empty, possibly spanning many lines).

## Output

Print up to `K` lines `word count`, ordered by count (descending), then by word (ascending, byte order). If the text has fewer than `K` distinct words, print all of them. If it has none, print nothing.

### Example input
```text
3
the cat and the hat and THE bat
```

### Example output
```text
the 3
and 2
bat 1
```
