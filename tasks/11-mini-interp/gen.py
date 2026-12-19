import random
import re

INT_MIN, INT_MAX = -(1 << 63), (1 << 63) - 1

# ---------------------------------------------------------------- small focused programs

SMALL = [
    # empty program, comments only
    "",
    "# nothing here\n   \n\t# still nothing\n",
    # precedence and associativity
    """print 2 + 3 * 4;
print (2 + 3) * 4;
print 10 - 4 - 3;
print 100 / 10 / 5;
print 2 * 3 % 4;
print 7 % 4 * 3;
print -2 * -3;
print !0 * 5;
print !5 + 1;
print - - 4;
print -(-(4));
print 1 + 2 < 4;
print 3 < 2 == 0;
print 2 >= 2 != 3 <= 2;
print 1 == 1 && 2 < 1 || 1;
print 0 || 1 && 0;
print !1 || !0 && 7;
let a = [5, 6];
print -a[1];
print !a[0];
print [1, 2, 3][2] * 2;
print a[0]-a[1];
print 1--1;
print !-5;
print -!5;
""",
    # truncating division and remainder
    """print 7 / 2;
print -7 / 2;
print 7 / -2;
print -7 / -2;
print 7 % 3;
print -7 % 3;
print 7 % -3;
print -7 % -3;
print 0 / 5;
print 0 % -5;
print 1 / 3;
print -1 / 3;
print -1 % 3;
let m = -9223372036854775807 - 1;
print m;
print m % -1;
print m / 1;
print m % 7;
print m / 7;
print m % m;
print m / m;
print 9223372036854775807 % 10;
print 9223372036854775807 / -1;
""",
    # division by zero after output, on a continuation line
    """print 10 / 3;
let z = 3 - 3;
print 10
  % z;
print 1;
""",
    """let a = [4, 0];
print a[0] / a[1] + 1 / 0;
""",
    # overflow: + - * unary -, and exact boundaries that do fit
    """print 9223372036854775807 + 0;
print 9223372036854775806 + 1;
print -9223372036854775807 - 1;
print 9223372036854775807 + 1;
print 5;
""",
    """let m = -9223372036854775807 - 1;
print m + 9223372036854775807;
print m - 1;
""",
    """print 4611686018427387904 * -2;
print -3037000499 * 3037000499;
print 3037000500 * 3037000500;
""",
    """let a = 4611686018427387904;
print -a * 2;
print -(a * 2);
""",
    """let m = -9223372036854775807 - 1;
print m;
print -m;
""",
    """let m = -9223372036854775807 - 1;
print m % -1;
print m / -1;
""",
    # integer literals
    """print 9223372036854775807;
print 0009223372036854775807;
print 000;
print 12+3;
""",
    """print 1;
print -9223372036854775808;
""",
    """print 1;
print 2;
let big = 99999999999999999999;
print 3 4;
""",
    # short-circuit
    """fn t(x) {
  print x;
  return x;
}
print t(0) && t(1);
print t(1) && t(0);
print t(2) && t(3);
print t(1) || t(2);
print t(0) || t(3);
print t(0) || t(0);
print 5 && 7;
print 0 || -3;
let a = [1];
print 0 && a;
print 1 || a;
print 0 && 1 / 0;
print 1 || a[9];
print 1 && a;
""",
    """let a = array(3);
let i = 5;
if (i < len(a) && a[i] == 0) {
  print 1;
} else {
  print 0;
}
if (i >= len(a) || a[i] == 0) {
  print 2;
}
print [1] || 1;
""",
    # comparisons do not chain
    """print 1 < 2;
print (1 < 2) < 3;
print 1 < 2 < 3;
""",
    """let a = 1;
let b = 1;
print a == b
  == 1;
""",
    # block scoping and shadowing
    """let x = 1;
{
  let x = 2;
  print x;
  x = 3;
  print x;
}
print x;
if (1) {
  let y = 5;
  x = x + y;
}
print x;
let i = 0;
while (i < 3) {
  let x = i * 10;
  print x;
  i = i + 1;
}
print x;
{
  let x = x + 100;
  print x;
  {
    let x = x * 2;
    print x;
  }
  print x;
}
print x;
""",
    """let i = 0;
while (i < 2) {
  let t = i;
  i = i + 1;
}
if (1) {
  let y = 5;
  print y;
}
print i;
print y;
""",
    """let q = 1;
{
  let q = q + 1;
  print q;
}
print q;
let w = w;
""",
    """fn f(n) {
  {
    let n = n * 2;
    print n;
  }
  return n;
}
print f(4);
""",
    """let a = 1;
if (0) {
  print undefinedname;
  nosuch(1, 2);
}
print a;
z = 5;
""",
    # functions do not see top-level or caller variables
    """let g = 10;
fn f() {
  return g;
}
print g;
print f();
""",
    """fn inner() {
  return v + 1;
}
fn outer() {
  let v = 3;
  return inner();
}
print 7;
print outer();
""",
    # parameters by value, calls before definition, mutual recursion, return values
    """print inc(5);
fn inc(n) {
  n = n + 1;
  return n;
}
let n = 5;
print inc(n);
print n;
fn even(k) {
  if (k == 0) { return 1; }
  return odd(k - 1);
}
fn odd(k) {
  if (k == 0) { return 0; }
  return even(k - 1);
}
print even(10);
print odd(7);
print even(7);
fn nothing() {
}
fn early(x) {
  if (x) { return; }
  return 5;
}
print nothing();
print early(1);
print early(0);
fn pair(a, b) {
  return [a, b];
}
print pair(1, pair(2, 3));
fn f(f) {
  let g = f * 2;
  return g;
}
let f = 4;
print f(f);
""",
    # arrays are references
    """let a = [1, 2, 3];
let b = a;
b[0] = 100;
print a;
fn set(arr, i, v) {
  arr[i] = v;
}
set(a, 2, 7);
print b;
let c = [a, a];
c[0][1] = -1;
print c;
print a == b;
print a == [100, -1, 7];
print [] == [];
print a != c[1];
let m = array(2);
m[0] = array(2);
m[1] = m[0];
m[1][1] = 5;
print m;
fn mk() {
  return [0, 0];
}
let p = mk();
let q = mk();
print p == q;
fn first(x) {
  return x[0];
}
let r = [[9]];
let fr = first(r);
fr[0] = 8;
print r;
print first(r) == fr;
fn replace(x) {
  x = [42];
  return x;
}
print replace(a);
print a;
""",
    # printing nested, empty, shared and cyclic arrays
    """print array(0);
print [[], [[]], [1, [2, [3]]]];
print len([1, 2, 3]);
print len(array(5));
print len([]);
let a = [1, 2];
a[1] = a;
print a;
print len(a[1][1]);
let b = [7];
print [b, b, [b]];
let c = [0, 0];
let d = [c];
c[0] = d;
c[1] = c;
print c;
print d;
let e = [];
print [e, [e, e]];
let s = [1, 2];
let t = [s, s];
s[0] = t;
print t;
""",
    # index errors
    """let a = array(3);
a[2] = 4;
print a[2];
print a[-1];
""",
    """let a = [1, 2, 3];
print a;
a
  [3] = 1;
""",
    """let g = [[1, 2], [3]];
print g[0][1];
print g[1][1];
""",
    # type errors, one per program
    """print 1;
print [1] + 1;
""",
    """let a = [1];
print 2;
if (
  a
) {
  print 3;
}
""",
    """let i = 0;
while (i < 2) {
  i = i + 1;
}
while (array(1)) {
  i = 0;
}
""",
    """print len([4]);
print len(5);
""",
    """let a = 5;
print a[0];
""",
    """print [1] < [2];
""",
    """print 7 / 7;
print [1] / 0;
""",
    """let a = [1, 2];
a[0];
5;
a[0] + a[1];
a[2];
""",
    """let x = [0];
print x == x;
print x
  != 0;
""",
    """let a = [10, 20];
print a[1];
print a[[0]];
""",
    """print array(2);
print array([2]);
""",
    """print -1;
print -[1];
""",
    """print !0;
print ![];
""",
    """let n = 0;
let a = [1, 2];
a[n] = 5;
print a;
n[0] = 1;
""",
    """let a = [1, 2, 3];
print 0 || a;
""",
    # negative size
    """print array(0);
print array(1);
print array(-1);
""",
    # undefined function and wrong argument count are runtime errors; checked before the arguments
    """fn t(x) {
  print x;
  return x;
}
if (0) {
  missing();
  t(1, 2);
}
print t(5);
print missing(t(6));
""",
    """fn t(x) {
  print x;
  return x;
}
fn g(a, b) {
  return a + b;
}
print g(t(1), t(2));
print g(t(3));
""",
    # call depth
    """fn down(n) {
  if (n == 0) {
    return 0;
  }
  return 1 +
    down(n - 1);
}
print down(10);
print down(999);
print down(1000);
""",
    """fn p(n) {
  return n + 1;
}
fn r(n) {
  return r(
    p(n));
}
print r(0);
""",
    """fn ping(n) {
  if (n == 0) { return 0; }
  return pong(n - 1) + 1;
}
fn pong(n) {
  if (n == 0) { return 0; }
  return ping(n - 1) + 1;
}
print ping(999);
let s = 0;
let i = 0;
while (i < 10) {
  s = s + ping(990 + i);
  i = i + 1;
}
print s;
print pong(1000);
""",
    # break and continue
    """let i = 0;
while (i < 3) {
  let j = 0;
  while (1) {
    j = j + 1;
    if (j > 3) {
      break;
    }
    if (j == 2) {
      continue;
    }
    print i * 10 + j;
  }
  i = i + 1;
}
print i;
let k = 0;
while (k < 10) {
  k = k + 1;
  {
    if (k % 2 == 0) { continue; }
  }
  if (k > 7) { break; }
  print k;
}
print k;
fn find(a, v) {
  let i = 0;
  while (i < len(a)) {
    if (a[i] == v) {
      return i;
    }
    i = i + 1;
  }
  return -1;
}
print find([4, 5, 6], 6);
print find([4, 5, 6], 7);
""",
    # if / else if / else
    """fn sign(x) {
  if (x < 0) {
    return -1;
  } else if (x == 0) {
    return 0;
  } else {
    return 1;
  }
}
print sign(-5);
print sign(0);
print sign(9);
let i = 0;
while (i < 5) {
  if (i == 0) { print 100; }
  else if (i == 1) { print 101; }
  else if (i == 2) { print 102; }
  else { print 199; }
  i = i + 1;
}
if (-3) { print 1; } else { print 0; }
""",
    # assignment evaluation order
    """fn t(x) {
  print x;
  return x;
}
let a = [0, 0];
a[t(1)] = t(2);
print a;
let x = 1;
{
  let x = x * 10;
  print x;
}
a[t(5)] = t(3);
""",
    """fn t(x) {
  print x;
  return x;
}
let a = [[0]];
a[t(0)][t(0)] = t(1);
print a;
a[t(9)][t(0)] = t(1);
""",
    """fn t(x) {
  print x;
  return x;
}
print t(1);
zz = t(3);
""",
    """fn swap(m) {
  m[0] = [7, 7];
  return 1;
}
let m = [[1, 2]];
let old = m[0];
m[0][1] = swap(m);
print m;
print old;
""",
    """let a = [1, 2];
let i = 0;
a[i] = [3];
print a;
a[0][0] = 1 / 0;
""",
    # error line numbers inside multi-line expressions
    """let a = [1,
  2,
  3];
print a[1]
  + a
  [5];
""",
    """let x = 9223372036854775807;
let y =
  x
  -
  1
  +
  2;
""",
    # syntax errors
    """let x = 1;
while (x < 10) {
  x = x * 2;
}
if (x > 5) {
  break;
}
print x;
""",
    """fn f() {
  print 1;
  continue;
}
while (1) {
  f();
}
""",
    """print 1;
return 2;
""",
    """fn a(x) {
  return x;
}
fn b(y) {
  return y;
}
fn a(z) {
  return z;
}
""",
    """fn f(a, b,
      a) {
  return a;
}
""",
    """let x = 1;
{
  let x = 2;
}
let y = 2;
let x = 3;
""",
    """fn f(n) {
  let m = 1;
  let n = 2;
  return m;
}
""",
    """print 1;
if (1) {
  fn g() {
    return 1;
  }
}
""",
    """fn main() {
  let i = 0;
  while (i < 3) {
    i = i + 1;
  }
# missing closing brace

# and trailing comments
""",
    """print 1
""",
    """print 1;
print 2 +;
print 3 $ 4;
""",
    """print 1;
print 2; # $ inside a comment is fine
let a = 3 & 4;
""",
    """let a = 1;
(a) = 2;
""",
    """fn f() { return [1]; }
let a = 1;
f()[0] = 2;
""",
    """let a = 1;
a + 1 = 2;
""",
    """print 1;
;
""",
    """let x = 1;
if (x)
  print x;
""",
    """let a = [1, 2,];
""",
    """fn f(x) { return x; }
print f(1,
  );
""",
    """let if = 3;
""",
    """let len = 3;
""",
    """print 1;
} else {
""",
    """print 1;
print 2;
print array;
""",
    """let x = 1;
x = = 2;
""",
    """print 1 < 2;
print 3 = 3;
""",
    """let a = 1;
if (a) {
  print a;
}
else print 2;
""",
    """print 9223372036854775807;
print 1 + 9223372036854775808;
""",
    """print 1 2;
let = 4;
""",
    """let x = 5 # comment
;
print x;
print x
""",
]

