---
title: Bank ledger
tags: easy, parsing, errors, money
time_limit: 5
---
Process bank ledger commands and report errors precisely.

The input is ASCII. Commands come one per line, with tokens separated by one or more spaces or tabs:

- `OPEN <name>`
- `DEPOSIT <name> <amount>`
- `WITHDRAW <name> <amount>`
- `TRANSFER <from> <to> <amount>`

A name is any token (printable ASCII characters other than space). Accounts start with balance 0. An `<amount>` is valid only if it matches `^[0-9]{1,15}(\.[0-9]{1,2})?$` and is greater than zero; so `7`, `007.5` and `0.01` are valid, while `0`, `0.00`, `1.`, `.5`, `1.234`, `-3`, `+3` and `1e3` are not. Amounts are exact decimal money: never use floating point.

For each non-blank line print exactly one result. Checks are applied in this order and the first failing one is reported:

1. Unknown command (commands are case-sensitive) or wrong number of tokens: `ERR bad command`
2. `OPEN` of an existing account: `ERR account exists`
3. Invalid amount: `ERR invalid amount`
4. Account does not exist (for `TRANSFER`, check `<from>` and then `<to>`): `ERR no such account`
5. `TRANSFER` from an account to itself: `ERR same account`
6. `WITHDRAW` or `TRANSFER` of more than the balance: `ERR insufficient funds`

Otherwise apply the command and print `OK`. Blank lines (empty or whitespace only) are ignored and print nothing.

After the last command print `BALANCES`, then one line `name balance` per account, sorted by name (byte order), with balances formatted with exactly two decimals (e.g. `0.00`, `12.50`).

## Input

Up to 200 000 lines. It is guaranteed that every balance stays below 10^15.

### Example input
```text
OPEN alice
OPEN bob
DEPOSIT alice 100.50
WITHDRAW bob 1
TRANSFER alice bob 30.25
WITHDRAW alice 70.26
OPEN alice
DEPOSIT carol 5
DEPOSIT bob -3
PAY alice
```

### Example output
```text
OK
OK
OK
ERR insufficient funds
OK
ERR insufficient funds
ERR account exists
ERR no such account
ERR invalid amount
ERR bad command
BALANCES
alice 70.25
bob 30.25
```
