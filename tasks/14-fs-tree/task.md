---
title: In-memory file system
tags: hard, trees, pointers, parsing, errors, simulation
time_limit: 5
---
Simulate an in-memory file system driven by shell-like commands.

## The file system

The file system is a tree of *entries*. Every entry is a directory or a file. There is one root directory, `/`; every other entry has a parent directory and a name that is unique within that parent. A file has a size, an integer from 0 to 10^9; directories have no size. At the start there is only an empty `/`, and the *working directory* is `/`.

The working directory is an entry, not a string. When it, or one of its ancestors, is moved or renamed by `mv`, the working directory stays the same entry and `pwd` then prints its new location.

A *name* is 1 to 32 characters, each one of `A`–`Z`, `a`–`z`, `0`–`9`, `.`, `_`, `-`; it must not start with `-` and must not be `.` or `..`. So `...`, `.x`, `x-` and `a-b` are names; `-x`, `a*b` and a 33-character string are not.

The *absolute path* of an entry is `/` for the root, and otherwise `/` followed by the names on the way from the root down to the entry, separated by `/` (for example `/a/b/c`).

## Paths

A path argument is split at every `/`. Empty parts (from leading, repeated or trailing slashes) are dropped; the remaining parts are the *components*. A path is *valid* if every component is `.`, `..` or a name. A path that starts with `/` is resolved starting at `/`; any other path starts at the working directory.

**Resolution** processes the components left to right. For each component:

1. if the current entry is a file, the error is `not a directory` (so `f/x`, `f/.` and `f/..` all fail with this error when `f` is a file);
2. `.` keeps the current directory;
3. `..` moves to the parent of the current directory; the parent of `/` is `/`;
4. a name moves to the child with that name; if there is none, the error is `no such file or directory`.

After the last component: if the path ends with `/` and the entry reached is a file, the error is `not a directory`. Note that `..` walks the real tree: `missing/..` fails with `no such file or directory`, and `f/..` fails with `not a directory`, even though they would cancel out as text. A path with no components (`/`, `///`) is `/`.

**New paths.** Commands that can create an entry (`mkdir`, `touch`, and the destination of `mv` and `cp`) also accept a path whose last component is a name that does not exist: if resolution reaches the last component, the current entry is a directory, and the last component is a name with no such child, then instead of the error the path is a *new path*, with that directory as its *parent* and that component as its *new name*. A new path that ends with `/` is accepted only by `mkdir`; every other command reports `no such file or directory` for it. Where a command below says "resolve PATH", a new path is the error `no such file or directory`.

## Commands

Each input line is a command: tokens separated by one or more spaces or tabs. The first token is the command name (case-sensitive), the others are its arguments. Blank lines (empty or only spaces and tabs) are ignored.

`mkdir` accepts the option `-p`, and `rm` and `cp` accept the option `-r`. An option is recognized only as the first argument (also when it is the only one: `rm -r` alone has zero arguments) and only when spelled exactly like that; every other argument is an ordinary argument (a path starting with `-` is simply an invalid path, since names cannot start with `-`).

A command that succeeds prints nothing, except `pwd`, `ls`, `du` and `find`. Numbers are printed in decimal without leading zeros. A command that fails prints exactly one line, `error: CMD: REASON`, where `CMD` is the command name as typed, and changes nothing (the only exception is `mkdir -p`, see below).

Every command applies these checks in order and reports the first failure:

1. The command name is not one of the ten below: `error: NAME: unknown command` (for example `error: Ls: unknown command`).
2. The number of arguments, not counting a recognized option, is wrong: `usage`.
3. The arguments, left to right: a path argument that is not a valid path gives `invalid path`; the `SIZE` of `touch` must be 1 to 10 decimal digits (leading zeros allowed) with a value of at most 1000000000, otherwise `invalid size`.
4. The steps listed for the command, in order.

`pwd` prints the absolute path of the working directory.

`cd PATH`: resolve PATH; if it is a file: `not a directory`. Otherwise it becomes the working directory.

`mkdir PATH`: resolve PATH, accepting a new path (a trailing `/` is allowed). If it names an existing entry (file or directory): `already exists`. Otherwise create an empty directory there.