# ---------------------------------------------------------------- larger programs

SORTS = """# pseudo-random data, then three sorting algorithms
fn rng(state) {
  state[0] = (state[0] * 1103515245 + 12345) % 2147483648;
  return state[0];
}
fn make(n, seed) {
  let st = [seed];
  let a = array(n);
  let i = 0;
  while (i < n) {
    a[i] = rng(st) % 2001 - 1000;
    i = i + 1;
  }
  return a;
}
fn copy(a) {
  let b = array(len(a));
  let i = 0;
  while (i < len(a)) { b[i] = a[i]; i = i + 1; }
  return b;
}
fn insertion(a) {
  let i = 1;
  while (i < len(a)) {
    let v = a[i];
    let j = i - 1;
    while (j >= 0 && a[j] > v) {
      a[j + 1] = a[j];
      j = j - 1;
    }
    a[j + 1] = v;
    i = i + 1;
  }
}
fn quick(a, lo, hi) {
  if (lo >= hi) { return; }
  let p = a[(lo + hi) / 2];
  let i = lo;
  let j = hi;
  while (i <= j) {
    while (a[i] < p) { i = i + 1; }
    while (a[j] > p) { j = j - 1; }
    if (i <= j) {
      let t = a[i];
      a[i] = a[j];
      a[j] = t;
      i = i + 1;
      j = j - 1;
    }
  }
  quick(a, lo, j);
  quick(a, i, hi);
}
fn merge_sort(a) {
  let n = len(a);
  if (n < 2) { return a; }
  let l = array(n / 2);
  let r = array(n - n / 2);
  let i = 0;
  while (i < n) {
    if (i < n / 2) { l[i] = a[i]; } else { r[i - n / 2] = a[i]; }
    i = i + 1;
  }
  l = merge_sort(l);
  r = merge_sort(r);
  let out = array(n);
  let x = 0;
  let y = 0;
  let k = 0;
  while (k < n) {
    if (y >= len(r) || x < len(l) && l[x] <= r[y]) {
      out[k] = l[x];
      x = x + 1;
    } else {
      out[k] = r[y];
      y = y + 1;
    }
    k = k + 1;
  }
  return out;
}
fn same(a, b) {
  if (len(a) != len(b)) { return 0; }
  let i = 0;
  while (i < len(a)) {
    if (a[i] != b[i]) { return 0; }
    i = i + 1;
  }
  return 1;
}
let data = make(120, 7);
print data;
let s1 = copy(data);
insertion(s1);
let s2 = copy(data);
quick(s2, 0, len(s2) - 1);
let s3 = merge_sort(data);
print s1;
print same(s1, s2);
print same(s2, s3);
print s3 == data;
print [s1[0], s1[len(s1) - 1]];
let small = make(5, 99);
quick(small, 0, 4);
print small;
print rng([2147483647]);
"""

