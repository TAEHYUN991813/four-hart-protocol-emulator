#!/usr/bin/env python3
# 문서의 상대 링크, 앵커, 백틱 경로, [measured, ...] 인용 경로가 저장소에 실제로 있는지 검사하는 도구
"""Check that the paths the Markdown files of the repository point to exist.

Python 3 standard library only. Every .md file that git tracks or would track (not ignored)
is read (fenced code blocks are left out) and three kinds of reference are checked:

  link    [text](path) and ![alt](path) with a relative path: the file or folder must be
          in the tree (tracked, or new and not ignored), and a #fragment into a .md file must be one of its headings (GitHub's
          anchor rule) or an <a id="..."> in it. Links with a scheme (https:, mailto:) are
          not checked; a link that leaves the repository (the workflow badges) is counted
          apart and not an error.
  cited   a path in backticks inside a [measured, ...] citation must exist in the tree.
  path    any other path in backticks whose folder is a folder of the repository (src/,
          docs/, formal/logs/, ...) must exist in the tree, unless it holds a placeholder or
          glob character (* ? < > { } $), git ignores it (a file a run writes), it names a
          Python function (`tools/x.f` for tools/x.py), or the same line says it is on
          another branch ("branch `name`") or in another repository (`owner/name`).
          A path whose folder this repository does not have (`src/jtag/swd.h` of OpenOCD),
          or with a file type no file of this repository has (`src/consts.rs`), is taken as
          a path of another project and not checked, so a missing folder of this
          repository is only found through links and [measured, ...] citations.

  placeholder  a draft placeholder (the bracket U+27E6 followed by TBD) anywhere in a .md file.
  md5     each line of MD5SUMS at the root must match the MD5 of the file it names.

  historical  a path of tools/doclinks_historical.txt: a file this tree no longer has, which a
          document that must stay as it is (the board evidence of an earlier revision) still
          names. One line per place: `path, commit, file:line`. Such a path is counted apart,
          not as a problem, only if all three hold: the path is not in the tree, it is in that
          commit (git cat-file -e commit:path), and the line of that file names it. An entry
          that fails any of them, or that no place uses, is a problem, so the list cannot hide
          a broken link. The commit `-` is for a verbatim copy that names a path as absent (a file
          that never existed); its line must still name the path. One case is counted apart instead, and printed: the commit itself is
          not in this repository (a shallow clone, or a copy without history and without the
          git record of tools/git_record.py) and no recorded answer exists. Such an entry is
          "unverifiable": its line must still name the path, but whether the commit had it is
          not known here. In the development repository (full history, the record's source
          commit present) a missing commit stays a problem, so a wrong commit is still caught.

  doclinks.py [--root DIR] [--git DIR] [-q]

--git: the repository whose commits the historical entries name (default: the root; a copy
without history, as tools/doc_controls.py makes, passes the real repository).

Prints one line per problem (file:line: kind `target` -> reason) and a last line
DOCLINKS PASS or DOCLINKS FAIL; exit status 0 only on PASS.
"""
import hashlib
import json
import lzma
import os
import re
import subprocess
import sys
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import git_record  # noqa: E402  (answers about older commits in a clone without them)

