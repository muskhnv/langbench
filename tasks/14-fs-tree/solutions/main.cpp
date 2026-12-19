// In-memory file system: a tree of entries driven by shell-like commands.
#include <algorithm>
#include <cstdint>
#include <iostream>
#include <memory>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

namespace {

// A failure reason, printed as "error: CMD: REASON".
struct Error {
    std::string_view reason;
};

constexpr Error kUnknown{"unknown command"};
constexpr Error kUsage{"usage"};
constexpr Error kBadPath{"invalid path"};
constexpr Error kBadSize{"invalid size"};
constexpr Error kNotDir{"not a directory"};
constexpr Error kNoEntry{"no such file or directory"};
constexpr Error kExists{"already exists"};
constexpr Error kIsDir{"is a directory"};
constexpr Error kBusy{"busy"};
constexpr Error kOwnSubtree{"into own subtree"};

constexpr std::int64_t kMaxFileSize = 1'000'000'000;

struct Node {
    Node(std::string name, bool isDir, std::int64_t size)
        : name(std::move(name)), isDir(isDir), size(size) {}

    std::string name;
    Node* parent = nullptr;  // nullptr for the root and for detached entries
    bool isDir;
    std::int64_t size;  // file: its size; directory: total size of all files below it
    std::vector<std::unique_ptr<Node>> children;  // directories only, sorted by name

    // The first child whose name is not less than childName.
    auto lowerBound(std::string_view childName) {
        return std::lower_bound(children.begin(), children.end(), childName,
                                [](const auto& c, std::string_view n) { return c->name < n; });
    }

    Node* child(std::string_view childName) {
        auto it = lowerBound(childName);
        return it != children.end() && (*it)->name == childName ? it->get() : nullptr;
    }
};

// Adds delta to the totals of d and all its ancestors.
void addSize(Node* d, std::int64_t delta) {
    for (; d != nullptr; d = d->parent) d->size += delta;
}

// Makes n a child of dir; dir must not have a child with that name yet.
void attach(Node* dir, std::unique_ptr<Node> n) {
    n->parent = dir;
    addSize(dir, n->size);
    auto pos = dir->lowerBound(n->name);
    dir->children.insert(pos, std::move(n));
}

// Takes n (not the root) out of its parent and hands over its ownership.
std::unique_ptr<Node> detach(Node* n) {
    Node* p = n->parent;
    auto pos = p->lowerBound(n->name);
    auto owner = std::move(*pos);
    p->children.erase(pos);
    addSize(p, -n->size);
    n->parent = nullptr;
    return owner;
}

// Hands out detached entries, reusing those of removed subtrees: scripts that
// keep copying and deleting big subtrees would otherwise spend most of their
// time allocating and freeing nodes.
class NodePool {
public:
    std::unique_ptr<Node> make(std::string_view name, bool isDir, std::int64_t size) {
        if (free_.empty()) return std::make_unique<Node>(std::string(name), isDir, size);
        auto n = std::move(free_.back());
        free_.pop_back();
        n->name.assign(name);
        n->isDir = isDir;
        n->size = size;
        return n;
    }

    // Takes back n together with its whole subtree.
    void recycle(std::unique_ptr<Node> n) {
        for (auto& child : std::exchange(n->children, {})) recycle(std::move(child));
        n->parent = nullptr;
        free_.push_back(std::move(n));
    }