BIGNUM = """# arbitrary precision with little-endian base-10 digit arrays
fn trim(d) {
  let n = len(d);
  while (n > 1 && d[n - 1] == 0) { n = n - 1; }
  let r = array(n);
  let i = 0;
  while (i < n) { r[i] = d[i]; i = i + 1; }
  return r;
}
fn mul_small(d, m) {
  let r = array(len(d) + 20);
  let carry = 0;
  let i = 0;
  while (i < len(r)) {
    let cur = carry;
    if (i < len(d)) { cur = cur + d[i] * m; }
    r[i] = cur % 10;
    carry = cur / 10;
    i = i + 1;
  }
  return trim(r);
}
fn add(a, b) {
  let n = len(a);
  if (len(b) > n) { n = len(b); }
  let r = array(n + 1);
  let carry = 0;
  let i = 0;
  while (i < n + 1) {
    let s = carry;
    if (i < len(a)) { s = s + a[i]; }
    if (i < len(b)) { s = s + b[i]; }
    r[i] = s % 10;
    carry = s / 10;
    i = i + 1;
  }
  return trim(r);
}
fn show(d) {
  # most significant digit first
  let r = array(len(d));
  let i = 0;
  while (i < len(d)) { r[i] = d[len(d) - 1 - i]; i = i + 1; }
  print r;
}
let f = [1];
let k = 1;
while (k <= 40) {
  f = mul_small(f, k);
  k = k + 1;
}
show(f);
let a = [0];
let b = [1];
let i = 0;
while (i < 150) {
  let c = add(a, b);
  a = b;
  b = c;
  i = i + 1;
}
show(a);
print len(a);
let p = [1];
i = 0;
while (i < 64) { p = mul_small(p, 2); i = i + 1; }
show(p);
# now the same in native integers until it overflows
let x = 1;
let n = 1;
while (1) {
  x = x * n;
  print x;
  n = n + 1;
}
"""