LINK = re.compile(r"(!?)\[([^\]]*)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
TICK = re.compile(r"`([^`\s]+)`")
CITE = re.compile(r"\[measured,[^\]]*\]")
ELSEWHERE = re.compile(r"\bbranch(?:es)? `[^`]+`")
OTHER_REPO = re.compile(r"`([\w.-]+)/[\w.-]+`")
PLACEHOLDER = re.compile(r"[*?<>{}$]")


def git(root, *args):
    return subprocess.run(["git", "-C", root, *args], capture_output=True, text=True)


def slug(text, seen):
    t = text.strip().lower()
    t = re.sub(r"<[^>]+>", "", t)
    t = t.replace("`", "")
    t = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", t)
    t = re.sub(r"[^\w\- ]", "", t)
    t = t.replace(" ", "-")
    n = seen.get(t, 0)
    seen[t] = n + 1
    return t if n == 0 else f"{t}-{n}"


def lines_outside_fences(text):
    fence = False
    for ln, line in enumerate(text.split("\n"), 1):
        if line.lstrip().startswith("```"):
            fence = not fence
            continue
        if not fence:
            yield ln, line


class Tree:
    def __init__(self, root):
        self.root = root
        self.files = set(f for f in git(root, "ls-files", "--cached", "--others", "--exclude-standard")
                         .stdout.split("\n") if f and os.path.exists(os.path.join(root, f)))
        self.dirs = set()
        for f in self.files:
            p = os.path.dirname(f)
            while p:
                self.dirs.add(p)
                p = os.path.dirname(p)
        self.tops = {f.split("/", 1)[0] for f in self.files if "/" in f}
        self.exts = {os.path.splitext(f)[1] for f in self.files}
        self._anchors = {}

    def has(self, rel):
        rel = rel.rstrip("/")
        return rel in self.files or rel in self.dirs

    def ignored(self, rel):
        return git(self.root, "check-ignore", "-q", rel).returncode == 0

    def anchors(self, rel):
        if rel not in self._anchors:
            a, seen = set(), {}
            with open(os.path.join(self.root, rel), encoding="utf-8", errors="replace") as f:
                text = f.read()
            for _, line in lines_outside_fences(text):
                m = re.match(r"^(#{1,6})\s+(.*?)\s*#*\s*$", line)
                if m:
                    a.add(slug(m.group(2), seen))
                a.update(re.findall(r"<a\s+(?:id|name)\s*=\s*\"([^\"]+)\"", line))
            self._anchors[rel] = a
        return self._anchors[rel]


HIST_FILE = os.path.join("tools", "doclinks_historical.txt")


def history_complete(repo):
    """True in the development repository: not shallow, and the git record's source commit present."""
    if git(repo, "rev-parse", "--is-shallow-repository").stdout.strip() == "true":
        return False
    rec = os.path.join(git(repo, "rev-parse", "--show-toplevel").stdout.strip() or repo, git_record.REL)
    if not os.path.isfile(rec):
        return False
    source = json.loads(lzma.decompress(open(rec, "rb").read()))["source_commit"]
    return git(repo, "cat-file", "-e", source + "^{commit}").returncode == 0


def historical(root, t, gitdir=None):
    """Entries of HIST_FILE as {(file, line, path): (commit, line, verified)}, and the problems of the list itself."""
    hist, probs = {}, []
    complete = None
    fn = os.path.join(root, HIST_FILE)
    if not os.path.exists(fn):
        return hist, probs
    with open(fn, encoding="utf-8") as f:
        for ln, line in enumerate(f, 1):
            line = line.split("#", 1)[0].strip()
            if not line:
                continue
            parts = [x.strip() for x in line.split(",")]
            if len(parts) != 3 or ":" not in parts[2]:
                probs.append((HIST_FILE, ln, "historical", line, "not `path, commit, file:line`"))
                continue
            path, rev, where = parts
            md, _, wl = where.rpartition(":")
            if t.has(path):
                probs.append((HIST_FILE, ln, "historical", path, "is in the tree"))
            elif rev == "-":
                # a verbatim copy names a path that never existed, as absent (heldout/r4/: the
                # firmware session's own documents, blob for blob); the line must still name it
                hist[(md, int(wl) if wl.isdigit() else -1, path)] = (rev, ln, True)
            elif git_record.git(gitdir or root, "cat-file", "-e", f"{rev}:{path}")[0] != 0:
                if git_record.git(gitdir or root, "cat-file", "-e", f"{rev}^{{commit}}")[0] == 0:
                    probs.append((HIST_FILE, ln, "historical", path, f"not in commit {rev}"))
                    continue
                if complete is None:
                    complete = history_complete(gitdir or root)
                if complete:
                    probs.append((HIST_FILE, ln, "historical", path, f"no commit {rev} in this repository"))
                    continue
                hist[(md, int(wl) if wl.isdigit() else -1, path)] = (rev, ln, False)
            else:
                hist[(md, int(wl) if wl.isdigit() else -1, path)] = (rev, ln, True)
    return hist, probs


def check(root, gitdir=None):
    t = Tree(root)
    hist, probs = historical(root, t, gitdir)
    used = set()
    n = {"files": 0, "link": 0, "outside": 0, "cited": 0, "path": 0, "elsewhere": 0, "historical": 0, "unverifiable": 0}
    for md in sorted(f for f in t.files if f.endswith(".md")):
        n["files"] += 1
        with open(os.path.join(root, md), encoding="utf-8", errors="replace") as f:
            text = f.read()
        for ln, line in lines_outside_fences(text):
            for m in LINK.finditer(line):
                url = m.group(3)
                if re.match(r"^[a-zA-Z][\w+.-]*:", url) or url.startswith("//"):
                    continue
                path, _, frag = url.partition("#")
                path = urllib.parse.unquote(path)
                target = md if path == "" else os.path.normpath(os.path.join(os.path.dirname(md), path))
                if target.startswith(".."):
                    n["outside"] += 1
                    continue
                n["link"] += 1
                if not t.has(target):
                    probs.append((md, ln, "link", url, "no such file in the repository"))
                elif frag and target.endswith(".md") and frag not in t.anchors(target):
                    probs.append((md, ln, "link", url, f"no heading or anchor `{frag}` in {target}"))
            cited = {s for c in CITE.finditer(line) for s in TICK.findall(c.group(0))}
            elsewhere = bool(ELSEWHERE.search(line)) or any(
                o not in t.tops for o in OTHER_REPO.findall(line))
            for p in TICK.findall(line):
                top = p.split("/", 1)[0]
                if "/" not in p or top not in t.tops or PLACEHOLDER.search(p):
                    continue
                rel = os.path.normpath(p.split("::", 1)[0].split(":", 1)[0])
                kind = "cited" if p in cited else "path"
                if kind == "path" and not t.has(rel):
                    func = re.sub(r"\.\w+$", ".py", rel)
                    foreign = os.path.splitext(rel)[1] not in t.exts or not t.has(os.path.dirname(rel))
                    if elsewhere or foreign or (func != rel and t.has(func)):
                        n["elsewhere"] += 1
                        continue
                if kind == "path" and (md, ln, rel) in hist and not t.has(rel):
                    used.add((md, ln, rel))
                    n["historical" if hist[(md, ln, rel)][2] else "unverifiable"] += 1
                    continue
                n[kind] += 1
                if not t.has(rel) and not t.ignored(rel):
                    probs.append((md, ln, kind, p, "not in the tree"))
    for key, (rev, hl, _) in sorted(hist.items()):
        if key not in used:
            probs.append((HIST_FILE, hl, "historical", key[2], f"not named at {key[0]}:{key[1]}"))
    unv = [(key, rev) for key, (rev, hl, ok) in sorted(hist.items()) if not ok and key in used]
    # a placeholder left by a draft (⟦TBD...⟧) must not stay in any document
    for md in sorted(f for f in t.files if f.endswith(".md")):
        with open(os.path.join(root, md), encoding="utf-8", errors="replace") as f:
            for ln, line in enumerate(f, 1):
                if "\u27e6TBD" in line:
                    probs.append((md, ln, "placeholder", "\u27e6TBD", "draft placeholder left in the document"))
    # MD5SUMS at the root: every line must match the file it names
    if t.has("MD5SUMS"):
        with open(os.path.join(root, "MD5SUMS"), encoding="utf-8") as f:
            for ln, line in enumerate(f, 1):
                if not line.strip():
                    continue
                want, _, rel = line.strip().partition("  ")
                fn = os.path.join(root, rel)
                if not rel or not os.path.isfile(fn):
                    probs.append(("MD5SUMS", ln, "md5", rel or line.strip(), "no such file"))
                    continue
                with open(fn, "rb") as g:
                    got = hashlib.md5(g.read()).hexdigest()
                if got != want:
                    probs.append(("MD5SUMS", ln, "md5", rel, f"MD5 of the file is {got}, the list says {want}"))
    return probs, n, unv


def main(argv):
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if "--root" in argv:
        root = os.path.abspath(argv[argv.index("--root") + 1])
    gitdir = os.path.abspath(argv[argv.index("--git") + 1]) if "--git" in argv else None
    probs, n, unv = check(root, gitdir)
    for md, ln, kind, target, why in probs:
        print(f"{md}:{ln}: {kind} `{target}` -> {why}")
    summary = (f"{n['files']} files, {n['link']} links, {n['cited']} cited paths, {n['path']} other paths; "
               f"not checked: {n['outside']} links out of the repository, {n['elsewhere']} paths of another branch, "
               f"repository or function; historical {n['historical']}")
    for (md, ln, path), rev in unv:
        print(f"{md}:{ln}: historical `{path}` -> unverifiable here, commit {rev} is not in this repository")
    if unv:
        summary += f"; historical unverifiable {len(unv)} (commits not in this repository)"
    if "-q" not in argv or probs or unv:
        print(summary)
    print(f"DOCLINKS {'FAIL' if probs else 'PASS'} ({len(probs)} problems)")
    return 1 if probs else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
