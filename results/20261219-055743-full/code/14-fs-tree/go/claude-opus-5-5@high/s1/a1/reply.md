The program keeps the file system as a tree of entries and runs each command through the spec's checks in order.

**Tree and paths**
- Each entry stores its name, its parent, whether it is a directory, and its child map.
- Each entry also caches `sum`, the total size of the files in its subtree.
- The working directory is a pointer to an entry. After `mv` it stays the same entry, so `pwd` simply walks up from it.
- A single `resolve` function walks the components from left to right. It reports `not a directory`, `no such file or directory`, or a *new path* (the parent directory plus the new name, with a flag saying whether the path ended in `/`).

**Fast `du`**
- `du` prints the cached `sum` in constant time.
- Every change pushes the size difference up through the ancestors. Entries are at most 100 levels deep, so this costs at most about 100 steps per change. This covers `touch`, `rm`, `mv`, and `cp`, where `mv` detaches the subtree and re-attaches it.

**Other commands**
- `cp` makes a recursive deep copy, so the copy and the original are independent.
- `rm -r` reports `busy` by walking up from the working directory to see whether it reaches the target.
- `mv` and `cp` report `into own subtree` by walking up from the target directory to see whether it reaches the source.
- `mkdir -p` creates missing directories as it goes and keeps any it created before an error.
- `ls` and `find` sort child names in byte order. `find` builds each absolute path as it descends.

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
	sum      int64
	parent   *Node
	children map[string]*Node
}

var root *Node
var cwd *Node
var out *bufio.Writer

func newDir(name string) *Node {
	return &Node{name: name, isDir: true, children: map[string]*Node{}}
}

func addUp(n *Node, d int64) {
	for n != nil {
		n.sum += d
		if n == root {
			break
		}
		n = n.parent
	}
}

func detach(n *Node) {
	p := n.parent
	delete(p.children, n.name)
	addUp(p, -n.sum)
	n.parent = nil
}

func attach(n *Node, p *Node, name string) {
	n.name = name
	n.parent = p
	p.children[name] = n
	addUp(p, n.sum)
}

func deepCopy(n *Node) *Node {
	if !n.isDir {
		return &Node{name: n.name, sum: n.sum}
	}
	c := newDir(n.name)
	c.sum = n.sum
	for k, ch := range n.children {
		cc := deepCopy(ch)
		cc.parent = c
		c.children[k] = cc
	}
	return c
}