TREES = """# binary trees as nested arrays: [] is empty, [left, value, right] a node
fn insert(t, v) {
  if (len(t) == 0) { return [[], v, []]; }
  if (v < t[1]) { t[0] = insert(t[0], v); }
  else if (v > t[1]) { t[2] = insert(t[2], v); }
  return t;
}
fn height(t) {
  if (len(t) == 0) { return 0; }
  let a = height(t[0]);
  let b = height(t[2]);
  if (a > b) { return a + 1; }
  return b + 1;
}
fn inorder(t, out, pos) {
  if (len(t) == 0) { return pos; }
  pos = inorder(t[0], out, pos);
  out[pos] = t[1];
  return inorder(t[2], out, pos + 1);
}
fn count(t) {
  if (len(t) == 0) { return 0; }
  return count(t[0]) + 1 + count(t[2]);
}
let t = [];
let i = 0;
let x = 17;
while (i < 60) {
  x = (x * 31 + 7) % 101;
  t = insert(t, x);
  i = i + 1;
}
let n = count(t);
print n;
print height(t);
let out = array(n);
print inorder(t, out, 0);
print out;
let small = insert(insert(insert([], 2), 1), 3);
print small;
# a degenerate tree: a long chain, deep but under the call limit
let chain = [];
i = 0;
while (i < 300) {
  chain = insert(chain, i);
  i = i + 1;
}
print height(chain);
print count(chain);
# a list whose end is marked with 0 instead of []: comparing an array with 0 fails
let list = [1, [2, [3, 0]]];
let node = list;
let total = 0;
while (node != 0) {
  total = total + node[0];
  print total;
  node = node[1];
}
"""

