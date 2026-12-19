The program keeps the file system as a tree of nodes. Each node holds a pointer to its parent, which is what keeps the working directory pointing at the same entry after an `mv` or rename.

- **Paths:** one resolver handles all of them. It walks the components left to right and treats `..` at `/` as `/`. It can return a *new path* (parent plus new name) when the last component is a missing name under an existing directory.
- **Command checks:** each command runs the checks in the required order: unknown command, argument count (an option counts only as the exact first argument), path and size validity, then its own steps.
- **`mkdir -p`:** it creates directories as it goes and keeps them even if a later component fails.
- **`mv` and `cp`:** the "into own subtree" check walks up from the target directory T and fails if it reaches SRC. A `cp` builds a fully independent deep copy of the subtree.
- **Output:** `ls` and `find` sort children by name in byte order. `du` sums file sizes in 64 bits. All output goes through one buffered writer.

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

func newDir(name string, parent *Node) *Node {
	return &Node{name: name, parent: parent, dir: true, kids: map[string]*Node{}}
}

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
	r := []string{}
	for _, x := range parts {
		if x != "" {
			r = append(r, x)
		}
	}
	return r
}

func validPath(p string) bool {
	for _, c := range comps(p) {
		if c != "." && c != ".." && !isName(c) {
			return false
		}
	}
	return true
}

