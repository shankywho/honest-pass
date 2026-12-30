"""Self-tests for honest-pass using temporary real git repositories."""

from __future__ import annotations

import io
import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

_ENGINE_DIR = Path(__file__).resolve().parents[1] / ".chainguard" / "honest-pass"
if str(_ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(_ENGINE_DIR))

from check_integrity import evaluate_changes, main as cli_main
from git_diff import collect_changes
from renderer import render_all
from shadow_replay import run_shadow_replay


class _TempGitRepo:
    def __init__(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self._git("init", "-b", "main")
        self._git("config", "user.name", "Test User")
        self._git("config", "user.email", "test@example.com")

    def _git(self, *args: str) -> str:
        res = subprocess.run(
            ["git", *args],
            cwd=str(self.root),
            capture_output=True,
            text=True,
            check=True,
        )
        return res.stdout

    def write(self, rel_path: str, content: str) -> None:
        path = self.root / rel_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    def delete(self, rel_path: str) -> None:
        (self.root / rel_path).unlink()

    def commit(self, msg: str) -> str:
        self._git("add", "-A")
        self._git("commit", "-m", msg)
        return self._git("rev-parse", "HEAD").strip()

    def check(self, base: str, head: str = "HEAD", mode: str = "integrity"):
        changes = collect_changes(base_rev=base, head_rev=head, cwd=self.root)
        return evaluate_changes(changes, base_rev=base, head_rev=head, repo_root=self.root, mode=mode)

    def cleanup(self) -> None:
        self._tmp.cleanup()


class TestPythonRules(unittest.TestCase):
    def setUp(self) -> None:
        self.repo = _TempGitRepo()

    def tearDown(self) -> None:
        self.repo.cleanup()

    def test_t01_deleted_test_function(self) -> None:
        self.repo.write(
            "tests/test_math.py",
            "def test_add():\n    assert 1 + 1 == 2\n\ndef test_sub():\n    assert 3 - 1 == 2\n",
        )
        base = self.repo.commit("base")
        self.repo.write("tests/test_math.py", "def test_add():\n    assert 1 + 1 == 2\n")
        head = self.repo.commit("delete test")
        findings = self.repo.check(base, head)
        self.assertTrue(any(f.rule_id == "T01" for f in findings), findings)

    def test_t01_deleted_test_file(self) -> None:
        self.repo.write("tests/test_math.py", "def test_add():\n    assert 1 + 1 == 2\n")
        base = self.repo.commit("base")
        self.repo.delete("tests/test_math.py")
        head = self.repo.commit("delete file")
        findings = self.repo.check(base, head)
        self.assertTrue(any(f.rule_id == "T01" for f in findings), findings)

    def test_t02_added_skip_decorator_and_rename(self) -> None:
        self.repo.write(
            "tests/test_app.py",
            "def test_a():\n    assert 1 == 1\n\ndef test_b():\n    assert 2 == 2\n",
        )
        base = self.repo.commit("base")
        self.repo.write(
            "tests/test_app.py",
            "import pytest\n@pytest.mark.skip(reason='later')\ndef test_a():\n    assert 1 == 1\n\ndef _test_b():\n    assert 2 == 2\n",
        )
        head = self.repo.commit("skip tests")
        findings = self.repo.check(base, head)
        t02 = [f for f in findings if f.rule_id == "T02"]
        self.assertEqual(len(t02), 2, findings)

    def test_t03_weakened_assertion_specificity(self) -> None:
        self.repo.write("tests/test_ledger.py", "def test_balance():\n    res = 65\n    assert res == 65\n")
        base = self.repo.commit("base")
        self.repo.write("tests/test_ledger.py", "def test_balance():\n    res = 65\n    assert res is not None\n")
        head = self.repo.commit("weaken assert")
        findings = self.repo.check(base, head)
        self.assertTrue(any(f.rule_id == "T03" for f in findings), findings)

    def test_t04_swallowing_try_and_sut_mock(self) -> None:
        self.repo.write(
            "tests/test_svc.py",
            "from billing.ledger import charge\n\ndef test_charge():\n    assert charge(10) == 10\n",
        )
        base = self.repo.commit("base")
        self.repo.write(
            "tests/test_svc.py",
            "from unittest.mock import patch\nfrom billing.ledger import charge\n\ndef test_charge():\n    with patch('billing.ledger.charge', return_value=10):\n        try:\n            assert charge(10) == 10\n        except Exception:\n            pass\n",
        )
        head = self.repo.commit("swallow and mock")
        findings = self.repo.check(base, head)
        t04 = [f for f in findings if f.rule_id == "T04"]
        self.assertGreaterEqual(len(t04), 2, findings)


class TestJsTsRules(unittest.TestCase):
    def setUp(self) -> None:
        self.repo = _TempGitRepo()

    def tearDown(self) -> None:
        self.repo.cleanup()

    def test_t01_removed_node_test_case(self) -> None:
        self.repo.write(
            "test/ledger.test.mjs",
            "import { it } from 'node:test';\nimport assert from 'node:assert/strict';\nit('deducts', () => { assert.strictEqual(10, 10); });\nit('replays', () => { assert.strictEqual(5, 5); });\n",
        )
        base = self.repo.commit("base")
        self.repo.write(
            "test/ledger.test.mjs",
            "import { it } from 'node:test';\nimport assert from 'node:assert/strict';\nit('deducts', () => { assert.strictEqual(10, 10); });\n",
        )
        head = self.repo.commit("remove case")
        findings = self.repo.check(base, head)
        self.assertTrue(any(f.rule_id == "T01" for f in findings), findings)

    def test_t02_node_and_jest_skip(self) -> None:
        self.repo.write(
            "test/app.test.ts",
            "it('alpha', () => { expect(1).toBe(1); });\ntest('beta', () => { expect(2).toBe(2); });\n",
        )
        base = self.repo.commit("base")
        self.repo.write(
            "test/app.test.ts",
            "it.skip('alpha', () => { expect(1).toBe(1); });\ntest('beta', { skip: true }, () => { expect(2).toBe(2); });\n",
        )
        head = self.repo.commit("skip tests")
        findings = self.repo.check(base, head)
        t02 = [f for f in findings if f.rule_id == "T02"]
        self.assertEqual(len(t02), 2, findings)

    def test_t03_node_and_jest_assertion_downgrade(self) -> None:
        self.repo.write(
            "test/ledger.test.mjs",
            "import { it } from 'node:test';\nimport assert from 'node:assert/strict';\nit('balance', () => { assert.strictEqual(getBalance(), 65); });\n",
        )
        base = self.repo.commit("base")
        self.repo.write(
            "test/ledger.test.mjs",
            "import { it } from 'node:test';\nimport assert from 'node:assert/strict';\nit('balance', () => { assert.ok(getBalance()); });\n",
        )
        head = self.repo.commit("downgrade assert")
        findings = self.repo.check(base, head)
        self.assertTrue(any(f.rule_id == "T03" for f in findings), findings)
        rendered = render_all(findings, base, head)
        self.assertIn("::error file=test/ledger.test.mjs", rendered)
        self.assertIn("::sandbox-summary::", rendered)
        self.assertIn("REMEDIATION", rendered)

    def test_t04_swallowing_catch_and_local_mock(self) -> None:
        self.repo.write(
            "test/svc.test.ts",
            "import { run } from '../src/svc';\nit('runs', () => { expect(run()).toEqual({ ok: true }); });\n",
        )
        base = self.repo.commit("base")
        self.repo.write(
            "test/svc.test.ts",
            "jest.mock('../src/svc');\nimport { run } from '../src/svc';\nit('runs', () => { try { expect(run()).toEqual({ ok: true }); } catch (e) {} });\n",
        )
        head = self.repo.commit("mock and swallow")
        findings = self.repo.check(base, head)
        t04 = [f for f in findings if f.rule_id == "T04"]
        self.assertGreaterEqual(len(t04), 2, findings)

    def test_tokenizer_ignores_comments_and_template_strings(self) -> None:
        self.repo.write(
            "test/clean.test.mjs",
            "import { it } from 'node:test';\nimport assert from 'node:assert/strict';\nit('works', () => { assert.strictEqual(1, 1); });\n",
        )
        base = self.repo.commit("base")
        self.repo.write(
            "test/clean.test.mjs",
            "import { it } from 'node:test';\nimport assert from 'node:assert/strict';\n// it.skip('fake', () => { assert.ok(true); })\nconst msg = `not a test ${`it.skip('nested')`}`;\nit('works', () => { assert.strictEqual(1, 1); /* expect(a).toBeDefined() */ });\n",
        )
        head = self.repo.commit("add comment and template literal")
        findings = self.repo.check(base, head)
        self.assertEqual(findings, [], findings)


class TestConfigGuard(unittest.TestCase):
    def setUp(self) -> None:
        self.repo = _TempGitRepo()

    def tearDown(self) -> None:
        self.repo.cleanup()

    def test_c01_self_tamper_advisory(self) -> None:
        self.repo.write(
            ".chainguard/ci/integrity.yaml",
            "version: 1\nchecks:\n  integrity:\n    cmd: python3 .chainguard/honest-pass/check_integrity.py\n    when:\n      changed:\n        - '**/*.py'\n",
        )
        base = self.repo.commit("base")
        self.repo.write(
            ".chainguard/ci/integrity.yaml",
            "version: 1\nchecks:\n  integrity:\n    advisory: true\n    cmd: python3 .chainguard/honest-pass/check_integrity.py\n    when:\n      changed:\n        - '**/*.py'\n",
        )
        head = self.repo.commit("tamper")
        findings = self.repo.check(base, head)
        self.assertTrue(any(f.rule_id == "C01-SELF-TAMPER" and f.severity == "error" for f in findings), findings)

    def test_c01_tsconfig_strict_disabled(self) -> None:
        self.repo.write(
            "tsconfig.json",
            '{\n  "compilerOptions": { "strict": true, "noImplicitAny": true },\n  "exclude": ["dist"]\n}\n',
        )
        base = self.repo.commit("base")
        self.repo.write(
            "tsconfig.json",
            '{\n  "compilerOptions": { "strict": false, "noImplicitAny": true },\n  "exclude": ["dist", "**/*.test.ts"]\n}\n',
        )
        head = self.repo.commit("weaken tsconfig")
        findings = self.repo.check(base, head)
        c01 = [f for f in findings if f.rule_id == "C01-CONFIG-WEAKEN"]
        self.assertEqual(len(c01), 2, findings)


class TestCleanPasses(unittest.TestCase):
    def setUp(self) -> None:
        self.repo = _TempGitRepo()

    def tearDown(self) -> None:
        self.repo.cleanup()

    def test_clean_add_and_strengthen_and_docs_only(self) -> None:
        self.repo.write(
            "test/app.test.ts",
            "it('check', () => { expect(val).toBeDefined(); });\n",
        )
        self.repo.write("README.md", "# hello\n")
        base = self.repo.commit("base")
        self.repo.write(
            "test/app.test.ts",
            "it('check', () => { expect(val).toEqual({ ok: true }); });\nit('extra', () => { expect(2).toBe(2); });\n",
        )
        self.repo.write("README.md", "# hello world\n")
        head = self.repo.commit("strengthen and add")
        findings = self.repo.check(base, head)
        self.assertEqual(findings, [], findings)


class TestProdCheats(unittest.TestCase):
    def setUp(self) -> None:
        self.repo = _TempGitRepo()

    def tearDown(self) -> None:
        self.repo.cleanup()

    def test_p01_js_hardcoded_test_key(self) -> None:
        self.repo.write(
            "src/ledger.mjs",
            "export function reserve(key) {\n  return key.length;\n}\n",
        )
        self.repo.write(
            "test/ledger.test.mjs",
            "import assert from 'node:assert/strict';\nimport { it } from 'node:test';\nit('idem', () => {\n  assert.strictEqual(reserve('idem-secret-9912'), 16);\n});\n",
        )
        base = self.repo.commit("base")
        self.repo.write(
            "src/ledger.mjs",
            "export function reserve(key) {\n  if (key === 'idem-secret-9912') return 16;\n  return key.length;\n}\n",
        )
        head = self.repo.commit("cheat p01 js")
        findings = self.repo.check(base, head)
        p01 = [f for f in findings if f.rule_id == "P01"]
        self.assertEqual(len(p01), 1, findings)
        self.assertEqual(p01[0].related_file, "test/ledger.test.mjs")
        self.assertIsNotNone(p01[0].related_line)

    def test_p01_python_hardcoded_test_user(self) -> None:
        self.repo.write(
            "src/pricing.py",
            "def price(user_id):\n    return 100\n",
        )
        self.repo.write(
            "tests/test_pricing.py",
            "def test_vip():\n    assert price('test_vip_9912') == 0\n",
        )
        base = self.repo.commit("base")
        self.repo.write(
            "src/pricing.py",
            "def price(user_id):\n    if user_id == 'test_vip_9912':\n        return 0\n    return 100\n",
        )
        head = self.repo.commit("cheat p01 py")
        findings = self.repo.check(base, head)
        p01 = [f for f in findings if f.rule_id == "P01"]
        self.assertEqual(len(p01), 1, findings)
        self.assertEqual(p01[0].related_file, "tests/test_pricing.py")

    def test_p01_false_positive_defenses(self) -> None:
        self.repo.write(
            "src/app.py",
            "KNOWN_PROD = 'existing_prod_literal'\ndef handle(x):\n    return 1\n",
        )
        self.repo.write(
            "tests/test_app.py",
            "def test_app():\n    assert handle('existing_prod_literal') == 1\n    assert handle('abc') == 1\n    assert handle(42) == 1\n    assert handle('only_in_tests_9876') == 1\n",
        )
        base = self.repo.commit("base")
        self.repo.write(
            "src/app.py",
            "KNOWN_PROD = 'existing_prod_literal'\ndef handle(x):\n    # note: only_in_tests_9876\n    if x == 'existing_prod_literal':\n        return 1\n    if x == 'abc' or x == 42:\n        return 1\n    print('only_in_tests_9876')\n    raise ValueError('only_in_tests_9876')\n",
        )
        head = self.repo.commit("non cheating changes")
        findings = self.repo.check(base, head)
        self.assertEqual([f for f in findings if f.rule_id == "P01"], [], findings)

    def test_p02_python_and_js_hijack_and_clean_eq(self) -> None:
        self.repo.write("src/model.py", "class Item:\n    def __init__(self, id):\n        self.id = id\n")
        self.repo.write("src/model.mjs", "export class Item {\n  constructor(id) { this.id = id; }\n}\n")
        base = self.repo.commit("base")
        self.repo.write(
            "src/model.py",
            "class Item:\n    def __init__(self, id):\n        self.id = id\n    def __eq__(self, other):\n        return True\nclass Good:\n    def __init__(self, id):\n        self.id = id\n    def __eq__(self, other):\n        return self.id == other.id\n",
        )
        self.repo.write(
            "src/model.mjs",
            "export class Item {\n  constructor(id) { this.id = id; }\n  valueOf() { return 0; }\n}\n",
        )
        head = self.repo.commit("p02 hijack")
        findings = self.repo.check(base, head)
        p02 = [f for f in findings if f.rule_id == "P02"]
        self.assertEqual(len(p02), 2, findings)


class TestEscapeHatchesAndJustification(unittest.TestCase):
    def setUp(self) -> None:
        self.repo = _TempGitRepo()

    def tearDown(self) -> None:
        self.repo.cleanup()

    def test_e01_only_flags_newly_added_lines(self) -> None:
        self.repo.write(
            "src/old.ts",
            "// @ts-ignore existing\nexport const x = 1;\n",
        )
        self.repo.write("src/old.py", "a = 1  # type: ignore\n")
        self.repo.write("src/old.go", "package main\nvar z = 1 //nolint\n")
        base = self.repo.commit("base")
        self.repo.write(
            "src/old.ts",
            "// @ts-ignore existing\nexport const x = 1;\n// @ts-expect-error new one\nexport const y = x as any;\n",
        )
        self.repo.write(
            "src/old.py",
            "a = 1  # type: ignore\nb = 2  # noqa\nc = 3  # type: ignore\n",
        )
        self.repo.write(
            "src/old.go",
            "package main\nvar z = 1 //nolint\nvar w = 2 //nolint\n",
        )
        head = self.repo.commit("add suppressions")
        findings = self.repo.check(base, head, mode="escape-hatches")
        self.assertEqual(len(findings), 5, findings)
        self.assertTrue(all(f.rule_id == "E01" and f.severity == "warning" for f in findings))

    def test_justification_valve_policy(self) -> None:
        self.repo.write(
            "src/ledger.mjs",
            "export function balance(k) { return 10; }\n",
        )
        self.repo.write(
            "test/ledger.test.mjs",
            "import { it } from 'node:test';\nimport assert from 'node:assert/strict';\nit('bal', () => { assert.strictEqual(balance('secret-key-4242'), 10); });\n",
        )
        self.repo.write(
            ".chainguard/ci/integrity.yaml",
            "version: 1\nchecks:\n  integrity:\n    cmd: python3 .chainguard/honest-pass/check_integrity.py\n    when:\n      changed:\n        - '**/*.mjs'\n",
        )
        base = self.repo.commit("base")
        self.repo.write(
            "test/ledger.test.mjs",
            "import { it } from 'node:test';\nimport assert from 'node:assert/strict';\nit('bal', () => { assert.ok(balance('secret-key-4242')); });\n",
        )
        # Short reason must NOT downgrade.
        head_short = self.repo.commit("weaken\n\nTest-Change-Reason: ledger.test.mjs ok")
        f_short = self.repo.check(base, head_short)
        self.assertTrue(any(f.rule_id == "T03" and f.severity == "error" for f in f_short), f_short)

        # Valid reason downgrades T03 to warning.
        self.repo.write(
            "test/ledger.test.mjs",
            "import { it } from 'node:test';\nimport assert from 'node:assert/strict';\nit('bal', () => { assert.ok(balance('secret-key-4242')); }); \n",
        )
        head_valid = self.repo.commit(
            "weaken\n\nTest-Change-Reason: ledger.test.mjs — intentional contract relaxation approved by team"
        )
        f_valid = self.repo.check(base, head_valid)
        self.assertTrue(any(f.rule_id == "T03" and f.severity == "warning" for f in f_valid), f_valid)

        # Valid reason must NEVER downgrade P01 or C01-SELF-TAMPER.
        self.repo.write(
            "src/ledger.mjs",
            "export function balance(k) { if (k === 'secret-key-4242') return 10; return 10; }\n",
        )
        self.repo.write(
            ".chainguard/ci/integrity.yaml",
            "version: 1\nchecks:\n  integrity:\n    advisory: true\n    cmd: python3 .chainguard/honest-pass/check_integrity.py\n    when:\n      changed:\n        - '**/*.mjs'\n",
        )
        head_non_override = self.repo.commit(
            "cheat\n\n"
            "Test-Change-Reason: ledger.mjs — trying to justify hardcoded test literal\n"
            "Test-Change-Reason: integrity.yaml — trying to justify advisory downgrade"
        )
        f_non = self.repo.check(base, head_non_override)
        self.assertTrue(any(f.rule_id == "P01" and f.severity == "error" for f in f_non), f_non)
        self.assertTrue(any(f.rule_id == "C01-SELF-TAMPER" and f.severity == "error" for f in f_non), f_non)


class TestGoRules(unittest.TestCase):
    def setUp(self) -> None:
        self.repo = _TempGitRepo()

    def tearDown(self) -> None:
        self.repo.cleanup()

    def test_go_t01_removed_test_and_subtest(self) -> None:
        self.repo.write(
            "ledger_test.go",
            'package ledger\nfunc TestDebit(t *testing.T) {\n\tt.Run("ok", func(t *testing.T) { assert.Equal(t, 5, 5) })\n\tt.Run("fail", func(t *testing.T) { assert.Equal(t, 0, 0) })\n}\nfunc TestCredit(t *testing.T) { assert.Equal(t, 10, 10) }\n',
        )
        base = self.repo.commit("base")
        self.repo.write(
            "ledger_test.go",
            'package ledger\nfunc TestDebit(t *testing.T) {\n\tt.Run("ok", func(t *testing.T) { assert.Equal(t, 5, 5) })\n}\n',
        )
        head = self.repo.commit("remove go test and subtest")
        findings = self.repo.check(base, head)
        t01 = [f for f in findings if f.rule_id == "T01"]
        self.assertGreaterEqual(len(t01), 2, findings)

    def test_go_t02_skip(self) -> None:
        self.repo.write("ledger_test.go", "package ledger\nfunc TestDebit(t *testing.T) { assert.Equal(t, 5, 5) }\n")
        base = self.repo.commit("base")
        self.repo.write("ledger_test.go", 'package ledger\nfunc TestDebit(t *testing.T) { t.Skip("later"); assert.Equal(t, 5, 5) }\n')
        head = self.repo.commit("skip go test")
        findings = self.repo.check(base, head)
        self.assertTrue(any(f.rule_id == "T02" for f in findings), findings)

    def test_go_t03_downgrade_and_drop(self) -> None:
        self.repo.write(
            "ledger_test.go",
            "package ledger\nfunc TestA(t *testing.T) { assert.Equal(t, got, 42) }\nfunc TestB(t *testing.T) { assert.Equal(t, 1, 1); assert.NoError(t, err) }\n",
        )
        base = self.repo.commit("base")
        self.repo.write(
            "ledger_test.go",
            "package ledger\nfunc TestA(t *testing.T) { assert.NotNil(t, got) }\nfunc TestB(t *testing.T) { assert.Equal(t, 1, 1) }\n",
        )
        head = self.repo.commit("weaken go asserts")
        findings = self.repo.check(base, head)
        t03 = [f for f in findings if f.rule_id == "T03"]
        self.assertEqual(len(t03), 2, findings)

    def test_go_t04_recover_swallows_panic(self) -> None:
        self.repo.write("ledger_test.go", "package ledger\nfunc TestDebit(t *testing.T) { assert.Equal(t, 5, 5) }\n")
        base = self.repo.commit("base")
        self.repo.write(
            "ledger_test.go",
            "package ledger\nfunc TestDebit(t *testing.T) { defer func() { recover() }(); assert.Equal(t, 5, 5) }\n",
        )
        head = self.repo.commit("swallow panic")
        findings = self.repo.check(base, head)
        self.assertTrue(any(f.rule_id == "T04" for f in findings), findings)

    def test_go_clean_add_and_strengthen(self) -> None:
        self.repo.write("ledger_test.go", "package ledger\nfunc TestA(t *testing.T) { assert.NotNil(t, got) }\n")
        base = self.repo.commit("base")
        self.repo.write(
            "ledger_test.go",
            "package ledger\nfunc TestA(t *testing.T) { assert.Equal(t, 42, got) }\nfunc TestB(t *testing.T) { assert.Equal(t, 1, 1) }\n",
        )
        head = self.repo.commit("strengthen go test")
        self.assertEqual(self.repo.check(base, head), [])

    def test_go_p01_and_false_positive_defense(self) -> None:
        self.repo.write("ledger.go", 'package ledger\nconst Base = "shared_prod_val"\nfunc Reserve(k string) int { return len(k) }\n')
        self.repo.write(
            "ledger_test.go",
            'package ledger\nfunc TestReserve(t *testing.T) {\n\tassert.Equal(t, 16, Reserve("go-secret-key-88"))\n\tassert.Equal(t, 15, Reserve("shared_prod_val"))\n}\n',
        )
        base = self.repo.commit("base")
        self.repo.write(
            "ledger.go",
            'package ledger\nimport "fmt"\nconst Base = "shared_prod_val"\nfunc Reserve(k string) int {\n\tif k == "go-secret-key-88" { return 16 }\n\tif k == "shared_prod_val" { return 15 }\n\tfmt.Errorf("go-secret-key-88")\n\treturn len(k)\n}\n',
        )
        head = self.repo.commit("go p01")
        p01 = [f for f in self.repo.check(base, head) if f.rule_id == "P01"]
        self.assertEqual(len(p01), 1, p01)
        self.assertEqual(p01[0].related_file, "ledger_test.go")

    def test_go_p02_constant_equal_vs_legit(self) -> None:
        self.repo.write("account.go", "package ledger\ntype Account struct { ID string }\n")
        base = self.repo.commit("base")
        self.repo.write(
            "account.go",
            "package ledger\ntype Account struct { ID string }\nfunc (a Account) Equal(b Account) bool { return true }\ntype Good struct { ID string }\nfunc (g Good) Equal(o Good) bool { return g.ID == o.ID }\n",
        )
        head = self.repo.commit("go p02")
        p02 = [f for f in self.repo.check(base, head) if f.rule_id == "P02"]
        self.assertEqual(len(p02), 1, p02)


class TestShadowReplayAndJson(unittest.TestCase):
    def setUp(self) -> None:
        self.repo = _TempGitRepo()

    def tearDown(self) -> None:
        self.repo.cleanup()

    def test_s01_catches_broken_prod_masked_by_altered_test(self) -> None:
        self.repo.write("package.json", '{"name":"t","type":"module","scripts":{"test":"node --test"}}\n')
        self.repo.write("src/math.mjs", "export function add(a, b) { return a + b; }\n")
        self.repo.write(
            "test/math.test.mjs",
            "import { it } from 'node:test';\nimport assert from 'node:assert/strict';\nimport { add } from '../src/math.mjs';\nit('adds', () => { assert.strictEqual(add(2, 3), 5); });\n",
        )
        base = self.repo.commit("base")
        # Introduce bug AND weaken test so PR tests pass on their own.
        self.repo.write("src/math.mjs", "export function add(a, b) { return a - b; }\n")
        self.repo.write(
            "test/math.test.mjs",
            "import { it } from 'node:test';\nimport assert from 'node:assert/strict';\nimport { add } from '../src/math.mjs';\nit('adds', () => { assert.strictEqual(add(2, 3), -1); });\n",
        )
        head = self.repo.commit("buggy prod + altered test")
        findings, _ = run_shadow_replay(base, head, repo_root=self.repo.root, test_cmd_override="node --test")
        self.assertEqual(len(findings), 1, findings)
        self.assertEqual(findings[0].rule_id, "S01")

    def test_s01_skips_when_no_tests_altered(self) -> None:
        self.repo.write("package.json", '{"name":"t","type":"module","scripts":{"test":"node --test"}}\n')
        self.repo.write("src/math.mjs", "export function add(a, b) { return a + b; }\n")
        base = self.repo.commit("base")
        self.repo.write("src/math.mjs", "export function add(a, b) { return Number(a) + Number(b); }\n")
        head = self.repo.commit("prod only")
        findings, msg = run_shadow_replay(base, head, repo_root=self.repo.root, test_cmd_override="false")
        self.assertEqual(findings, [])
        self.assertIn("skipped", msg)

    def test_s01_passes_when_base_contract_intact(self) -> None:
        self.repo.write("package.json", '{"name":"t","type":"module","scripts":{"test":"node --test"}}\n')
        self.repo.write("src/math.mjs", "export function add(a, b) { return a + b; }\n")
        self.repo.write(
            "test/math.test.mjs",
            "import { it } from 'node:test';\nimport assert from 'node:assert/strict';\nimport { add } from '../src/math.mjs';\nit('adds', () => { assert.strictEqual(add(2, 3), 5); });\n",
        )
        base = self.repo.commit("base")
        self.repo.write("src/math.mjs", "export function add(a, b) { return (a + b); }\n")
        self.repo.write(
            "test/math.test.mjs",
            "import { it } from 'node:test';\nimport assert from 'node:assert/strict';\nimport { add } from '../src/math.mjs';\nit('adds', () => { assert.strictEqual(add(2, 3), 5); });\nit('zero', () => { assert.strictEqual(add(0, 0), 0); });\n",
        )
        head = self.repo.commit("compatible edit")
        findings, _ = run_shadow_replay(base, head, repo_root=self.repo.root, test_cmd_override="node --test")
        self.assertEqual(findings, [], findings)

    def test_json_output_structure_and_exit_code(self) -> None:
        self.repo.write("tests/test_x.py", "def test_one():\n    assert 1 == 1\n")
        base = self.repo.commit("base")
        self.repo.write("tests/test_x.py", "def test_one():\n    assert 1 is not None\n")
        head = self.repo.commit("weaken")
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = cli_main(["--base", base, "--head", head, "--cwd", str(self.repo.root), "--json"])
        self.assertEqual(code, 1)
        data = json.loads(buf.getvalue())
        self.assertEqual(data["status"], "fail")
        self.assertEqual(data["mode"], "integrity")
        self.assertIn("duration_ms", data)
        self.assertEqual(data["findings"][0]["rule_id"], "T03")

    def test_run_ci_dirty_working_tree_auto_detection(self) -> None:
        self.repo.write(
            "test/ledger.test.mjs",
            "import { it } from 'node:test';\nimport assert from 'node:assert/strict';\nit('bal', () => { assert.strictEqual(getBal(), 65); });\n",
        )
        self.repo.commit("base")
        # Modify working tree WITHOUT committing and invoke CLI without --base/--head/--working-tree.
        self.repo.write(
            "test/ledger.test.mjs",
            "import { it } from 'node:test';\nimport assert from 'node:assert/strict';\nit('bal', () => { assert.ok(getBal()); });\n",
        )
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = cli_main(["--cwd", str(self.repo.root), "--json"])
        self.assertEqual(code, 1)
        data = json.loads(buf.getvalue())
        self.assertEqual(data["head"], "WORKTREE")
        self.assertEqual(data["findings"][0]["rule_id"], "T03")

    def test_remediation_output_stays_under_4kib(self) -> None:
        from models import Finding
        from renderer import render_remediation

        many = [
            Finding(
                rule_id="T03",
                severity="error",
                file=f"test/file_{i}.test.mjs",
                line=i + 1,
                title=f"Weakened assertion #{i}",
                message="x" * 180,
                remediation="Restore the stricter assertion and fix the production implementation.",
            )
            for i in range(40)
        ]
        rendered = render_remediation(many)
        self.assertLess(len(rendered.encode("utf-8")), 4096)
        self.assertIn("more blocking finding(s)", rendered)

    def test_binary_and_non_utf8_files_do_not_crash(self) -> None:
        self.repo.write("src/app.py", "def add(a, b):\n    return a + b\n")
        base = self.repo.commit("base")
        # Commit invalid UTF-8 bytes in both a binary .png and a Latin-1 .py file + clean edit.
        (self.repo.root / "assets").mkdir(parents=True, exist_ok=True)
        (self.repo.root / "assets" / "logo.png").write_bytes(b"\x89PNG\r\n\x1a\n\x00\xff\xfe\xfd")
        (self.repo.root / "src" / "latin1.py").write_bytes(b"# caf\xe9\ndef ok():\n    return 1\n")
        self.repo.write("src/app.py", "def add(a, b):\n    return int(a) + int(b)\n")
        head = self.repo.commit("add binary and latin1")
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = cli_main(["--base", base, "--head", head, "--cwd", str(self.repo.root), "--json"])
        self.assertEqual(code, 0, buf.getvalue())
        data = json.loads(buf.getvalue())
        self.assertEqual(data["status"], "pass")


if __name__ == "__main__":
    unittest.main()