QUEENS = """fn ok(cols, row, c) {
  let r = 0;
  while (r < row) {
    let d = cols[r] - c;
    if (d == 0 || d == row - r || -d == row - r) { return 0; }
    r = r + 1;
  }
  return 1;
}
fn solve(cols, row, n) {
  if (row == n) { return 1; }
  let total = 0;
  let c = 0;
  while (c < n) {
    if (ok(cols, row, c)) {
      cols[row] = c;
      total = total + solve(cols, row + 1, n);
    }
    c = c + 1;
  }
  return total;
}
let n = 1;
while (n <= 7) {
  print [n, solve(array(n), 0, n)];
  n = n + 1;
}
fn ack(m, n) {
  if (m == 0) { return n + 1; }
  if (n == 0) { return ack(m - 1, 1); }
  return ack(m - 1, ack(m, n - 1));
}
print ack(2, 3);
print ack(3, 3);
print ack(3, 5);
print ack(2, 100);
fn gcd(a, b) {
  while (b != 0) {
    let t = a % b;
    a = b;
    b = t;
  }
  return a;
}
print [gcd(12, 18), gcd(-12, 18), gcd(12, -18), gcd(-12, -18), gcd(0, 5)];
# a sieve
let lim = 2000;
let comp = array(lim + 1);
let primes = 0;
let last = 0;
let p = 2;
while (p <= lim) {
  if (!comp[p]) {
    primes = primes + 1;
    last = p;
    let m = p * p;
    while (m <= lim) {
      comp[m] = 1;
      m = m + p;
    }
  }
  p = p + 1;
}
print [primes, last];
"""