// returns node (existing) or (par,newName,isNew), trailing flag, err
func resolve(p string, allowNew bool) (*Node, *Node, string, bool, bool, string) {
	cs := comps(p)
	cur := cwd
	if strings.HasPrefix(p, "/") {
		cur = root
	}
	trailing := strings.HasSuffix(p, "/")
	for i, c := range cs {
		if !cur.dir {
			return nil, nil, "", false, trailing, "not a directory"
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
		ch, ok := cur.kids[c]
		if !ok {
			if i == len(cs)-1 && allowNew {
				return nil, cur, c, true, trailing, ""
			}
			return nil, nil, "", false, trailing, "no such file or directory"
		}
		cur = ch
	}
	if trailing && !cur.dir {
		return nil, nil, "", false, trailing, "not a directory"
	}
	return cur, nil, "", false, trailing, ""
}

func absPath(n *Node) string {
	if n == root {
		return "/"
	}
	parts := []string{}
	for x := n; x != root; x = x.parent {
		parts = append(parts, x.name)
	}
	var sb strings.Builder
	for i := len(parts) - 1; i >= 0; i-- {
		sb.WriteByte('/')
		sb.WriteString(parts[i])
	}
	return sb.String()
}

func sortedKids(n *Node) []string {
	ks := make([]string, 0, len(n.kids))
	for k := range n.kids {
		ks = append(ks, k)
	}
	sort.Strings(ks)
	return ks
}

func du(n *Node) int64 {
	if !n.dir {
		return n.size
	}
	var s int64
	for _, c := range n.kids {
		s += du(c)
	}
	return s
}

func find(n *Node, path string) {
	if n == root {
		out.WriteString("/\n")
	} else if n.dir {
		out.WriteString(path)
		out.WriteString("/\n")
	} else {
		out.WriteString(path)
		out.WriteString("\n")
	}
	if n.dir {
		prefix := path
		if n == root {
			prefix = ""
		}
		for _, k := range sortedKids(n) {
			find(n.kids[k], prefix+"/"+k)
		}
	}
}

func copyNode(n *Node, name string, parent *Node) *Node {
	if !n.dir {
		return &Node{name: name, parent: parent, size: n.size}
	}
	d := newDir(name, parent)
	for k, c := range n.kids {
		d.kids[k] = copyNode(c, k, d)
	}
	return d
}

func validSize(s string) (int64, bool) {
	if len(s) < 1 || len(s) > 10 {
		return 0, false
	}
	for i := 0; i < len(s); i++ {
		if s[i] < '0' || s[i] > '9' {
			return 0, false
		}
	}
	v, _ := strconv.ParseInt(s, 10, 64)
	if v > 1000000000 {
		return 0, false
	}
	return v, true
}

func run(toks []string) string {
	cmd := toks[0]
	args := toks[1:]
	opt := false
	switch cmd {
	case "pwd", "cd", "mkdir", "touch", "rm", "mv", "cp", "ls", "du", "find":
	default:
		return "unknown command"
	}
	if len(args) > 0 {
		if (cmd == "mkdir" && args[0] == "-p") || ((cmd == "rm" || cmd == "cp") && args[0] == "-r") {
			opt = true
			args = args[1:]
		}
	}
	n := len(args)
	okc := false
	switch cmd {
	case "pwd":
		okc = n == 0
	case "cd", "mkdir", "rm":
		okc = n == 1
	case "touch", "mv", "cp":
		okc = n == 2
	case "ls", "du", "find":
		okc = n <= 1
	}
	if !okc {
		return "usage"
	}
	var size int64
	for i, a := range args {
		if cmd == "touch" && i == 1 {
			v, ok := validSize(a)
			if !ok {
				return "invalid size"
			}
			size = v
		} else if !validPath(a) {
			return "invalid path"
		}
	}
	switch cmd {
	case "pwd":
		out.WriteString(absPath(cwd))
		out.WriteString("\n")
	case "cd":
		nd, _, _, _, _, e := resolve(args[0], false)
		if e != "" {
			return e
		}
		if !nd.dir {
			return "not a directory"
		}
		cwd = nd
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
				ch, ok := cur.kids[c]
				if !ok {
					ch = newDir(c, cur)
					cur.kids[c] = ch
				} else if !ch.dir {
					return "not a directory"
				}
				cur = ch
			}
			return ""
		}
		nd, par, nn, isNew, _, e := resolve(args[0], true)
		if e != "" {
			return e
		}
		if !isNew || nd != nil {
			return "already exists"
		}
		par.kids[nn] = newDir(nn, par)
	case "touch":
		nd, par, nn, isNew, tr, e := resolve(args[0], true)
		if e != "" {
			return e
		}
		if isNew {
			if tr {
				return "no such file or directory"
			}
			par.kids[nn] = &Node{name: nn, parent: par, size: size}
			return ""
		}
		if nd.dir {
			return "is a directory"
		}
		nd.size = size
	case "rm":
		nd, _, _, _, _, e := resolve(args[0], false)
		if e != "" {
			return e
		}
		if nd.dir {
			if !opt {
				return "is a directory"
			}
			for x := cwd; x != nil; x = x.parent {
				if x == nd {
					return "busy"
				}
			}
		}
		delete(nd.parent.kids, nd.name)
	case "mv", "cp":
		src, _, _, _, _, e := resolve(args[0], false)
		if e != "" {
			return e
		}
		if cmd == "cp" && !opt && src.dir {
			return "is a directory"
		}
		dn, par, nn, isNew, tr, e := resolve(args[1], true)
		if e != "" {
			return e
		}
		var T *Node
		var N string
		if isNew {
			if tr {
				return "no such file or directory"
			}
			T, N = par, nn
		} else if dn.dir {
			T, N = dn, src.name
		} else {
			T, N = dn.parent, dn.name
		}
		if src.dir {
			for x := T; x != nil; x = x.parent {
				if x == src {
					return "into own subtree"
				}
			}
		}
		if ex, ok := T.kids[N]; ok {
			if ex == src {
				return ""
			}
			if ex.dir || src.dir {
				return "already exists"
			}
			delete(T.kids, N)
		}
		if cmd == "mv" {
			delete(src.parent.kids, src.name)
			src.name = N
			src.parent = T
			T.kids[N] = src
		} else {
			T.kids[N] = copyNode(src, N, T)
		}
	case "ls", "du", "find":
		p := "."
		if n == 1 {
			p = args[0]
		}
		nd, _, _, _, _, e := resolve(p, false)
		if e != "" {
			return e
		}
		switch cmd {
		case "ls":
			if nd.dir {
				for _, k := range sortedKids(nd) {
					c := nd.kids[k]
					if c.dir {
						out.WriteString(k + "/\n")
					} else {
						out.WriteString(k + " " + strconv.FormatInt(c.size, 10) + "\n")
					}
				}
			} else {
				out.WriteString(nd.name + " " + strconv.FormatInt(nd.size, 10) + "\n")
			}
		case "du":
			out.WriteString(strconv.FormatInt(du(nd), 10) + "\n")
		case "find":
			find(nd, absPath(nd))
		}
	}
	return ""
}

func main() {
	out = bufio.NewWriterSize(os.Stdout, 1<<20)
	defer out.Flush()
	root = newDir("", nil)
	cwd = root
	sc := bufio.NewScanner(os.Stdin)
	sc.Buffer(make([]byte, 1<<20), 1<<20)
	for sc.Scan() {
		line := sc.Text()
		toks := strings.FieldsFunc(line, func(r rune) bool { return r == ' ' || r == '\t' })
		if len(toks) == 0 {
			continue
		}
		if e := run(toks); e != "" {
			out.WriteString("error: " + toks[0] + ": " + e + "\n")
		}
	}
}
```