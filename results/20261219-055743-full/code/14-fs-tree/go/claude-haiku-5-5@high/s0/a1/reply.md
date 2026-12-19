```go
package main

import (
	"bufio"
	"fmt"
	"os"
	"sort"
	"strconv"
	"strings"
)

type Node struct {
	name     string
	parent   *Node
	isDir    bool
	size     int64
	total    int64
	children map[string]*Node
}

type res struct {
	node   *Node
	isNew  bool
	parent *Node
	name   string
	err    string
}

var root *Node
var cwd *Node
var out *bufio.Writer

func newDir() *Node {
	return &Node{isDir: true, children: map[string]*Node{}}
}

func newFile(size int64) *Node {
	return &Node{isDir: false, size: size, total: size}
}

// addTotal adds d to the total of n and all its ancestors.
func addTotal(n *Node, d int64) {
	for x := n; x != nil; x = x.parent {
		x.total += d
	}
}

func detach(n *Node) {
	addTotal(n.parent, -n.total)
	delete(n.parent.children, n.name)
	n.parent = nil
}

func attach(n, p *Node, name string) {
	n.name = name
	n.parent = p
	p.children[name] = n
	addTotal(p, n.total)
}

func deepCopy(n *Node) *Node {
	c := &Node{isDir: n.isDir, size: n.size, total: n.total}
	if n.isDir {
		c.children = make(map[string]*Node, len(n.children))
		for name, ch := range n.children {
			cc := deepCopy(ch)
			cc.parent = c
			cc.name = name
			c.children[name] = cc
		}
	}
	return c
}

func absPath(n *Node) string {
	if n.parent == nil {
		return "/"
	}
	var parts []string
	for x := n; x.parent != nil; x = x.parent {
		parts = append(parts, x.name)
	}
	for i, j := 0, len(parts)-1; i < j; i, j = i+1, j-1 {
		parts[i], parts[j] = parts[j], parts[i]
	}
	return "/" + strings.Join(parts, "/")
}

func nonEmpty(parts []string) []string {
	var r []string
	for _, p := range parts {
		if p != "" {
			r = append(r, p)
		}
	}
	return r
}

func resolve(path string, allowNew, allowNewSlash bool) res {
	trailing := strings.HasSuffix(path, "/")
	var cur *Node
	if strings.HasPrefix(path, "/") {
		cur = root
	} else {
		cur = cwd
	}
	parts := nonEmpty(strings.Split(path, "/"))
	for i, c := range parts {
		if !cur.isDir {
			return res{err: "not a directory"}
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
		child, ok := cur.children[c]
		if ok {
			cur = child
			continue
		}
		if i == len(parts)-1 && allowNew {
			if trailing && !allowNewSlash {
				return res{err: "no such file or directory"}
			}
			return res{isNew: true, parent: cur, name: c}
		}
		return res{err: "no such file or directory"}
	}
	if trailing && !cur.isDir {
		return res{err: "not a directory"}
	}
	return res{node: cur}
}

func validName(s string) bool {
	if len(s) < 1 || len(s) > 32 || s[0] == '-' || s == "." || s == ".." {
		return false
	}
	for i := 0; i < len(s); i++ {
		c := s[i]
		if !((c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '.' || c == '_' || c == '-') {
			return false
		}
	}
	return true
}

func validPath(p string) bool {
	for _, part := range strings.Split(p, "/") {
		if part == "" || part == "." || part == ".." {
			continue
		}
		if !validName(part) {
			return false
		}
	}
	return true
}

func parseSize(s string) (int64, bool) {
	if len(s) < 1 || len(s) > 10 {
		return 0, false
	}
	for i := 0; i < len(s); i++ {
		if s[i] < '0' || s[i] > '9' {
			return 0, false
		}
	}
	v, err := strconv.ParseInt(s, 10, 64)
	if err != nil || v > 1000000000 {
		return 0, false
	}
	return v, true
}

func failf(cmd, reason string) {
	fmt.Fprintf(out, "error: %s: %s\n", cmd, reason)
}

func sortedNames(n *Node) []string {
	names := make([]string, 0, len(n.children))
	for k := range n.children {
		names = append(names, k)
	}
	sort.Strings(names)
	return names
}

func walk(n *Node, p string) {
	if n.isDir {
		out.WriteString(p + "/\n")
		for _, name := range sortedNames(n) {
			walk(n.children[name], p+"/"+name)
		}
	} else {
		out.WriteString(p + "\n")
	}
}

func mkdirP(path string, cmd string) {
	var cur *Node
	if strings.HasPrefix(path, "/") {
		cur = root
	} else {
		cur = cwd
	}
	parts := nonEmpty(strings.Split(path, "/"))
	for _, c := range parts {
		if !cur.isDir {
			failf(cmd, "not a directory")
			return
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
		child, ok := cur.children[c]
		if !ok {
			child = newDir()
			attach(child, cur, c)
		}
		cur = child
	}
	if !cur.isDir {
		failf(cmd, "not a directory")
	}
}

func run(tok []string) {
	cmd := tok[0]
	args := tok[1:]
	minA, maxA := 0, 0
	optName := ""
	switch cmd {
	case "pwd":
		minA, maxA = 0, 0
	case "cd":
		minA, maxA = 1, 1
	case "mkdir":
		optName = "-p"
		minA, maxA = 1, 1
	case "touch":
		minA, maxA = 2, 2
	case "rm":
		optName = "-r"
		minA, maxA = 1, 1
	case "mv":
		minA, maxA = 2, 2
	case "cp":
		optName = "-r"
		minA, maxA = 2, 2
	case "ls", "du", "find":
		minA, maxA = 0, 1
	default:
		fmt.Fprintf(out, "error: %s: unknown command\n", cmd)
		return
	}
	flag := false
	if optName != "" && len(args) > 0 && args[0] == optName {
		flag = true
		args = args[1:]
	}
	if len(args) < minA || len(args) > maxA {
		failf(cmd, "usage")
		return
	}
	var sizeVal int64
	if cmd == "touch" {
		if !validPath(args[0]) {
			failf(cmd, "invalid path")
			return
		}
		v, ok := parseSize(args[1])
		if !ok {
			failf(cmd, "invalid size")
			return
		}
		sizeVal = v
	} else {
		for _, a := range args {
			if !validPath(a) {
				failf(cmd, "invalid path")
				return
			}
		}
	}

	switch cmd {
	case "pwd":
		out.WriteString(absPath(cwd) + "\n")

	case "cd":
		r := resolve(args[0], false, false)
		if r.err != "" {
			failf(cmd, r.err)
			return
		}
		if !r.node.isDir {
			failf(cmd, "not a directory")
			return
		}
		cwd = r.node

	case "mkdir":
		if flag {
			mkdirP(args[0], cmd)
			return
		}
		r := resolve(args[0], true, true)
		if r.err != "" {
			failf(cmd, r.err)
			return
		}
		if r.isNew {
			attach(newDir(), r.parent, r.name)
		} else {
			failf(cmd, "already exists")
		}

	case "touch":
		r := resolve(args[0], true, false)
		if r.err != "" {
			failf(cmd, r.err)
			return
		}
		if r.isNew {
			attach(newFile(sizeVal), r.parent, r.name)
		} else if r.node.isDir {
			failf(cmd, "is a directory")
		} else {
			addTotal(r.node, sizeVal-r.node.size)
			r.node.size = sizeVal
		}

	case "rm":
		r := resolve(args[0], false, false)
		if r.err != "" {
			failf(cmd, r.err)
			return
		}
		node := r.node
		if flag {
			if node.isDir {
				for x := cwd; x != nil; x = x.parent {
					if x == node {
						failf(cmd, "busy")
						return
					}
				}
			}
			detach(node)
		} else {
			if node.isDir {
				failf(cmd, "is a directory")
				return
			}
			detach(node)
		}

	case "mv", "cp":
		isCp := cmd == "cp"
		rs := resolve(args[0], false, false)
		if rs.err != "" {
			failf(cmd, rs.err)
			return
		}
		src := rs.node
		if isCp && !flag && src.isDir {
			failf(cmd, "is a directory")
			return
		}
		rd := resolve(args[1], true, false)
		if rd.err != "" {
			failf(cmd, rd.err)
			return
		}
		var T *Node
		var N string
		if rd.isNew {
			T = rd.parent
			N = rd.name
		} else if rd.node.isDir {
			T = rd.node
			N = src.name
		} else {
			T = rd.node.parent
			N = rd.node.name
		}
		if src.isDir {
			for x := T; x != nil; x = x.parent {
				if x == src {
					failf(cmd, "into own subtree")
					return
				}
			}
		}
		E, exists := T.children[N]
		if exists {
			if E == src {
				return
			}
			if E.isDir || src.isDir {
				failf(cmd, "already exists")
				return
			}
		}
		if exists {
			detach(E)
		}
		if isCp {
			c := deepCopy(src)
			attach(c, T, N)
		} else {
			detach(src)
			attach(src, T, N)
		}

	case "ls":
		path := "."
		if len(args) == 1 {
			path = args[0]
		}
		r := resolve(path, false, false)
		if r.err != "" {
			failf(cmd, r.err)
			return
		}
		n := r.node
		if !n.isDir {
			out.WriteString(n.name + " " + strconv.FormatInt(n.size, 10) + "\n")
			return
		}
		for _, name := range sortedNames(n) {
			ch := n.children[name]
			if ch.isDir {
				out.WriteString(name + "/\n")
			} else {
				out.WriteString(name + " " + strconv.FormatInt(ch.size, 10) + "\n")
			}
		}

	case "du":
		path := "."
		if len(args) == 1 {
			path = args[0]
		}
		r := resolve(path, false, false)
		if r.err != "" {
			failf(cmd, r.err)
			return
		}
		out.WriteString(strconv.FormatInt(r.node.total, 10) + "\n")

	case "find":
		path := "."
		if len(args) == 1 {
			path = args[0]
		}
		r := resolve(path, false, false)
		if r.err != "" {
			failf(cmd, r.err)
			return
		}
		n := r.node
		p := ""
		if n != root {
			p = absPath(n)
		}
		walk(n, p)
	}
}

func main() {
	root = newDir()
	cwd = root
	out = bufio.NewWriterSize(os.Stdout, 1<<16)
	defer out.Flush()

	sc := bufio.NewScanner(os.Stdin)
	sc.Buffer(make([]byte, 1<<20), 1<<20)
	for sc.Scan() {
		f := strings.Fields(sc.Text())
		if len(f) == 0 {
			continue
		}
		run(f)
	}
}
```