MATRIX = """# 2x2 matrix powers of the Fibonacci matrix until a product overflows
fn mul(a, b) {
  let r = [[0, 0], [0, 0]];
  let i = 0;
  while (i < 2) {
    let j = 0;
    while (j < 2) {
      let k = 0;
      while (k < 2) {
        r[i][j] = r[i][j] + a[i][k] * b[k][j];
        k = k + 1;
      }
      j = j + 1;
    }
    i = i + 1;
  }
  return r;
}
let f = [[1, 1], [1, 0]];
let m = f;
let n = 1;
while (n < 200) {
  m = mul(m, f);
  n = n + 1;
  if (n % 10 == 0) {
    print [n, m[0][1]];
  }
}
"""

STACKVM = """# a tiny stack machine; code is an array of [op, arg] pairs
# ops: 0 push arg, 1 add, 2 mul, 3 sub, 4 div, 5 print top, 6 jump-if-zero arg, 7 jump arg, 8 dup, 9 pop
fn run(code) {
  let stack = array(64);
  let sp = 0;
  let pc = 0;
  let steps = 0;
  while (pc < len(code)) {
    let ins = code[pc];
    let op = ins[0];
    pc = pc + 1;
    steps = steps + 1;
    if (op == 0) { stack[sp] = ins[1]; sp = sp + 1; continue; }
    if (op == 5) { print stack[sp - 1]; continue; }
    if (op == 8) { stack[sp] = stack[sp - 1]; sp = sp + 1; continue; }
    if (op == 9) { sp = sp - 1; continue; }
    if (op == 6) {
      sp = sp - 1;
      if (stack[sp] == 0) { pc = ins[1]; }
      continue;
    }
    if (op == 7) { pc = ins[1]; continue; }
    let b = stack[sp - 1];
    let a = stack[sp - 2];
    sp = sp - 2;
    let r = 0;
    if (op == 1) { r = a + b; }
    else if (op == 2) { r = a * b; }
    else if (op == 3) { r = a - b; }
    else if (op == 4) { r = a / b; }
    else { break; }
    stack[sp] = r;
    sp = sp + 1;
  }
  return steps;
}
# countdown from 5, printing each value
print run([[0, 5], [8, 0], [5, 0], [8, 0], [6, 9], [0, 1], [3, 0], [7, 1], [9, 0], [9, 0]]);
print run([[0, -7], [0, 2], [4, 0], [5, 0], [0, 99], [99, 0], [5, 0]]);
print run([[0, 1], [0, 0], [4, 0], [5, 0]]);
"""


# ---------------------------------------------------------------- random arithmetic

def ev(e):
    """Evaluate a generated expression tree with Mini semantics; None on any error."""
    k = e[0]
    if k == "lit":
        return e[1]
    if k == "neg":
        v = ev(e[1])
        return None if v is None or -v > INT_MAX else -v
    if k == "not":
        v = ev(e[1])
        return None if v is None else int(v == 0)
    a = ev(e[1])
    if a is None:
        return None
    op = e[0]
    if op == "&&":
        if a == 0:
            return 0
        b = ev(e[2])
        return None if b is None else int(b != 0)
    if op == "||":
        if a != 0:
            return 1
        b = ev(e[2])
        return None if b is None else int(b != 0)
    b = ev(e[2])
    if b is None:
        return None
    if op in ("/", "%"):
        if b == 0:
            return None
        q = abs(a) // abs(b)
        if (a < 0) != (b < 0):
            q = -q
        r = q if op == "/" else a - b * q
    else:
        r = {"+": a + b, "-": a - b, "*": a * b, "<": int(a < b), "<=": int(a <= b), ">": int(a > b),
             ">=": int(a >= b), "==": int(a == b), "!=": int(a != b)}[op]
    return r if INT_MIN <= r <= INT_MAX else None


