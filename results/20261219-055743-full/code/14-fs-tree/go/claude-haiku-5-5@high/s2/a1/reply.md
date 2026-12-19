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
	isDir    bool
	size     int64
	parent   *Node
	children map[string]*Node
}

var root, cwd *Node
var out *bufio.Writer

func newDir(name string, parent *Node) *Node {
	return &Node{name: name, isDir: true, parent: parent, children: make(map[string]*Node)}
}

func splitParts(p string) []string {
	raw := strings.Split(p, "/")
	res := make([]string, 0, len(raw))
	for _, s := range raw {
		if s != "" {
			res = append(res, s)
		}
	}
	return res
}

func validName(s string) bool {
	if len(s) < 1 || len(s) > 32 {
		return false
	}
	if s[0] == '-' || s == "." || s == ".." {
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
	for _, c := range splitParts(p) {
		if c == "." || c == ".." {
			continue
		}
		if !validName(c) {
			return false
		}
	}
	return true
}

func parseSize(s string) (int64, bool) {
	if len(s) < 1 || len(s) > 10 {
		return 0, false
	}
	var v int64
	for i := 0; i < len(s); i++ {
		c := s[i]
		if c < '0' || c > '9' {
			return 0, false
		}
		v = v*10 + int64(c-'0')
	}
	if v > 1000000000 {
		return 0, false
	}
	return v, true
}

func absPath(n *Node) string {
	if n == root {
		return "/"
	}
	var parts []string
	for x := n; x != root; x = x.parent {
		parts = append(parts, x.name)
	}
	var b strings.Builder
	for i := len(parts) - 1; i >= 0; i-- {
		b.WriteByte('/')
		b.WriteString(parts[i])
	}
	return b.String()
}

func clone(n *Node, parent *Node, name string) *Node {
	c := &Node{name: name, isDir: n.isDir, size: n.size, parent: parent}
	if n.isDir {
		c.children = make(map[string]*Node, len(n.children))
		for k, ch := range n.children {
			c.children[k] = clone(ch, c, k)
		}
	}
	return c
}

func sortedKeys(n *Node) []string {
	keys := make([]string, 0, len(n.children))
	for k := range n.children {
		keys = append(keys, k)
	}
	sort.Strings(keys)
	return keys
}

func duSum(n *Node) int64 {
	if !n.isDir {
		return n.size
	}
	var s int64
	for _, c := range n.children {
		s += duSum(c)
	}
	return s
}

func findRec(n *Node) {
	p := absPath(n)
	if n.isDir && n != root {
		p += "/"
	}
	out.WriteString(p + "\n")
	if n.isDir {
		for _, k := range sortedKeys(n) {
			findRec(n.children[k])
		}
	}
}

type rres struct {
	node     *Node
	parent   *Node
	name     string
	isNew    bool
	trailing bool
	errMsg   string
}

func resolve(path string) rres {
	parts := splitParts(path)
	trailing := strings.HasSuffix(path, "/")
	cur := cwd
	if strings.HasPrefix(path, "/") {
		cur = root
	}
	for i, c := range parts {
		if !cur.isDir {
			return rres{errMsg: "not a directory"}
		}
		if c == "." {
			continue
		}
		if c == ".." {
			cur = cur.parent
			continue
		}
		child, ok := cur.children[c]
		if !ok {
			if i == len(parts)-1 {
				return rres{isNew: true, parent: cur, name: c, trailing: trailing}
			}
			return rres{errMsg: "no such file or directory"}
		}
		cur = child
	}
	if trailing && !cur.isDir {
		return rres{errMsg: "not a directory"}
	}
	return rres{node: cur}
}

func resolveStrict(path string) (*Node, string) {
	r := resolve(path)
	if r.errMsg != "" {
		return nil, r.errMsg
	}
	if r.isNew {
		return nil, "no such file or directory"
	}
	return r.node, ""
}

func mkdirP(path string) string {
	parts := splitParts(path)
	cur := cwd
	if strings.HasPrefix(path, "/") {
		cur = root
	}
	for _, c := range parts {
		if !cur.isDir {
			return "not a directory"
		}
		if c == "." {
			continue
		}
		if c == ".." {
			cur = cur.parent
			continue
		}
		child, ok := cur.children[c]
		if !ok {
			child = newDir(c, cur)
			cur.children[c] = child
		}
		if !child.isDir {
			return "not a directory"
		}
		cur = child
	}
	return ""
}

func isBusy(n *Node) bool {
	x := cwd
	for {
		if x == n {
			return true
		}
		if x == root {
			break
		}
		x = x.parent
	}
	return false
}

func detach(n *Node) {
	delete(n.parent.children, n.name)
}

func errOut(cmd, reason string) {
	out.WriteString("error: " + cmd + ": " + reason + "\n")
}

func execCmd(tokens []string) {
	cmd := tokens[0]
	args := tokens[1:]
	switch cmd {
	case "pwd", "cd", "mkdir", "touch", "rm", "mv", "cp", "ls", "du", "find":
	default:
		errOut(cmd, "unknown command")
		return
	}
	optP, optR := false, false
	if cmd == "mkdir" && len(args) > 0 && args[0] == "-p" {
		optP = true
		args = args[1:]
	}
	if (cmd == "rm" || cmd == "cp") && len(args) > 0 && args[0] == "-r" {
		optR = true
		args = args[1:]
	}
	okCount := false
	switch cmd {
	case "pwd":
		okCount = len(args) == 0
	case "cd", "mkdir", "rm":
		okCount = len(args) == 1
	case "touch", "mv", "cp":
		okCount = len(args) == 2
	case "ls", "du", "find":
		okCount = len(args) <= 1
	}
	if !okCount {
		errOut(cmd, "usage")
		return
	}
	for i, a := range args {
		if cmd == "touch" && i == 1 {
			if _, ok := parseSize(a); !ok {
				errOut(cmd, "invalid size")
				return
			}
			continue
		}
		if !validPath(a) {
			errOut(cmd, "invalid path")
			return
		}
	}

	switch cmd {
	case "pwd":
		out.WriteString(absPath(cwd) + "\n")

	case "cd":
		n, e := resolveStrict(args[0])
		if e != "" {
			errOut(cmd, e)
			return
		}
		if !n.isDir {
			errOut(cmd, "not a directory")
			return
		}
		cwd = n

	case "mkdir":
		if optP {
			if e := mkdirP(args[0]); e != "" {
				errOut(cmd, e)
			}
			return
		}
		r := resolve(args[0])
		if r.errMsg != "" {
			errOut(cmd, r.errMsg)
			return
		}
		if r.isNew {
			r.parent.children[r.name] = newDir(r.name, r.parent)
			return
		}
		errOut(cmd, "already exists")

	case "touch":
		size, _ := parseSize(args[1])
		r := resolve(args[0])
		if r.errMsg != "" {
			errOut(cmd, r.errMsg)
			return
		}
		if r.isNew {
			if r.trailing {
				errOut(cmd, "no such file or directory")
				return
			}
			r.parent.children[r.name] = &Node{name: r.name, size: size, parent: r.parent}
			return
		}
		if r.node.isDir {
			errOut(cmd, "is a directory")
			return
		}
		r.node.size = size

	case "rm":
		n, e := resolveStrict(args[0])
		if e != "" {
			errOut(cmd, e)
			return
		}
		if optR {
			if n.isDir && isBusy(n) {
				errOut(cmd, "busy")
				return
			}
			detach(n)
			return
		}
		if n.isDir {
			errOut(cmd, "is a directory")
			return
		}
		detach(n)

	case "mv", "cp":
		src, e := resolveStrict(args[0])
		if e != "" {
			errOut(cmd, e)
			return
		}
		if cmd == "cp" && !optR && src.isDir {
			errOut(cmd, "is a directory")
			return
		}
		r := resolve(args[1])
		if r.errMsg != "" {
			errOut(cmd, r.errMsg)
			return
		}
		if r.isNew && r.trailing {
			errOut(cmd, "no such file or directory")
			return
		}
		var T *Node
		var N string
		if r.isNew {
			T = r.parent
			N = r.name
		} else if r.node.isDir {
			T = r.node
			N = src.name
		} else {
			T = r.node.parent
			N = r.node.name
		}
		if src.isDir {
			for x := T; ; x = x.parent {
				if x == src {
					errOut(cmd, "into own subtree")
					return
				}
				if x == root {
					break
				}
			}
		}
		if e2, ok := T.children[N]; ok {
			if e2 == src {
				return
			}
			if e2.isDir || src.isDir {
				errOut(cmd, "already exists")
				return
			}
		}
		if cmd == "mv" {
			detach(src)
			src.name = N
			src.parent = T
			T.children[N] = src
		} else {
			T.children[N] = clone(src, T, N)
		}

	case "ls":
		path := "."
		if len(args) == 1 {
			path = args[0]
		}
		n, e := resolveStrict(path)
		if e != "" {
			errOut(cmd, e)
			return
		}
		if n.isDir {
			for _, k := range sortedKeys(n) {
				ch := n.children[k]
				if ch.isDir {
					out.WriteString(k + "/\n")
				} else {
					out.WriteString(k + " " + strconv.FormatInt(ch.size, 10) + "\n")
				}
			}
		} else {
			out.WriteString(n.name + " " + strconv.FormatInt(n.size, 10) + "\n")
		}

	case "du":
		path := "."
		if len(args) == 1 {
			path = args[0]
		}
		n, e := resolveStrict(path)
		if e != "" {
			errOut(cmd, e)
			return
		}
		out.WriteString(strconv.FormatInt(duSum(n), 10) + "\n")

	case "find":
		path := "."
		if len(args) == 1 {
			path = args[0]
		}
		n, e := resolveStrict(path)
		if e != "" {
			errOut(cmd, e)
			return
		}
		findRec(n)
	}
}

func main() {
	root = newDir("", nil)
	root.parent = root
	cwd = root
	out = bufio.NewWriterSize(os.Stdout, 1<<16)
	sc := bufio.NewScanner(os.Stdin)
	sc.Buffer(make([]byte, 1<<16), 1<<22)
	for sc.Scan() {
		tokens := strings.Fields(sc.Text())
		if len(tokens) == 0 {
			continue
		}
		execCmd(tokens)
	}
	out.Flush()
	os.Exit(0)
}
```