    // A detached deep copy of src named name.
    std::unique_ptr<Node> clone(const Node& src, std::string_view name) {
        auto copy = make(name, src.isDir, src.size);
        copy->children.reserve(src.children.size());
        for (const auto& child : src.children) {
            auto c = clone(*child, child->name);
            c->parent = copy.get();
            copy->children.push_back(std::move(c));
        }
        return copy;
    }

private:
    std::vector<std::unique_ptr<Node>> free_;
};

// True if n is top or a descendant of top.
bool inside(const Node* top, const Node* n) {
    for (; n != nullptr; n = n->parent)
        if (n == top) return true;
    return false;
}

std::vector<std::string_view> split(std::string_view s, std::string_view seps, bool keepEmpty) {
    std::vector<std::string_view> parts;
    while (true) {
        size_t end = s.find_first_of(seps);
        std::string_view part = s.substr(0, end);
        if (keepEmpty || !part.empty()) parts.push_back(part);
        if (end == std::string_view::npos) return parts;
        s.remove_prefix(end + 1);
    }
}

bool isName(std::string_view s) {
    if (s.empty() || s.size() > 32 || s[0] == '-' || s == "." || s == "..") return false;
    return std::all_of(s.begin(), s.end(), [](char c) {
        return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') ||
               c == '.' || c == '_' || c == '-';
    });
}

bool isValidPath(std::string_view p) {
    auto parts = split(p, "/", true);
    return std::all_of(parts.begin(), parts.end(), [](std::string_view c) {
        return c.empty() || c == "." || c == ".." || isName(c);
    });
}

std::int64_t parseSize(std::string_view s) {
    if (s.empty() || s.size() > 10) throw kBadSize;
    std::int64_t v = 0;
    for (char c : s) {
        if (c < '0' || c > '9') throw kBadSize;
        v = v * 10 + (c - '0');
    }
    if (v > kMaxFileSize) throw kBadSize;
    return v;
}

// The result of resolving a path: an existing entry (newName empty), or the
// directory that would hold a missing last component named newName.
struct Walk {
    Node* node;
    std::string_view newName;
};

struct Spec {
    std::string_view name;
    std::string_view option;  // the recognized option, or empty
    size_t minArgs, maxArgs;
};

constexpr Spec kSpecs[] = {
    {"pwd", "", 0, 0},    {"cd", "", 1, 1}, {"mkdir", "-p", 1, 1}, {"touch", "", 2, 2},
    {"rm", "-r", 1, 1},   {"mv", "", 2, 2}, {"cp", "-r", 2, 2},    {"ls", "", 0, 1},
    {"du", "", 0, 1},     {"find", "", 0, 1},
};

class FileSystem {
public:
    explicit FileSystem(std::ostream& out) : out_(out) {}

    void run(std::string_view cmd, std::vector<std::string_view> args) {
        auto spec = std::find_if(std::begin(kSpecs), std::end(kSpecs),
                                 [&](const Spec& s) { return s.name == cmd; });
        if (spec == std::end(kSpecs)) throw kUnknown;
        bool opt = false;
        if (!spec->option.empty() && !args.empty() && args[0] == spec->option) {
            opt = true;
            args.erase(args.begin());
        }
        if (args.size() < spec->minArgs || args.size() > spec->maxArgs) throw kUsage;
        std::int64_t size = 0;
        for (size_t i = 0; i < args.size(); ++i) {
            if (cmd == "touch" && i == 1) size = parseSize(args[i]);
            else if (!isValidPath(args[i])) throw kBadPath;
        }
        std::string_view p = args.empty() ? "." : args[0];

        if (cmd == "pwd") out_ << absPath(cwd_) << '\n';
        else if (cmd == "cd") cd(p);
        else if (cmd == "mkdir" && opt) mkdirParents(p);
        else if (cmd == "mkdir") mkdir(p);
        else if (cmd == "touch") touch(p, size);
        else if (cmd == "rm") rm(p, opt);
        else if (cmd == "mv" || cmd == "cp") transfer(args[0], args[1], cmd == "cp", opt);
        else if (cmd == "ls") ls(p);
        else if (cmd == "du") out_ << lookup(p)->size << '\n';
        else if (cmd == "find") find(p);
    }

private:
    Node* start(std::string_view p) const { return p.starts_with('/') ? root_.get() : cwd_; }

    // Resolves p; a missing last name yields a new path instead of an error.
    Walk walk(std::string_view p) const {
        Node* cur = start(p);
        auto comps = split(p, "/", false);
        for (size_t i = 0; i < comps.size(); ++i) {
            if (!cur->isDir) throw kNotDir;
            std::string_view c = comps[i];
            if (c == ".") continue;
            if (c == "..") {
                if (cur->parent != nullptr) cur = cur->parent;
                continue;
            }
            Node* next = cur->child(c);
            if (next == nullptr) {
                if (i + 1 == comps.size()) return {cur, c};
                throw kNoEntry;
            }
            cur = next;
        }
        if (p.ends_with('/') && !cur->isDir) throw kNotDir;
        return {cur, {}};
    }

    // Resolves p to an existing entry.
    Node* lookup(std::string_view p) const {
        Walk w = walk(p);
        if (!w.newName.empty()) throw kNoEntry;
        return w.node;
    }

    // Resolves p, also accepting a new path (ending with "/" only if slashOk).
    Walk lookupNew(std::string_view p, bool slashOk = false) const {
        Walk w = walk(p);
        if (!w.newName.empty() && p.ends_with('/') && !slashOk) throw kNoEntry;
        return w;
    }

    static std::string absPath(const Node* n) {
        if (n->parent == nullptr) return "/";
        std::vector<std::string_view> names;
        for (; n->parent != nullptr; n = n->parent) names.push_back(n->name);
        std::string path;
        for (auto it = names.rbegin(); it != names.rend(); ++it) {
            path += '/';
            path += *it;
        }
        return path;
    }