func validName(s string) bool {
	if len(s) < 1 || len(s) > 32 || s[0] == '-' || s == "." || s == ".." {
		return false
	}
	for i := 0; i < len(s); i++ {
		c := s[i]
		if !(c >= 'a' && c <= 'z' || c >= 'A' && c <= 'Z' || c >= '0' && c <= '9' || c == '.' || c == '_' || c == '-') {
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
		if c != "." && c != ".." && !validName(c) {
			return false
		}
	}
	return true
}

type Res struct {
	node     *Node
	parent   *Node
	newName  string
	trailing bool
	err      string
}

func resolve(p string) Res {
	cs := comps(p)
	trailing := strings.HasSuffix(p, "/")
	cur := cwd
	if strings.HasPrefix(p, "/") {
		cur = root
	}
	for i, c := range cs {
		if !cur.isDir {
			return Res{err: "not a directory"}
		}
		if c == "." {
			continue
		}
		if c == ".." {
			if cur != root {
				cur = cur.parent
			}
			continue
		}
		ch := cur.children[c]
		if ch == nil {
			if i == len(cs)-1 {
				return Res{parent: cur, newName: c, trailing: trailing}
			}
			return Res{err: "no such file or directory"}
		}
		cur = ch
	}
	if trailing && !cur.isDir {
		return Res{err: "not a directory"}
	}
	return Res{node: cur, trailing: trailing}
}

// resolve existing only
func resolveEx(p string) (*Node, string) {
	r := resolve(p)
	if r.err != "" {
		return nil, r.err
	}
	if r.node == nil {
		return nil, "no such file or directory"
	}
	return r.node, ""
}

func absPath(n *Node) string {
	if n == root {
		return "/"
	}
	parts := []string{}
	for n != root {
		parts = append(parts, n.name)
		n = n.parent
	}
	var sb strings.Builder
	for i := len(parts) - 1; i >= 0; i-- {
		sb.WriteByte('/')
		sb.WriteString(parts[i])
	}
	return sb.String()
}

func sortedKeys(n *Node) []string {
	ks := make([]string, 0, len(n.children))
	for k := range n.children {
		ks = append(ks, k)
	}
	sort.Strings(ks)
	return ks
}

func findRec(n *Node, p string) {
	if !n.isDir {
		out.WriteString(p)
		out.WriteByte('\n')
		return
	}
	if n == root {
		out.WriteString("/\n")
	} else {
		out.WriteString(p)
		out.WriteString("/\n")
	}
	for _, k := range sortedKeys(n) {
		findRec(n.children[k], p+"/"+k)
	}
}

func isAncestorOrSelf(a, n *Node) bool {
	for {
		if n == a {
			return true
		}
		if n == root {
			return false
		}
		n = n.parent
	}
}

func main() {
	root = newDir("")
	root.parent = root
	cwd = root
	out = bufio.NewWriterSize(os.Stdout, 1<<20)
	defer out.Flush()
	sc := bufio.NewScanner(os.Stdin)
	sc.Buffer(make([]byte, 1<<20), 1<<20)
	for sc.Scan() {
		toks := strings.FieldsFunc(sc.Text(), func(r rune) bool { return r == ' ' || r == '\t' })
		if len(toks) == 0 {
			continue
		}
		cmd := toks[0]
		args := toks[1:]
		fail := func(reason string) {
			out.WriteString("error: " + cmd + ": " + reason + "\n")
		}
		opt := false
		switch cmd {
		case "mkdir":
			if len(args) > 0 && args[0] == "-p" {
				opt = true
				args = args[1:]
			}
		case "rm", "cp":
			if len(args) > 0 && args[0] == "-r" {
				opt = true
				args = args[1:]
			}
		case "pwd", "cd", "touch", "mv", "ls", "du", "find":
		default:
			fail("unknown command")
			continue
		}
		okc := true
		switch cmd {
		case "pwd":
			okc = len(args) == 0
		case "cd", "mkdir", "rm":
			okc = len(args) == 1
		case "touch", "mv", "cp":
			okc = len(args) == 2
		default:
			okc = len(args) <= 1
		}
		if !okc {
			fail("usage")
			continue
		}
		// validation
		bad := ""
		if cmd == "touch" {
			if !validPath(args[0]) {
				bad = "invalid path"
			} else {
				s := args[1]
				good := len(s) >= 1 && len(s) <= 10
				for i := 0; i < len(s) && good; i++ {
					if s[i] < '0' || s[i] > '9' {
						good = false
					}
				}
				if good {
					v, _ := strconv.ParseInt(s, 10, 64)
					if v > 1000000000 {
						good = false
					}
				}
				if !good {
					bad = "invalid size"
				}
			}
		} else {
			for _, a := range args {
				if !validPath(a) {
					bad = "invalid path"
					break
				}
			}
		}
		if bad != "" {
			fail(bad)
			continue
		}
		switch cmd {
		case "pwd":
			out.WriteString(absPath(cwd) + "\n")
		case "cd":
			n, e := resolveEx(args[0])
			if e != "" {
				fail(e)
			} else if !n.isDir {
				fail("not a directory")
			} else {
				cwd = n
			}
		case "mkdir":
			if opt {
				p := args[0]
				cur := cwd
				if strings.HasPrefix(p, "/") {
					cur = root
				}
				e := ""
				for _, c := range comps(p) {
					if c == "." {
						continue
					}
					if c == ".." {
						if cur != root {
							cur = cur.parent
						}
						continue
					}
					ch := cur.children[c]
					if ch == nil {
						d := newDir(c)
						attach(d, cur, c)
						cur = d
					} else if !ch.isDir {
						e = "not a directory"
						break
					} else {
						cur = ch
					}
				}
				if e != "" {
					fail(e)
				}
			} else {
				r := resolve(args[0])
				if r.err != "" {
					fail(r.err)
				} else if r.node != nil {
					fail("already exists")
				} else {
					attach(newDir(r.newName), r.parent, r.newName)
				}
			}
		case "touch":
			r := resolve(args[0])
			v, _ := strconv.ParseInt(args[1], 10, 64)
			if r.err != "" {
				fail(r.err)
			} else if r.node == nil {
				if r.trailing {
					fail("no such file or directory")
				} else {
					attach(&Node{sum: v}, r.parent, r.newName)
				}
			} else if r.node.isDir {
				fail("is a directory")
			} else {
				d := v - r.node.sum
				r.node.sum = v
				addUp(r.node.parent, d)
			}
		case "rm":
			n, e := resolveEx(args[0])
			if e != "" {
				fail(e)
			} else if !n.isDir {
				detach(n)
			} else if !opt {
				fail("is a directory")
			} else if isAncestorOrSelf(n, cwd) {
				fail("busy")
			} else {
				detach(n)
			}
		case "mv", "cp":
			src, e := resolveEx(args[0])
			if e != "" {
				fail(e)
				break
			}
			if cmd == "cp" && !opt && src.isDir {
				fail("is a directory")
				break
			}
			r := resolve(args[1])
			if r.err != "" {
				fail(r.err)
				break
			}
			var T *Node
			var N string
			if r.node == nil {
				if r.trailing {
					fail("no such file or directory")
					break
				}
				T, N = r.parent, r.newName
			} else if r.node.isDir {
				T, N = r.node, src.name
			} else {
				T, N = r.node.parent, r.node.name
			}
			if src.isDir && isAncestorOrSelf(src, T) {
				fail("into own subtree")
				break
			}
			if ex := T.children[N]; ex != nil {
				if ex == src {
					break
				}
				if ex.isDir || src.isDir {
					fail("already exists")
					break
				}
				detach(ex)
			}
			if cmd == "mv" {
				detach(src)
				attach(src, T, N)
			} else {
				c := deepCopy(src)
				attach(c, T, N)
			}
		case "ls":
			p := "."
			if len(args) == 1 {
				p = args[0]
			}
			n, e := resolveEx(p)
			if e != "" {
				fail(e)
			} else if !n.isDir {
				out.WriteString(n.name + " " + strconv.FormatInt(n.sum, 10) + "\n")
			} else {
				for _, k := range sortedKeys(n) {
					ch := n.children[k]
					if ch.isDir {
						out.WriteString(k + "/\n")
					} else {
						out.WriteString(k + " " + strconv.FormatInt(ch.sum, 10) + "\n")
					}
				}
			}
		case "du":
			p := "."
			if len(args) == 1 {
				p = args[0]
			}
			n, e := resolveEx(p)
			if e != "" {
				fail(e)
			} else {
				out.WriteString(strconv.FormatInt(n.sum, 10) + "\n")
			}
		case "find":
			p := "."
			if len(args) == 1 {
				p = args[0]
			}
			n, e := resolveEx(p)
			if e != "" {
				fail(e)
			} else {
				ap := absPath(n)
				if n == root {
					ap = ""
				}
				findRec(n, ap)
			}
		}
	}
}
```