`mkdir -p PATH`: process the components left to right from the start directory, like resolution, except that a name with no such child is created as an empty directory and then entered, and a name that is an existing file gives `not a directory` (also when it is the last component). Reaching an existing directory at the end is not an error. Directories created before an error are kept. Trailing slashes make no difference.

`touch PATH SIZE`: resolve PATH, accepting a new path. If it is a directory: `is a directory`. If it is a file, its size becomes SIZE. If it is a new path, create a file of size SIZE there.

`rm PATH`: resolve PATH; if it is a directory: `is a directory`. Otherwise remove the file.

`rm -r PATH`: resolve PATH. A file is removed. A directory that is the working directory or one of its ancestors (this always includes `/`) gives `busy`; otherwise the directory is removed together with everything below it.

`mv SRC DST` and `cp SRC DST` and `cp -r SRC DST`:

1. Resolve SRC.
2. `cp` without `-r` only: if SRC is a directory: `is a directory`.
3. Resolve DST, accepting a new path, and determine the target directory T and target name N:
   - DST is an existing directory: T is DST and N is the name of SRC;
   - DST is an existing file: T is the parent of DST and N is the name of DST;
   - DST is a new path: T is its parent and N is its new name.
4. If SRC is a directory and T is SRC or a descendant of SRC: `into own subtree`. (So moving or copying `/` always fails here.)
5. If T already has an entry named N:
   - if that entry is SRC itself, the command does nothing (it succeeds and prints nothing);
   - otherwise, if that entry or SRC is a directory: `already exists`;
   - otherwise (both are files) that entry is replaced as described in step 6.
6. `mv`: SRC, with everything below it, is taken out of its parent and becomes the entry N of T (so it may be renamed). `cp`: a copy of SRC named N is put into T; copying a directory copies its whole subtree. The copy and the original are completely independent afterwards: changing one never changes the other.

`ls [PATH]` (PATH defaults to `.`): resolve PATH. For a directory, print one line per child, sorted by name in byte (ASCII) order: `NAME/` for a directory and `NAME SIZE` for a file. The sort key is the name alone, without the `/`: a directory `a` comes before a file `a.b`. An empty directory prints nothing. For a file, print the single line `NAME SIZE`.

`du [PATH]` (PATH defaults to `.`): resolve PATH and print the total size of all files in its subtree (for a file, its own size; for a directory without files, `0`).

`find [PATH]` (PATH defaults to `.`): resolve PATH and print every entry of its subtree, PATH itself included, one per line, in preorder: an entry comes first, followed by the subtrees of its children taken in byte order of their names. Each entry is printed as its absolute path, with `/` appended for directories other than `/` itself (which is printed as `/`). For example, if `/` contains a directory `a` holding a file `x`, and a file `a-b`, then `find /` prints `/`, `/a/`, `/a/x`, `/a-b` in that order (this is not the plain sorted order of the lines).

## Input

ASCII text, at most 20 000 lines of at most 4 000 bytes each; every line ends with `\n`. Tokens consist of printable characters other than space. It is guaranteed that, if the commands are executed as specified, there are never more than 50 000 entries besides `/`, no entry is ever more than 100 levels below `/` (a child of `/` is 1 level below it), and the output has at most 300 000 lines. Sizes printed by `du` can exceed 2^32 but always fit in 64 bits.

## Output

The lines printed by the commands, in order.

### Example input
```text
mkdir -p /home/ann/docs
cd /home//ann/./docs/
touch notes.txt 120
touch a.b 5
mkdir a
touch a/x 7
ls
find /home
cd ..
pwd
mv /home/ann /users
pwd
cp -r docs docs/a
cp -r docs backup
touch backup/a/x 1000
du docs
du backup
rm -r ..
rm docs
mkdir docs/a/x/y
cd ../../../..
pwd
touch /users/bad*name 1
frob
```

### Example output
```text
a/
a.b 5
notes.txt 120
/home/
/home/ann/
/home/ann/docs/
/home/ann/docs/a/
/home/ann/docs/a/x
/home/ann/docs/a.b
/home/ann/docs/notes.txt
/home/ann
/users
error: cp: into own subtree
132
1125
error: rm: busy
error: rm: is a directory
error: mkdir: not a directory
/
error: touch: invalid path
error: frob: unknown command
```
