# -*- coding: utf-8 -*-
"""Does the code that Visual Paradigm generated compile and run? (Section 5.5.6 of the essay)

Copies docs/evidence/vp_codegen_v5 (the Instant Generator output of vp/3_Design.vpp) to a temporary folder and
compiles it with javac twice: first as VP wrote it, then with its syntax errors corrected in the copy, to see what
else is missing. It also counts what the generated method bodies contain. The generated files themselves are not
changed. Run from the project folder:

    python tests/compile_generated.py

Needs a JDK 17: JAVA_HOME, or javac on the PATH. Exit code 0; the script reports, it does not fail a build.
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GEN = ROOT / "docs" / "evidence" / "vp_codegen_v5"


def javac():
    home = os.environ.get("JAVA_HOME")
    names = [Path(home) / "bin" / "javac.exe", Path(home) / "bin" / "javac"] if home else []
    found = shutil.which("javac")
    names += [Path(found)] if found else []
    for base in (Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "Eclipse Adoptium",):
        names += sorted(base.glob("jdk-17*/bin/javac.exe"), reverse=True)
    return next((str(n) for n in names if n.is_file()), None)


def compile_all(exe, src, out):
    files = [str(p.relative_to(src)) for p in sorted(src.rglob("*.java"))]
    r = subprocess.run([exe, "-encoding", "UTF-8", "-nowarn", "-Xmaxerrs", "5000", "-d", str(out)] + files,
                       cwd=src, capture_output=True, text=True, encoding="utf-8", errors="replace")
    text = r.stdout + r.stderr
    errors = re.findall(r"^(.+?\.java):(\d+): error: (.+)$", text, re.M)
    missing = Counter(re.findall(r"symbol:\s+class (\w+)", text))
    return files, errors, missing


def bodies(src):
    kinds = Counter()
    for f in src.rglob("*.java"):
        text = f.read_text(encoding="utf-8")
        for m in re.finditer(r"^\t[^\n;{]*\(([^)]*)\)\s*\{(.*?)^\t\}", text, re.M | re.S):
            body = m.group(2).strip()
            if body == "throw new UnsupportedOperationException();":
                kinds["throw UnsupportedOperationException"] += 1
            elif re.fullmatch(r"return this\._\w+;", body):
                kinds["getters that return their field"] += 1
            else:
                kinds["other bodies"] += 1
        kinds["abstract"] += len(re.findall(r"^\t[^\n]*\babstract\b[^\n]*\);", text, re.M))
    return kinds


def correct_syntax(src):
    """The three corrections that let javac read every file: what the generator wrote, and what Java needs."""
    notes = []
    for f in src.rglob("*.java"):
        text = f.read_text(encoding="utf-8")
        new = re.sub(r"^import \w+\.\.\.;\n", "", text, flags=re.M)          # varargs Role... written as an import
        new = new.replace("List<_>", "List<?>")                              # wildcard written as _
        new = re.sub(r"(public enum \w+ \{)(\s*\n\s*public )", r"\1;\2", new)  # enum body without constants
        if new != text:
            f.write_text(new, encoding="utf-8")
            notes.append(f.name)
    return notes


def main():
    exe = javac()
    if not exe:
        print("no javac found: set JAVA_HOME to a JDK 17")
        return 0
    tmp = Path(tempfile.mkdtemp(prefix="vpgen_compile_"))
    try:
        src, out = tmp / "src", tmp / "classes"
        shutil.copytree(GEN, src)
        out.mkdir()
        files, errors, _ = compile_all(exe, src, out)
        kinds = bodies(src)
        version = subprocess.run([exe, "-version"], capture_output=True, text=True).stdout.strip() or "javac"
        print(f"{len(files)} generated files, compiled with {version}")
        print(f"as generated: {len(errors)} syntax errors in {len({e[0] for e in errors})} files")
        short = {"as of release 9, '_' is a keyword, and may not be used as an identifier": "'_' is a keyword",
                 "enum constant expected here": "enum constant expected"}
        for path, line, msg in errors:
            source = (src / path).read_text(encoding="utf-8").splitlines()[int(line) - 1].strip()
            print(f" {Path(path).name}:{line} {source} ({short.get(msg, msg)})")
        fixed = correct_syntax(src)
        _, errors2, missing = compile_all(exe, src, out)
        cannot = sum(1 for e in errors2 if e[2].startswith("cannot find symbol"))
        print(f"after correcting those in {len(fixed)} files: {len(errors2)} errors, {cannot} of them \"cannot find symbol\"")
        print(" most missing: " + ", ".join(f"{n} {c}" for n, c in missing.most_common(5)))
        total = sum(v for k, v in kinds.items())
        print(f"methods: {total} = " + " + ".join(f"{v} {k}" for k, v in kinds.most_common() if v))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
