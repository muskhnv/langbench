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
	name     string
	parent   *Node
	isDir    bool
	size     int64
	children map[string]*Node
}

var (
	root *Node
	wd   *Node
	w    *bufio.Writer
)

func newDir(name string, parent *Node) *Node {
	return &Node{name: name, parent: parent, isDir: true, children: map[string]*Node{}}
}

func newFile(name string, parent *Node, size int64) *Node {
	return &Node{name: name, parent: parent, isDir: false, size: size}
}

type res struct {
	err      string
	node     *Node
	isNew    bool
	parent   *Node
	name     string
	trailing bool
}

func splitParts(path string) []string {
	raw := strings.Split(path, "/")
	parts := make([]string, 0, len(raw))
	for _, p := range raw {
		if p != "" {
			parts = append(parts, p)
		}
	}
	return parts
}

func resolve(path string, allowNew bool) res {
	var cur *Node
	if strings.HasPrefix(path, "/") {
		cur = root
	} else {
		cur = wd
	}
	trailing := strings.HasSuffix(path, "/")
	parts := splitParts(path)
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
		if !ok {
			if allowNew && i == len(parts)-1 {
				return res{isNew: true, parent: cur, name: c, trailing: trailing}
			}
			return res{err: "no such file or directory"}
		}
		cur = child
	}
	if trailing && !cur.isDir {
		return res{err: "not a directory"}
	}
	return res{node: cur}
}

