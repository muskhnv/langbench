package main

import (
	"bufio"
	"io"
	"os"
	"slices"
	"strconv"
	"strings"
)

// fsError is a failure reason, printed as "error: CMD: REASON".
type fsError string

func (e fsError) Error() string { return string(e) }

const (
	errUnknown  fsError = "unknown command"
	errUsage    fsError = "usage"
	errPath     fsError = "invalid path"
	errSize     fsError = "invalid size"
	errNotDir   fsError = "not a directory"
	errNoEnt    fsError = "no such file or directory"
	errExists   fsError = "already exists"
	errIsDir    fsError = "is a directory"
	errBusy     fsError = "busy"
	errOwnTree  fsError = "into own subtree"
	maxFileSize         = 1_000_000_000
)

type node struct {
	name     string
	parent   *node // nil for the root
	isDir    bool
	size     int64   // file: its size; directory: total size of all files below it
	children []*node // directories only, sorted by name
}

// childIndex returns the position of name among d's children and whether it is there.
func (d *node) childIndex(name string) (int, bool) {
	return slices.BinarySearchFunc(d.children, name, func(c *node, name string) int {
		return strings.Compare(c.name, name)
	})
}

func (d *node) child(name string) *node {
	if i, ok := d.childIndex(name); ok {
		return d.children[i]
	}
	return nil
}

// attach makes n the child of d named n.name; d must not have such a child yet.
func (d *node) attach(n *node) {
	i, _ := d.childIndex(n.name)
	d.children = slices.Insert(d.children, i, n)
	n.parent = d
	d.addSize(n.size)
}

// detach takes n (not the root) out of its parent.
func (n *node) detach() {
	p := n.parent
	i, _ := p.childIndex(n.name)
	p.children = slices.Delete(p.children, i, i+1)
	p.addSize(-n.size)
	n.parent = nil
}

// addSize adds delta to the totals of d and all its ancestors.
func (d *node) addSize(delta int64) {
	for ; d != nil; d = d.parent {
		d.size += delta
	}
}

// inside reports whether n is top or a descendant of top.
func inside(top, n *node) bool {
	for ; n != nil; n = n.parent {
		if n == top {
			return true
		}
	}
	return false
}

func isName(s string) bool {
	if len(s) < 1 || len(s) > 32 || s[0] == '-' || s == "." || s == ".." {
		return false
	}
	for i := 0; i < len(s); i++ {
		c := s[i]
		ok := c >= 'a' && c <= 'z' || c >= 'A' && c <= 'Z' || c >= '0' && c <= '9' ||
			c == '.' || c == '_' || c == '-'
		if !ok {
			return false
		}
	}
	return true
}

func validPath(p string) bool {
	for _, c := range strings.Split(p, "/") {
		if c != "" && c != "." && c != ".." && !isName(c) {
			return false
		}
	}
	return true
}

func components(p string) []string {
	return slices.DeleteFunc(strings.Split(p, "/"), func(c string) bool { return c == "" })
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
	return v, v <= maxFileSize
}

type fileSystem struct {
	root, cwd *node
	out       *bufio.Writer
	free      []*node // removed entries, kept for reuse
}

// newNode returns a detached entry, reusing a removed one if possible: scripts
// that keep copying and deleting big subtrees would otherwise make the garbage
// collector do most of the work.
func (fs *fileSystem) newNode(name string, isDir bool, size int64) *node {
	k := len(fs.free)
	if k == 0 {
		return &node{name: name, isDir: isDir, size: size}
	}
	n := fs.free[k-1]
	fs.free = fs.free[:k-1]
	*n = node{name: name, isDir: isDir, size: size, children: n.children[:0]}
	return n
}

// remove detaches n and recycles every entry of its subtree.
func (fs *fileSystem) remove(n *node) {
	n.detach()
	var release func(*node)
	release = func(n *node) {
		for _, c := range n.children {
			release(c)
		}
		fs.free = append(fs.free, n)
	}
	release(n)
}

// clone returns a detached deep copy of src named name.
func (fs *fileSystem) clone(src *node, name string) *node {
	c := fs.newNode(name, src.isDir, src.size)
	for _, ch := range src.children {
		cc := fs.clone(ch, ch.name)
		cc.parent = c
		c.children = append(c.children, cc)
	}
	return c
}

