The program keeps the file system as a tree of nodes and executes each command in the order of checks the spec gives.

**Data structure**
- Each node stores its name, a pointer to its parent and a map of its children.
- The working directory is a pointer to a node, so `mv` of it or of an ancestor does not lose it.
- Each node also stores a running total size:
  - for a file it is the file's own size;
  - for a directory it is the sum of all files below it.
- These totals are updated along the ancestor chain whenever a file is created, resized, moved, copied or removed. Depth is at most 100, so each update is cheap, and `du` just reads the total.

**Path resolution**
- One function walks the components left to right.
- It returns either an existing node or a "new path": a parent directory plus a new name.
- It also reports whether the path ends with `/`, so `mkdir` can accept a trailing slash on a new path and the other commands can reject it.

**Commands**
- **`mkdir -p`** walks the components itself. It creates missing directories as it goes and keeps them even if a later component fails.
- **`rm -r`** reports `busy` if the target is the working directory or one of its ancestors, found by walking up from the working directory.
- **`mv`, `cp` and `cp -r`** apply steps 1–6 in order:
  - check `into own subtree` by walking up from the target directory;
  - handle the same-entry no-op;
  - report conflicts with a directory as `already exists`;
  - replace an existing file when both sides are files.
- **Copies** are deep clones, so a copy and its original never share state.
- **`ls` and `find`** sort children by name in byte order at the time they print.

