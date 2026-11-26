from diff_parser import parse_diff
from report import build_report
from risk import HIGH, LOW, MEDIUM, assess_pr

SAMPLE = '''diff --git a/README.md b/README.md
index 111..222 100644
--- a/README.md
+++ b/README.md
@@ -1,2 +1,3 @@
 # Title
+New docs line
 text
diff --git a/src/database.py b/src/database.py
index 111..222 100644
--- a/src/database.py
+++ b/src/database.py
@@ -40,6 +40,8 @@ def connect():
     a = 1
-    b = 2
+    b = 3
+    password = "supersecret123"
+    c = eval(user_input)
     d = 4
     e = 5
diff --git a/old.py b/old.py
deleted file mode 100644
index 111..000
--- a/old.py
+++ /dev/null
@@ -1,2 +0,0 @@
-x = 1
-y = 2
diff --git a/logo.png b/logo.png
new file mode 100644
Binary files /dev/null and b/logo.png differ
'''


def test_parse():
    files = {f.path: f for f in parse_diff(SAMPLE)}
    assert set(files) == {"README.md", "src/database.py", "old.py", "logo.png"}
    db = files["src/database.py"]
    assert (db.additions, db.deletions) == (3, 1)
    assert db.line_ranges() == [(41, 43)]
    assert files["old.py"].status == "deleted" and files["old.py"].deletions == 2
    assert files["logo.png"].binary


def test_risk_and_report():
    risk = assess_pr(parse_diff(SAMPLE))
    levels = {f.path: f.level for f in risk.files}
    assert levels["src/database.py"] == HIGH
    assert levels["README.md"] == LOW
    assert levels["old.py"] == MEDIUM
    assert risk.level == HIGH
    assert {d for _, _, d in risk.flags} == {"possible hardcoded secret", "dynamic code execution"}
    md = build_report(risk)
    assert "src/database.py" in md and "Reviewer attention recommended" in md


def test_docs_only_is_low():
    diff = "diff --git a/docs/a.md b/docs/a.md\n--- a/docs/a.md\n+++ b/docs/a.md\n@@ -1 +1 @@\n-a\n+b\n"
    assert assess_pr(parse_diff(diff)).level == LOW