func (fs *fileSystem) start(p string) *node {
	if strings.HasPrefix(p, "/") {
		return fs.root
	}
	return fs.cwd
}

// walk resolves p. If only the last component is a missing name, it returns
// the directory that would hold it and that name instead of failing.
func (fs *fileSystem) walk(p string) (*node, string, error) {
	cur := fs.start(p)
	comps := components(p)
	for i, c := range comps {
		if !cur.isDir {
			return nil, "", errNotDir
		}
		switch c {
		case ".":
		case "..":
			if cur.parent != nil {
				cur = cur.parent
			}
		default:
			child := cur.child(c)
			if child == nil {
				if i == len(comps)-1 {
					return cur, c, nil
				}
				return nil, "", errNoEnt
			}
			cur = child
		}
	}
	if strings.HasSuffix(p, "/") && !cur.isDir {
		return nil, "", errNotDir
	}
	return cur, "", nil
}

// lookup resolves p to an existing entry.
func (fs *fileSystem) lookup(p string) (*node, error) {
	n, newName, err := fs.walk(p)
	if err == nil && newName != "" {
		err = errNoEnt
	}
	return n, err
}

// lookupNew resolves p, also accepting a new path (with a trailing "/" only if slashOK).
func (fs *fileSystem) lookupNew(p string, slashOK bool) (*node, string, error) {
	n, newName, err := fs.walk(p)
	if err == nil && newName != "" && strings.HasSuffix(p, "/") && !slashOK {
		err = errNoEnt
	}
	return n, newName, err
}

func (fs *fileSystem) absPath(n *node) string {
	if n.parent == nil {
		return "/"
	}
	var parts []string
	for ; n.parent != nil; n = n.parent {
		parts = append(parts, n.name)
	}
	slices.Reverse(parts)
	return "/" + strings.Join(parts, "/")
}

func (fs *fileSystem) mkdirP(p string) error {
	cur := fs.start(p)
	for _, c := range components(p) {
		switch c {
		case ".":
		case "..":
			if cur.parent != nil {
				cur = cur.parent
			}
		default:
			child := cur.child(c)
			if child == nil {
				child = fs.newNode(c, true, 0)
				cur.attach(child)
			} else if !child.isDir {
				return errNotDir
			}
			cur = child
		}
	}
	return nil
}

// transfer implements mv (copy == false) and cp.
func (fs *fileSystem) transfer(srcPath, dstPath string, isCopy, recursive bool) error {
	src, err := fs.lookup(srcPath)
	if err != nil {
		return err
	}
	if isCopy && !recursive && src.isDir {
		return errIsDir
	}
	dst, newName, err := fs.lookupNew(dstPath, false)
	if err != nil {
		return err
	}
	var tdir *node
	var tname string
	switch {
	case newName != "":
		tdir, tname = dst, newName
	case dst.isDir:
		tdir, tname = dst, src.name
	default:
		tdir, tname = dst.parent, dst.name
	}
	if src.isDir && inside(src, tdir) {
		return errOwnTree
	}
	old := tdir.child(tname)
	if old == src {
		return nil
	}
	if old != nil && (old.isDir || src.isDir) {
		return errExists
	}
	if old != nil {
		fs.remove(old)
	}
	if isCopy {
		tdir.attach(fs.clone(src, tname))
	} else {
		src.detach()
		src.name = tname
		tdir.attach(src)
	}
	return nil
}

func (fs *fileSystem) printFile(n *node) {
	fs.out.WriteString(n.name)
	fs.out.WriteByte(' ')
	fs.out.WriteString(strconv.FormatInt(n.size, 10))
	fs.out.WriteByte('\n')
}

// find prints n and its subtree in preorder; path is n's absolute path
// without a trailing "/" ("" for the root).
func (fs *fileSystem) find(n *node, path []byte) {
	if !n.isDir {
		fs.out.Write(path)
		fs.out.WriteByte('\n')
		return
	}
	path = append(path, '/')
	fs.out.Write(path)
	fs.out.WriteByte('\n')
	for _, c := range n.children {
		fs.find(c, append(path, c.name...))
	}
}

