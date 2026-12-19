```cpp
#include <bits/stdc++.h>
using namespace std;

struct Node {
    string name;
    Node* parent = nullptr;
    bool isDir = false;
    long long size = 0;
    map<string, unique_ptr<Node>> ch;
};

static unique_ptr<Node> rootOwner;
static Node* root_;
static Node* cwd_;
static string out;

static void emitErr(const string& cmd, const string& reason) {
    out += "error: " + cmd + ": " + reason + "\n";
}

static vector<string> splitPath(const string& p) {
    vector<string> parts;
    string cur;
    for (char c : p) {
        if (c == '/') {
            if (!cur.empty()) parts.push_back(cur);
            cur.clear();
        } else {
            cur += c;
        }
    }
    if (!cur.empty()) parts.push_back(cur);
    return parts;
}

static bool validName(const string& s) {
    if (s.size() < 1 || s.size() > 32) return false;
    if (s[0] == '-') return false;
    if (s == "." || s == "..") return false;
    for (char c : s) {
        bool ok = (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') ||
                  c == '.' || c == '_' || c == '-';
        if (!ok) return false;
    }
    return true;
}

static bool validPath(const string& p) {
    for (auto& c : splitPath(p)) {
        if (!(c == "." || c == ".." || validName(c))) return false;
    }
    return true;
}

struct Res {
    string err;
    Node* node = nullptr;
    Node* parent = nullptr;
    string name;
    bool isNew = false;
    bool trailing = false;
};

static Res resolve(const string& p) {
    Res R;
    auto parts = splitPath(p);
    bool absP = p[0] == '/';
    bool trailing = p.back() == '/';
    R.trailing = trailing;
    Node* cur = absP ? root_ : cwd_;
    size_t n = parts.size();
    for (size_t i = 0; i < n; i++) {
        if (!cur->isDir) {
            R.err = "not a directory";
            return R;
        }
        const string& c = parts[i];
        if (c == ".") continue;
        if (c == "..") {
            if (cur->parent) cur = cur->parent;
            continue;
        }
        auto it = cur->ch.find(c);
        if (it != cur->ch.end()) {
            cur = it->second.get();
            continue;
        }
        if (i == n - 1) {
            R.isNew = true;
            R.parent = cur;
            R.name = c;
            return R;
        }
        R.err = "no such file or directory";
        return R;
    }
    if (trailing && !cur->isDir) {
        R.err = "not a directory";
        return R;
    }
    R.node = cur;
    return R;
}

static Res resolveExisting(const string& p) {
    Res R = resolve(p);
    if (R.err.empty() && R.isNew) R.err = "no such file or directory";
    return R;
}

static string absPath(Node* n) {
    if (n == root_) return "/";
    vector<string> names;
    for (Node* x = n; x != root_; x = x->parent) names.push_back(x->name);
    string s;
    for (int i = (int)names.size() - 1; i >= 0; --i) {
        s += '/';
        s += names[i];
    }
    return s;
}

static unique_ptr<Node> cloneTree(const Node* src, Node* parent, const string& name) {
    auto n = make_unique<Node>();
    n->name = name;
    n->parent = parent;
    n->isDir = src->isDir;
    n->size = src->size;
    for (auto& kv : src->ch) {
        n->ch.emplace(kv.first, cloneTree(kv.second.get(), n.get(), kv.first));
    }
    return n;
}

static long long duSum(const Node* n) {
    if (!n->isDir) return n->size;
    long long s = 0;
    for (auto& kv : n->ch) s += duSum(kv.second.get());
    return s;
}

static void findRec(Node* n, const string& prefix) {
    if (n == root_) {
        out += "/\n";
    } else {
        out += prefix;
        if (n->isDir) out += "/";
        out += "\n";
    }
    for (auto& kv : n->ch) {
        findRec(kv.second.get(), prefix + "/" + kv.first);
    }
}

static Node* createDir(Node* parent, const string& name) {
    auto n = make_unique<Node>();
    n->isDir = true;
    n->name = name;
    n->parent = parent;
    Node* raw = n.get();
    parent->ch.emplace(name, move(n));
    return raw;
}

static void createFile(Node* parent, const string& name, long long size) {
    auto n = make_unique<Node>();
    n->isDir = false;
    n->name = name;
    n->parent = parent;
    n->size = size;
    parent->ch.emplace(name, move(n));
}

static void mkdirP(const string& p) {
    bool absP = p[0] == '/';
    Node* cur = absP ? root_ : cwd_;
    auto parts = splitPath(p);
    for (const string& c : parts) {
        if (!cur->isDir) {
            emitErr("mkdir", "not a directory");
            return;
        }
        if (c == ".") continue;
        if (c == "..") {
            if (cur->parent) cur = cur->parent;
            continue;
        }
        auto it = cur->ch.find(c);
        if (it != cur->ch.end()) {
            cur = it->second.get();
        } else {
            cur = createDir(cur, c);
        }
    }
    if (!cur->isDir) {
        emitErr("mkdir", "not a directory");
    }
}

static void processLine(const vector<string>& toks) {
    const string& cmd = toks[0];
    static const set<string> known = {"pwd", "cd", "mkdir", "touch", "rm", "mv", "cp", "ls", "du", "find"};
    if (!known.count(cmd)) {
        out += "error: " + cmd + ": unknown command\n";
        return;
    }
    vector<string> args(toks.begin() + 1, toks.end());
    bool optP = false, optR = false;
    if (cmd == "mkdir" && !args.empty() && args[0] == "-p") {
        optP = true;
        args.erase(args.begin());
    }
    if ((cmd == "rm" || cmd == "cp") && !args.empty() && args[0] == "-r") {
        optR = true;
        args.erase(args.begin());
    }
    size_t na = args.size();
    bool usageOk = false;
    if (cmd == "pwd") usageOk = na == 0;
    else if (cmd == "cd") usageOk = na == 1;
    else if (cmd == "mkdir") usageOk = na == 1;
    else if (cmd == "touch") usageOk = na == 2;
    else if (cmd == "rm") usageOk = na == 1;
    else if (cmd == "mv") usageOk = na == 2;
    else if (cmd == "cp") usageOk = na == 2;
    else usageOk = na <= 1;  // ls, du, find
    if (!usageOk) {
        emitErr(cmd, "usage");
        return;
    }

    // path validity
    vector<size_t> pathIdx;
    if (cmd == "cd" || cmd == "mkdir" || cmd == "rm" || cmd == "touch") pathIdx = {0};
    else if (cmd == "mv" || cmd == "cp") pathIdx = {0, 1};
    else if (na >= 1) pathIdx = {0};  // ls, du, find
    for (size_t idx : pathIdx) {
        if (idx < args.size() && !validPath(args[idx])) {
            emitErr(cmd, "invalid path");
            return;
        }
    }
    long long sizeVal = 0;
    if (cmd == "touch") {
        const string& s = args[1];
        bool ok = s.size() >= 1 && s.size() <= 10;
        if (ok) {
            for (char c : s) if (c < '0' || c > '9') { ok = false; break; }
        }
        if (ok) {
            sizeVal = stoll(s);
            if (sizeVal > 1000000000LL) ok = false;
        }
        if (!ok) {
            emitErr(cmd, "invalid size");
            return;
        }
    }

    if (cmd == "pwd") {
        out += absPath(cwd_) + "\n";
    } else if (cmd == "cd") {
        Res R = resolveExisting(args[0]);
        if (!R.err.empty()) { emitErr(cmd, R.err); return; }
        if (!R.node->isDir) { emitErr(cmd, "not a directory"); return; }
        cwd_ = R.node;
    } else if (cmd == "mkdir") {
        if (optP) {
            mkdirP(args[0]);
        } else {
            Res R = resolve(args[0]);
            if (!R.err.empty()) { emitErr(cmd, R.err); return; }
            if (R.isNew) {
                createDir(R.parent, R.name);
            } else {
                emitErr(cmd, "already exists");
            }
        }
    } else if (cmd == "touch") {
        Res R = resolve(args[0]);
        if (!R.err.empty()) { emitErr(cmd, R.err); return; }
        if (R.isNew) {
            if (R.trailing) { emitErr(cmd, "no such file or directory"); return; }
            createFile(R.parent, R.name, sizeVal);
        } else {
            if (R.node->isDir) { emitErr(cmd, "is a directory"); return; }
            R.node->size = sizeVal;
        }
    } else if (cmd == "rm") {
        Res R = resolveExisting(args[0]);
        if (!R.err.empty()) { emitErr(cmd, R.err); return; }
        Node* node = R.node;
        if (node->isDir && !optR) { emitErr(cmd, "is a directory"); return; }
        if (node->isDir && optR) {
            for (Node* x = cwd_; x; x = x->parent) {
                if (x == node) { emitErr(cmd, "busy"); return; }
            }
        }
        Node* p = node->parent;
        string nm = node->name;
        p->ch.erase(nm);
    } else if (cmd == "mv" || cmd == "cp") {
        Res R1 = resolveExisting(args[0]);
        if (!R1.err.empty()) { emitErr(cmd, R1.err); return; }
        Node* src = R1.node;
        if (cmd == "cp" && !optR && src->isDir) { emitErr(cmd, "is a directory"); return; }
        Res R2 = resolve(args[1]);
        if (!R2.err.empty()) { emitErr(cmd, R2.err); return; }
        if (R2.isNew && R2.trailing) { emitErr(cmd, "no such file or directory"); return; }
        Node* T;
        string N;
        if (R2.isNew) {
            T = R2.parent;
            N = R2.name;
        } else if (R2.node->isDir) {
            T = R2.node;
            N = src->name;
        } else {
            T = R2.node->parent;
            N = R2.node->name;
        }
        if (src->isDir) {
            for (Node* x = T; x; x = x->parent) {
                if (x == src) { emitErr(cmd, "into own subtree"); return; }
            }
        }
        auto it = T->ch.find(N);
        if (it != T->ch.end()) {
            Node* ex = it->second.get();
            if (ex == src) return;
            if (ex->isDir || src->isDir) { emitErr(cmd, "already exists"); return; }
        }
        if (cmd == "mv") {
            Node* oldParent = src->parent;
            string oldName = src->name;
            unique_ptr<Node> moved;
            {
                auto oit = oldParent->ch.find(oldName);
                moved = move(oit->second);
                oldParent->ch.erase(oit);
            }
            auto it2 = T->ch.find(N);
            if (it2 != T->ch.end()) T->ch.erase(it2);
            moved->name = N;
            moved->parent = T;
            T->ch.emplace(N, move(moved));
        } else {
            auto c = cloneTree(src, T, N);
            auto it2 = T->ch.find(N);
            if (it2 != T->ch.end()) T->ch.erase(it2);
            T->ch.emplace(N, move(c));
        }
    } else if (cmd == "ls") {
        string p = na >= 1 ? args[0] : ".";
        Res R = resolveExisting(p);
        if (!R.err.empty()) { emitErr(cmd, R.err); return; }
        Node* node = R.node;
        if (node->isDir) {
            for (auto& kv : node->ch) {
                out += kv.first;
                if (kv.second->isDir) {
                    out += "/\n";
                } else {
                    out += " " + to_string(kv.second->size) + "\n";
                }
            }
        } else {
            out += node->name + " " + to_string(node->size) + "\n";
        }
    } else if (cmd == "du") {
        string p = na >= 1 ? args[0] : ".";
        Res R = resolveExisting(p);
        if (!R.err.empty()) { emitErr(cmd, R.err); return; }
        out += to_string(duSum(R.node)) + "\n";
    } else if (cmd == "find") {
        string p = na >= 1 ? args[0] : ".";
        Res R = resolveExisting(p);
        if (!R.err.empty()) { emitErr(cmd, R.err); return; }
        Node* start = R.node;
        string prefix = (start == root_) ? string() : absPath(start);
        findRec(start, prefix);
    }
}

int main() {
    rootOwner = make_unique<Node>();
    rootOwner->isDir = true;
    root_ = rootOwner.get();
    cwd_ = root_;

    string line;
    while (getline(cin, line)) {
        if (!line.empty() && line.back() == '\r') line.pop_back();
        vector<string> toks;
        string cur;
        for (char c : line) {
            if (c == ' ' || c == '\t') {
                if (!cur.empty()) {
                    toks.push_back(cur);
                    cur.clear();
                }
            } else {
                cur += c;
            }
        }
        if (!cur.empty()) toks.push_back(cur);
        if (toks.empty()) continue;
        processLine(toks);
    }
    fwrite(out.data(), 1, out.size(), stdout);
    return 0;
}
```