PREC = {"||": 1, "&&": 2, "==": 3, "!=": 3, "<": 4, "<=": 4, ">": 4, ">=": 4, "+": 5, "-": 5, "*": 6, "/": 6, "%": 6}


def gen_expr(r, depth, big):
    if depth == 0 or r.random() < 0.2:
        if big and r.random() < 0.3:
            return ("lit", r.choice([INT_MAX, INT_MAX - 1, 1 << 62, 3037000499, 4294967296, 1000000007]))
        return ("lit", r.choice([0, 1, 2, 3, 5, 7, 10, 13, 100, 255]))
    x = r.random()
    if x < 0.12:
        return ("neg", gen_expr(r, depth - 1, big))
    if x < 0.18:
        return ("not", gen_expr(r, depth - 1, big))
    op = r.choice(["+", "-", "*", "/", "%", "+", "-", "*", "/", "%", "<", "<=", ">", ">=", "==", "!=", "&&", "||"])
    return (op, gen_expr(r, depth - 1, big), gen_expr(r, depth - 1, big))


def show(e, ctx=0):
    """Print with minimal parentheses (comparisons never chain without them)."""
    k = e[0]
    if k == "lit":
        return str(e[1])
    if k in ("neg", "not"):
        s = ("-" if k == "neg" else "!") + show(e[1], 7)
        return f"({s})" if 7 < ctx else s
    p = PREC[k]
    left = show(e[1], p + 1 if p in (3, 4) else p)
    s = f"{left} {k} {show(e[2], p + 1)}"
    return f"({s})" if p < ctx else s


def arith_program(r, n, depth, big, final_error):
    lines = []
    while len(lines) < n:
        e = gen_expr(r, depth, big)
        if ev(e) is not None:
            lines.append(f"print {show(e)};")
    if final_error:
        while True:
            e = gen_expr(r, depth, big)
            if ev(e) is None:
                lines.append(f"print {show(e)};")
                break
    return "".join(ln + "\n" for ln in lines)


# ---------------------------------------------------------------- token-level syntax mutations

TOKEN = re.compile(r"#[^\n]*|\s+|[0-9]+|[A-Za-z_][A-Za-z0-9_]*|==|!=|<=|>=|&&|\|\||.", re.S)


def mutate(r, src):
    parts = TOKEN.findall(src)
    idx = [i for i, p in enumerate(parts) if not p.isspace() and not p.startswith("#")]
    i = r.choice(idx[len(idx) // 4:])
    k = r.random()
    if k < 0.4:
        parts[i] = ""
    elif k < 0.7:
        parts[i] = parts[i] + " " + parts[r.choice(idx)]
    else:
        parts[i] = r.choice(["{", "}", ")", ";", "else", "let", "=", "[", "fn", "break", "return", "<"])
    return "".join(parts)


def cases() -> list[str]:
    r = random.Random(1111)
    cs = list(SMALL)
    cs += [SORTS, BIGNUM, TREES, QUEENS, MATRIX, STACKVM]
    cs.append(arith_program(r, 150, 3, False, False))
    cs.append(arith_program(r, 150, 4, True, True))
    cs.append(arith_program(r, 300, 5, True, True))
    # a missing "}" puts the next function definition inside a block
    cs.append(SORTS.replace("  return b;\n}\n", "  return b;\n", 1))
    cs.append(BIGNUM.replace("    i = i + 1;\n  }\n  return trim(r);\n}\nfn add", "    i = i + 1;\n  }\n  return trim(r);\nfn add", 1))
    for base in (SORTS, TREES, QUEENS, BIGNUM, STACKVM, SORTS):
        cs.append(mutate(r, base))
    return cs