func validName(s string) bool {
	if len(s) < 1 || len(s) > 32 {
		return false
	}
	if s[0] == '-' {
		return false
	}
	if s == "." || s == ".." {
		return false
	}
	for i := 0; i < len(s); i++ {
		c := s[i]
		if (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '.' || c == '_' || c == '-' {
			continue
		}
		return false
	}
	return true
}

func validPath(p string) bool {
	for _, part := range splitParts(p) {
		if part == "." || part == ".." {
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

func fail(cmd, reason string) {
	w.WriteString("error: " + cmd + ": " + reason + "\n")
}

func out(s string) {
	w.WriteString(s)
	w.WriteString("\n")
}

func pathOf(n *Node) string {
	if n.parent == nil {
		return ""
	}
	return pathOf(n.parent) + "/" + n.name
}

func isAncestorOrSelf(anc, n *Node) bool {
	for x := n; x != nil; x = x.parent {
		if x == anc {
			return true
		}
	}
	return false
}

func clone(n *Node, parent *Node, name string) *Node {
	c := &Node{name: name, parent: parent, isDir: n.isDir, size: n.size}
	if n.isDir {
		c.children = make(map[string]*Node, len(n.children))
		for k, ch := range n.children {
			c.children[k] = clone(ch, c, ch.name)
		}
	}
	return c
}

func sortedNames(n *Node) []string {
	names := make([]string, 0, len(n.children))
	for k := range n.children {
		names = append(names, k)
	}
	sort.Strings(names)
	return names
}

func totalSize(n *Node) int64 {
	if !n.isDir {
		return n.size
	}
	var s int64
	for _, ch := range n.children {
		s += totalSize(ch)
	}
	return s
}

func findRec(n *Node, p string) {
	if !n.isDir {
		out(p)
		return
	}
	if n.parent == nil {
		out("/")
	} else {
		out(p + "/")
	}
	for _, name := range sortedNames(n) {
		findRec(n.children[name], p+"/"+name)
	}
}

func mkdirP(path string) string {
	var cur *Node
	if strings.HasPrefix(path, "/") {
		cur = root
	} else {
		cur = wd
	}
	for _, c := range splitParts(path) {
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
			child = newDir(c, cur)
			cur.children[c] = child
		} else if !child.isDir {
			return "not a directory"
		}
		cur = child
	}
	return ""
}

func cmdCopyMove(cmd string, args []string) {
	isMove := cmd == "mv"
	rec := false
	if cmd == "cp" && len(args) > 0 && args[0] == "-r" {
		rec = true
		args = args[1:]
	}
	if len(args) != 2 {
		fail(cmd, "usage")
		return
	}
	if !validPath(args[0]) || !validPath(args[1]) {
		fail(cmd, "invalid path")
		return
	}
	src := resolve(args[0], false)
	if src.err != "" {
		fail(cmd, src.err)
		return
	}
	s := src.node
	if !isMove && !rec && s.isDir {
		fail(cmd, "is a directory")
		return
	}
	dst := resolve(args[1], true)
	if dst.err != "" {
		fail(cmd, dst.err)
		return
	}
	var T *Node
	var N string
	if dst.isNew {
		if dst.trailing {
			fail(cmd, "no such file or directory")
			return
		}
		T = dst.parent
		N = dst.name
	} else if dst.node.isDir {
		T = dst.node
		N = s.name
	} else {
		T = dst.node.parent
		N = dst.node.name
	}
	if s.isDir && isAncestorOrSelf(s, T) {
		fail(cmd, "into own subtree")
		return
	}
	if ex, ok := T.children[N]; ok {
		if ex == s {
			return
		}
		if ex.isDir || s.isDir {
			fail(cmd, "already exists")
			return
		}
	}
	if isMove {
		delete(s.parent.children, s.name)
		T.children[N] = s
		s.parent = T
		s.name = N
	} else {
		c := clone(s, T, N)
		T.children[N] = c
	}
}

func run(tok []string) {
	cmd := tok[0]
	args := tok[1:]
	switch cmd {
	case "pwd":
		if len(args) != 0 {
			fail(cmd, "usage")
			return
		}
		p := pathOf(wd)
		if p == "" {
			p = "/"
		}
		out(p)
	case "cd":
		if len(args) != 1 {
			fail(cmd, "usage")
			return
		}
		if !validPath(args[0]) {
			fail(cmd, "invalid path")
			return
		}
		r := resolve(args[0], false)
		if r.err != "" {
			fail(cmd, r.err)
			return
		}
		if !r.node.isDir {
			fail(cmd, "not a directory")
			return
		}
		wd = r.node
	case "mkdir":
		p := false
		if len(args) > 0 && args[0] == "-p" {
			p = true
			args = args[1:]
		}
		if len(args) != 1 {
			fail(cmd, "usage")
			return
		}
		if !validPath(args[0]) {
			fail(cmd, "invalid path")
			return
		}
		if p {
			if e := mkdirP(args[0]); e != "" {
				fail(cmd, e)
			}
			return
		}
		r := resolve(args[0], true)
		if r.err != "" {
			fail(cmd, r.err)
			return
		}
		if !r.isNew {
			fail(cmd, "already exists")
			return
		}
		r.parent.children[r.name] = newDir(r.name, r.parent)
	case "touch":
		if len(args) != 2 {
			fail(cmd, "usage")
			return
		}
		if !validPath(args[0]) {
			fail(cmd, "invalid path")
			return
		}
		size, ok := parseSize(args[1])
		if !ok {
			fail(cmd, "invalid size")
			return
		}
		r := resolve(args[0], true)
		if r.err != "" {
			fail(cmd, r.err)
			return
		}
		if r.isNew {
			if r.trailing {
				fail(cmd, "no such file or directory")
				return
			}
			r.parent.children[r.name] = newFile(r.name, r.parent, size)
			return
		}
		if r.node.isDir {
			fail(cmd, "is a directory")
			return
		}
		r.node.size = size
	case "rm":
		rec := false
		if len(args) > 0 && args[0] == "-r" {
			rec = true
			args = args[1:]
		}
		if len(args) != 1 {
			fail(cmd, "usage")
			return
		}
		if !validPath(args[0]) {
			fail(cmd, "invalid path")
			return
		}
		r := resolve(args[0], false)
		if r.err != "" {
			fail(cmd, r.err)
			return
		}
		n := r.node
		if n.isDir {
			if !rec {
				fail(cmd, "is a directory")
				return
			}
			if isAncestorOrSelf(n, wd) {
				fail(cmd, "busy")
				return
			}
		}
		delete(n.parent.children, n.name)
	case "mv", "cp":
		cmdCopyMove(cmd, args)
	case "ls", "du", "find":
		if len(args) > 1 {
			fail(cmd, "usage")
			return
		}
		path := "."
		if len(args) == 1 {
			path = args[0]
		}
		if !validPath(path) {
			fail(cmd, "invalid path")
			return
		}
		r := resolve(path, false)
		if r.err != "" {
			fail(cmd, r.err)
			return
		}
		n := r.node
		switch cmd {
		case "ls":
			if !n.isDir {
				out(n.name + " " + strconv.FormatInt(n.size, 10))
				return
			}
			for _, name := range sortedNames(n) {
				ch := n.children[name]
				if ch.isDir {
					out(name + "/")
				} else {
					out(name + " " + strconv.FormatInt(ch.size, 10))
				}
			}
		case "du":
			out(strconv.FormatInt(totalSize(n), 10))
		case "find":
			findRec(n, pathOf(n))
		}
	default:
		fail(cmd, "unknown command")
	}
}

func main() {
	w = bufio.NewWriterSize(os.Stdout, 1<<20)
	defer w.Flush()

	root = newDir("", nil)
	wd = root

	scanner := bufio.NewScanner(os.Stdin)
	scanner.Buffer(make([]byte, 1<<20), 1<<20)
	for scanner.Scan() {
		toks := strings.Fields(scanner.Text())
		if len(toks) == 0 {
			continue
		}
		run(toks)
	}
}
```