type spec struct {
	option  string // recognized option, or ""
	minArgs int
	maxArgs int
}

var specs = map[string]spec{
	"pwd":   {"", 0, 0},
	"cd":    {"", 1, 1},
	"mkdir": {"-p", 1, 1},
	"touch": {"", 2, 2},
	"rm":    {"-r", 1, 1},
	"mv":    {"", 2, 2},
	"cp":    {"-r", 2, 2},
	"ls":    {"", 0, 1},
	"du":    {"", 0, 1},
	"find":  {"", 0, 1},
}

func (fs *fileSystem) run(cmd string, args []string) error {
	sp, known := specs[cmd]
	if !known {
		return errUnknown
	}
	opt := false
	if sp.option != "" && len(args) > 0 && args[0] == sp.option {
		opt, args = true, args[1:]
	}
	if len(args) < sp.minArgs || len(args) > sp.maxArgs {
		return errUsage
	}
	var size int64
	for i, a := range args {
		if cmd == "touch" && i == 1 {
			v, ok := validSize(a)
			if !ok {
				return errSize
			}
			size = v
		} else if !validPath(a) {
			return errPath
		}
	}
	p := "."
	if len(args) > 0 {
		p = args[0]
	}

	switch cmd {
	case "pwd":
		fs.out.WriteString(fs.absPath(fs.cwd))
		fs.out.WriteByte('\n')
	case "cd":
		n, err := fs.lookup(p)
		if err != nil {
			return err
		}
		if !n.isDir {
			return errNotDir
		}
		fs.cwd = n
	case "mkdir":
		if opt {
			return fs.mkdirP(p)
		}
		d, newName, err := fs.lookupNew(p, true)
		if err != nil {
			return err
		}
		if newName == "" {
			return errExists
		}
		d.attach(fs.newNode(newName, true, 0))
	case "touch":
		n, newName, err := fs.lookupNew(p, false)
		if err != nil {
			return err
		}
		switch {
		case newName != "":
			n.attach(fs.newNode(newName, false, size))
		case n.isDir:
			return errIsDir
		default:
			n.parent.addSize(size - n.size)
			n.size = size
		}
	case "rm":
		n, err := fs.lookup(p)
		if err != nil {
			return err
		}
		if n.isDir {
			if !opt {
				return errIsDir
			}
			if inside(n, fs.cwd) {
				return errBusy
			}
		}
		fs.remove(n)
	case "mv", "cp":
		return fs.transfer(args[0], args[1], cmd == "cp", opt)
	case "ls":
		n, err := fs.lookup(p)
		if err != nil {
			return err
		}
		if !n.isDir {
			fs.printFile(n)
			break
		}
		for _, c := range n.children {
			if c.isDir {
				fs.out.WriteString(c.name)
				fs.out.WriteString("/\n")
			} else {
				fs.printFile(c)
			}
		}
	case "du":
		n, err := fs.lookup(p)
		if err != nil {
			return err
		}
		fs.out.WriteString(strconv.FormatInt(n.size, 10))
		fs.out.WriteByte('\n')
	case "find":
		n, err := fs.lookup(p)
		if err != nil {
			return err
		}
		path := make([]byte, 0, 4096)
		if n != fs.root {
			path = append(path, fs.absPath(n)...)
		}
		fs.find(n, path)
	}
	return nil
}

func main() {
	data, err := io.ReadAll(bufio.NewReaderSize(os.Stdin, 1<<16))
	if err != nil {
		panic(err)
	}
	out := bufio.NewWriterSize(os.Stdout, 1<<16)
	defer out.Flush()

	root := &node{isDir: true}
	fs := &fileSystem{root: root, cwd: root, out: out}
	for line := range strings.SplitSeq(string(data), "\n") {
		tokens := strings.FieldsFunc(line, func(r rune) bool { return r == ' ' || r == '\t' })
		if len(tokens) == 0 {
			continue
		}
		if err := fs.run(tokens[0], tokens[1:]); err != nil {
			out.WriteString("error: " + tokens[0] + ": " + err.Error() + "\n")
		}
	}
}