```go
package main

import (
	"bufio"
	"os"
	"sort"
	"strconv"
	"strings"
)

type Node struct {
	name   string
	parent *Node
	dir    bool
	size   int64
	kids   map[string]*Node
}

var root *Node
var cwd *Node
var out *bufio.Writer

func isName(s string) bool {
	if len(s) < 1 || len(s) > 32 || s == "." || s == ".." || s[0] == '-' {
		return false
	}
	for i := 0; i < len(s); i++ {
		c := s[i]
		if !((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '.' || c == '_' || c == '-') {
			return false
		}
	}
	return true
}

func comps(p string) []string {
	parts := strings.Split(p, "/")
	res := []string{}
	for _, x := range parts {
		if x != "" {
			res = append(res, x)
		}
	}
	return res
}

func validPath(p string) bool {
	for _, c := range comps(p) {
		if c != "." && c != ".." && !isName(c) {
			return false
		}
	}
	return true
}

func addSize(n *Node, d int64) {
	for p := n; p != nil; p = p.parent {
		p.size += d
	}
}

func attach(c, t *Node, nm string) {
	c.name = nm
	c.parent = t
	t.kids[nm] = c
	addSize(t, c.size)
}

func detach(c *Node) {
	p := c.parent
	delete(p.kids, c.name)
	addSize(p, -c.size)
	c.parent = nil
}

func resolve(p string, allowNew bool) (n, par *Node, nn string, trailing bool, err string) {
	cs := comps(p)
	trailing = strings.HasSuffix(p, "/")
	cur := cwd
	if strings.HasPrefix(p, "/") {
		cur = root
	}
	for i, c := range cs {
		if !cur.dir {
			return nil, nil, "", trailing, "not a directory"
		}
		if c == "." {
			continue
		}
		if c == ".." {
			if cur.parent != nil {
				cur = cur.parent
			}
			continue
		}
		ch := cur.kids[c]
		if ch == nil {
			if i == len(cs)-1 && allowNew {
				return nil, cur, c, trailing, ""
			}
			return nil, nil, "", trailing, "no such file or directory"
		}
		cur = ch
	}
	if trailing && !cur.dir {
		return nil, nil, "", trailing, "not a directory"
	}
	return cur, nil, "", trailing, ""
}

func absPath(n *Node) string {
	if n == root {
		return "/"
	}
	parts := []string{}
	for p := n; p != root; p = p.parent {
		parts = append(parts, p.name)
	}
	var sb strings.Builder
	for i := len(parts) - 1; i >= 0; i-- {
		sb.WriteByte('/')
		sb.WriteString(parts[i])
	}
	return sb.String()
}

func sortedKids(n *Node) []*Node {
	ks := make([]*Node, 0, len(n.kids))
	for _, k := range n.kids {
		ks = append(ks, k)
	}
	sort.Slice(ks, func(i, j int) bool { return ks[i].name < ks[j].name })
	return ks
}

func newDir() *Node {
	return &Node{dir: true, kids: map[string]*Node{}}
}

func clone(n *Node) *Node {
	c := &Node{name: n.name, dir: n.dir, size: n.size}
	if n.dir {
		c.kids = make(map[string]*Node, len(n.kids))
		for k, v := range n.kids {
			cc := clone(v)
			cc.parent = c
			c.kids[k] = cc
		}
	}
	return c
}

func findRec(n *Node, path string) {
	if n.dir {
		if n == root {
			out.WriteString("/\n")
		} else {
			out.WriteString(path)
			out.WriteString("/\n")
		}
		for _, k := range sortedKids(n) {
			var cp string
			if n == root {
				cp = "/" + k.name
			} else {
				cp = path + "/" + k.name
			}
			findRec(k, cp)
		}
	} else {
		out.WriteString(path)
		out.WriteByte('\n')
	}
}

func isAncestorOrSelf(a, n *Node) bool {
	for p := n; p != nil; p = p.parent {
		if p == a {
			return true
		}
	}
	return false
}

func main() {
	root = newDir()
	cwd = root
	out = bufio.NewWriterSize(os.Stdout, 1<<20)
	defer out.Flush()
	sc := bufio.NewScanner(os.Stdin)
	sc.Buffer(make([]byte, 1<<20), 1<<20)
	for sc.Scan() {
		toks := strings.FieldsFunc(sc.Text(), func(r rune) bool { return r == ' ' || r == '\t' || r == '\r' })
		if len(toks) == 0 {
			continue
		}
		run(toks)
	}
}

func run(toks []string) {
	cmd := toks[0]
	args := toks[1:]
	fail := func(r string) {
		out.WriteString("error: " + cmd + ": " + r + "\n")
	}
	opt := false
	switch cmd {
	case "pwd", "cd", "mkdir", "touch", "rm", "mv", "cp", "ls", "du", "find":
	default:
		fail("unknown command")
		return
	}
	if len(args) > 0 {
		if (cmd == "mkdir" && args[0] == "-p") || ((cmd == "rm" || cmd == "cp") && args[0] == "-r") {
			opt = true
			args = args[1:]
		}
	}
	na := len(args)
	ok := true
	switch cmd {
	case "pwd":
		ok = na == 0
	case "cd", "mkdir", "rm":
		ok = na == 1
	case "touch", "mv", "cp":
		ok = na == 2
	default:
		ok = na <= 1
	}
	if !ok {
		fail("usage")
		return
	}
	for i, a := range args {
		if cmd == "touch" && i == 1 {
			valid := len(a) >= 1 && len(a) <= 10
			for j := 0; j < len(a) && valid; j++ {
				if a[j] < '0' || a[j] > '9' {
					valid = false
				}
			}
			if valid {
				v, _ := strconv.ParseInt(a, 10, 64)
				if v > 1000000000 {
					valid = false
				}
			}
			if !valid {
				fail("invalid size")
				return
			}
			continue
		}
		if !validPath(a) {
			fail("invalid path")
			return
		}
	}
	switch cmd {
	case "pwd":
		out.WriteString(absPath(cwd) + "\n")
	case "cd":
		n, _, _, _, e := resolve(args[0], false)
		if e != "" {
			fail(e)
			return
		}
		if !n.dir {
			fail("not a directory")
			return
		}
		cwd = n
	case "mkdir":
		if opt {
			p := args[0]
			cur := cwd
			if strings.HasPrefix(p, "/") {
				cur = root
			}
			for _, c := range comps(p) {
				if c == "." {
					continue
				}
				if c == ".." {
					if cur.parent != nil {
						cur = cur.parent
					}
					continue
				}
				ch := cur.kids[c]
				if ch == nil {
					d := newDir()
					attach(d, cur, c)
					cur = d
				} else if !ch.dir {
					fail("not a directory")
					return
				} else {
					cur = ch
				}
			}
			return
		}
		n, par, nn, _, e := resolve(args[0], true)
		if e != "" {
			fail(e)
			return
		}
		if n != nil {
			fail("already exists")
			return
		}
		attach(newDir(), par, nn)
	case "touch":
		sz, _ := strconv.ParseInt(args[1], 10, 64)
		n, par, nn, tr, e := resolve(args[0], true)
		if e != "" {
			fail(e)
			return
		}
		if n == nil {
			if tr {
				fail("no such file or directory")
				return
			}
			attach(&Node{size: sz}, par, nn)
			return
		}
		if n.dir {
			fail("is a directory")
			return
		}
		addSize(n, sz-n.size)
	case "rm":
		n, _, _, _, e := resolve(args[0], false)
		if e != "" {
			fail(e)
			return
		}
		if n.dir {
			if !opt {
				fail("is a directory")
				return
			}
			if isAncestorOrSelf(n, cwd) {
				fail("busy")
				return
			}
		}
		detach(n)
	case "mv", "cp":
		src, _, _, _, e := resolve(args[0], false)
		if e != "" {
			fail(e)
			return
		}
		if cmd == "cp" && !opt && src.dir {
			fail("is a directory")
			return
		}
		d, par, nn, tr, e := resolve(args[1], true)
		if e != "" {
			fail(e)
			return
		}
		var T *Node
		var N string
		if d == nil {
			if tr {
				fail("no such file or directory")
				return
			}
			T, N = par, nn
		} else if d.dir {
			T, N = d, src.name
		} else {
			T, N = d.parent, d.name
		}
		if src.dir && isAncestorOrSelf(src, T) {
			fail("into own subtree")
			return
		}
		if ex := T.kids[N]; ex != nil {
			if ex == src {
				return
			}
			if ex.dir || src.dir {
				fail("already exists")
				return
			}
			detach(ex)
		}
		if cmd == "mv" {
			detach(src)
			attach(src, T, N)
		} else {
			c := clone(src)
			attach(c, T, N)
		}
	case "ls", "du", "find":
		p := "."
		if na == 1 {
			p = args[0]
		}
		n, _, _, _, e := resolve(p, false)
		if e != "" {
			fail(e)
			return
		}
		switch cmd {
		case "ls":
			if n.dir {
				for _, k := range sortedKids(n) {
					if k.dir {
						out.WriteString(k.name + "/\n")
					} else {
						out.WriteString(k.name + " " + strconv.FormatInt(k.size, 10) + "\n")
					}
				}
			} else {
				out.WriteString(n.name + " " + strconv.FormatInt(n.size, 10) + "\n")
			}
		case "du":
			out.WriteString(strconv.FormatInt(n.size, 10) + "\n")
		case "find":
			findRec(n, absPath(n))
		}
	}
}
```