    void cd(std::string_view p) {
        Node* n = lookup(p);
        if (!n->isDir) throw kNotDir;
        cwd_ = n;
    }

    void mkdir(std::string_view p) {
        Walk w = lookupNew(p, true);
        if (w.newName.empty()) throw kExists;
        attach(w.node, pool_.make(w.newName, true, 0));
    }

    // Directories created before an error are kept.
    void mkdirParents(std::string_view p) {
        Node* cur = start(p);
        for (std::string_view c : split(p, "/", false)) {
            if (c == ".") continue;
            if (c == "..") {
                if (cur->parent != nullptr) cur = cur->parent;
                continue;
            }
            Node* next = cur->child(c);
            if (next == nullptr) {
                auto dir = pool_.make(c, true, 0);
                next = dir.get();
                attach(cur, std::move(dir));
            } else if (!next->isDir) {
                throw kNotDir;
            }
            cur = next;
        }
    }

    void touch(std::string_view p, std::int64_t size) {
        Walk w = lookupNew(p);
        if (!w.newName.empty()) {
            attach(w.node, pool_.make(w.newName, false, size));
        } else if (w.node->isDir) {
            throw kIsDir;
        } else {
            addSize(w.node->parent, size - w.node->size);
            w.node->size = size;
        }
    }

    void rm(std::string_view p, bool recursive) {
        Node* n = lookup(p);
        if (n->isDir) {
            if (!recursive) throw kIsDir;
            if (inside(n, cwd_)) throw kBusy;  // always true for the root
        }
        pool_.recycle(detach(n));
    }

    // mv (isCopy false) and cp.
    void transfer(std::string_view srcPath, std::string_view dstPath, bool isCopy, bool recursive) {
        Node* src = lookup(srcPath);
        if (isCopy && !recursive && src->isDir) throw kIsDir;
        Walk dst = lookupNew(dstPath);
        Node* tdir;
        std::string name;
        if (!dst.newName.empty()) {
            tdir = dst.node;
            name = dst.newName;
        } else if (dst.node->isDir) {
            tdir = dst.node;
            name = src->name;
        } else {
            tdir = dst.node->parent;
            name = dst.node->name;
        }
        if (src->isDir && inside(src, tdir)) throw kOwnSubtree;
        if (Node* old = tdir->child(name)) {
            if (old == src) return;
            if (old->isDir || src->isDir) throw kExists;
            pool_.recycle(detach(old));
        }
        if (isCopy) {
            attach(tdir, pool_.clone(*src, name));
        } else {
            auto moved = detach(src);
            moved->name = std::move(name);
            attach(tdir, std::move(moved));
        }
    }

    void printFile(const Node& n) { out_ << n.name << ' ' << n.size << '\n'; }

    void ls(std::string_view p) {
        const Node* n = lookup(p);
        if (!n->isDir) {
            printFile(*n);
            return;
        }
        for (const auto& child : n->children) {
            if (child->isDir) out_ << child->name << "/\n";
            else printFile(*child);
        }
    }

    void find(std::string_view p) {
        const Node* n = lookup(p);
        std::string path = n == root_.get() ? "" : absPath(n);
        findFrom(*n, path);
    }

    // Prints n's subtree in preorder; path is n's absolute path without a
    // trailing "/" ("" for the root) and is restored before returning.
    void findFrom(const Node& n, std::string& path) {
        if (!n.isDir) {
            out_ << path << '\n';
            return;
        }
        path += '/';
        out_ << path << '\n';
        for (const auto& child : n.children) {
            size_t len = path.size();
            path += child->name;
            findFrom(*child, path);
            path.resize(len);
        }
        path.pop_back();
    }

    std::ostream& out_;
    NodePool pool_;
    std::unique_ptr<Node> root_ = std::make_unique<Node>("", true, 0);
    Node* cwd_ = root_.get();
};

}  // namespace

int main() {
    std::ios::sync_with_stdio(false);
    std::cin.tie(nullptr);
    FileSystem fs(std::cout);
    std::string line;
    while (std::getline(std::cin, line)) {
        auto tokens = split(line, " \t", false);
        if (tokens.empty()) continue;
        std::string_view cmd = tokens[0];
        tokens.erase(tokens.begin());
        try {
            fs.run(cmd, std::move(tokens));
        } catch (const Error& e) {
            std::cout << "error: " << cmd << ": " << e.reason << '\n';
        }
    }
}
