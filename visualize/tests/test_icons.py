"""Tests for scripts/icons.py (icon finder/placer). Run: python3 tests/test_icons.py
Stdlib only. Covers find/exists, draw() geometry for every KIND entry, label
stripping, grouping, fresh ids, detached bindings, and the bundled assets."""
import json
import os
import subprocess
import sys
import unittest
from collections import Counter
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))
import icons  # noqa: E402
from excal import Box, Doc  # noqa: E402

TOL = 0.5
CONTRACT_KINDS = """client browser mobile user users attacker service server api gateway lb cdn dns
cache db sql nosql docdb store bucket objectstore queue topic stream worker cron scheduler search
auth iam firewall waf vpc k8s pod container function lambda email push monitoring logs key secret
vault internet cloud ml model warehouse datalake analytics""".split()


def place(ref, x=100.0, y=200.0, size=48):
    d = Doc()
    b = icons.draw(d, ref, x, y, size=size)
    return d, b


def src_elements(ref):
    kind, *rest = icons._parse(ref)
    return rest[2] if kind == "lib" else []


class TestFindExists(unittest.TestCase):
    def test_contract_kinds_present(self):
        missing = [k for k in CONTRACT_KINDS if k not in icons.KIND]
        self.assertEqual(missing, [])

    def test_every_kind_ref_exists(self):
        bad = {k: v for k, v in icons.KIND.items() if not icons.exists(v)}
        self.assertEqual(bad, {})

    def test_exists(self):
        self.assertTrue(icons.exists("SD:load BALANCER"))
        self.assertTrue(icons.exists("logo:apachekafka"))
        self.assertTrue(icons.exists("db"))  # bare KIND name
        self.assertTrue(icons.exists("sw:DNS+label"))
        for bad in ("aws:Nope", "logo:nope", "nonsense", "zzz:Kafka", ""):
            self.assertFalse(icons.exists(bad), bad)

    def test_find_kafka(self):
        self.assertEqual(icons.find("kafka")[:3],
                         ["data:Kafka", "logo:apachekafka", "aws:Managed Streaming for Apache Kafka"])

    def test_find_basics(self):
        self.assertEqual(icons.find("load balancer")[0], "sd:Load Balancer")
        self.assertIn("aws:ELB", icons.find("load balancer"))
        self.assertEqual(icons.find("postgres")[:2], ["sw:Postgres", "logo:postgresql"])
        self.assertEqual(icons.find("db")[0], icons.KIND["db"])
        self.assertEqual(icons.find("  "), [])
        self.assertLessEqual(len(icons.find("database", limit=3)), 3)

    def test_find_results_exist(self):
        for q in ("kafka", "load balancer", "postgres", "queue", "auth", "k8s", "node", "redis", "cdn"):
            res = icons.find(q)
            self.assertTrue(res, q)
            for r in res:
                self.assertTrue(icons.exists(r), (q, r))


class TestBbox(unittest.TestCase):
    def test_points_bbox_uses_point_extent(self):
        line = {"type": "line", "x": 100, "y": 50, "width": 999, "height": 999,
                "points": [[0, 0], [-40, 20], [30, -10]]}
        self.assertEqual(icons.bbox([line]), (60, 40, 130, 70))

    def test_shape_bbox(self):
        r = {"type": "rectangle", "x": 10, "y": 20, "width": 30, "height": 40}
        self.assertEqual(icons.bbox([r]), (10, 20, 40, 60))


class TestDrawEveryKind(unittest.TestCase):
    def check(self, kind, ref, size=48):
        x, y = 100.0, 200.0
        d, b = place(ref, x, y, size)
        self.assertIsInstance(b, Box)
        els = d.elements
        self.assertTrue(els, ref)
        # returned box == actual drawn bounds, fits the square, long side == size, centered
        bx = icons.bbox(els)
        self.assertAlmostEqual(b.x, bx[0], delta=TOL, msg=ref)
        self.assertAlmostEqual(b.y, bx[1], delta=TOL, msg=ref)
        self.assertAlmostEqual(b.right, bx[2], delta=TOL, msg=ref)
        self.assertAlmostEqual(b.bottom, bx[3], delta=TOL, msg=ref)
        self.assertGreaterEqual(b.x, x - TOL, ref)
        self.assertGreaterEqual(b.y, y - TOL, ref)
        self.assertLessEqual(b.right, x + size + TOL, ref)
        self.assertLessEqual(b.bottom, y + size + TOL, ref)
        self.assertAlmostEqual(max(b.w, b.h), size, delta=TOL, msg=ref)
        self.assertAlmostEqual(b.cx, x + size / 2, delta=TOL, msg=ref)
        self.assertAlmostEqual(b.cy, y + size / 2, delta=TOL, msg=ref)
        ids = [e["id"] for e in els]
        self.assertEqual(len(ids), len(set(ids)), ref)
        want = icons.KIND.get(ref, ref).lower()
        for e in els:
            self.assertEqual((e.get("customData") or {}).get("icon", "").lower(), want, ref)
        if ref.startswith("logo:"):
            (img,) = els
            self.assertEqual(img["type"], "image")
            self.assertIn(img["fileId"], d.files)
            self.assertTrue(d.files[img["fileId"]]["dataURL"].startswith("data:image/svg+xml;base64,"))
            return
        self.assertIs(b.el, els[0], ref)
        hit = [e for e in els if (e.get("customData") or {}).get("hitbox")]
        self.assertEqual(hit, [b.el], f"{ref}: want exactly one hitbox, returned as Box.el")
        self.assertEqual((hit[0]["type"], hit[0]["strokeColor"], hit[0]["backgroundColor"]),
                         ("rectangle", "transparent", "transparent"), ref)
        self.assertAlmostEqual(hit[0]["width"], b.w, delta=TOL)
        self.assertAlmostEqual(hit[0]["height"], b.h, delta=TOL)
        els = [e for e in els if e is not hit[0]]
        src = src_elements(ref)
        src_ids = {e.get("id") for e in src}
        self.assertFalse(src_ids & set(ids), f"{ref}: ids not fresh")
        # one shared group id
        gids = {tuple(e["groupIds"]) for e in els}
        self.assertEqual(len(gids), 1, ref)
        self.assertEqual(len(next(iter(gids))), 1, ref)
        # text stripped unless +label (and then present)
        texts = [e for e in els if e["type"] == "text"]
        if ref.endswith("+label"):
            self.assertTrue(texts, f"{ref}: label text missing")
        else:
            self.assertEqual(texts, [], f"{ref}: built-in text not stripped")
        # nothing dangling
        for e in els:
            self.assertIsNone(e.get("boundElements"), ref)
            self.assertIsNone(e.get("containerId"), ref)
            self.assertIsNone(e.get("frameId"), ref)
            self.assertIsNone(e.get("startBinding"), ref)
            self.assertIsNone(e.get("endBinding"), ref)
            self.assertNotIn("index", e)
        # roughness preserved
        kept = [e for e in src if icons._visible(e) and (e["type"] != "text" or ref.endswith("+label"))]
        self.assertTrue(set(Counter(e["roughness"] for e in els)) <= set(e.get("roughness") for e in kept), ref)

    def test_every_kind(self):
        for kind, ref in icons.KIND.items():
            with self.subTest(kind=kind, ref=ref):
                self.check(kind, ref)

    def test_bare_kind_name_and_other_sizes(self):
        self.check("db", "db", size=48)
        self.check("lb", icons.KIND["lb"], size=96)
        self.check("user", icons.KIND["user"], size=36)

    def test_aspect_kept(self):
        ref = "sd:Load Balancer"  # tall, narrow item
        x1, y1, x2, y2 = icons.bbox([e for e in src_elements(ref) if e["type"] != "text" and icons._visible(e)])
        _, b = place(ref, size=60)
        self.assertAlmostEqual(b.w / b.h, (x2 - x1) / (y2 - y1), places=3)

    def test_fresh_ids_each_call(self):
        d = Doc()
        icons.draw(d, "aws:Lambda", 0, 0)
        icons.draw(d, "aws:Lambda", 100, 0)
        self.assertEqual(len({e["id"] for e in d.elements}), len(d.elements))
        self.assertEqual(len({e["groupIds"][0] for e in d.elements}), 2)

    def test_source_not_mutated(self):
        before = json.dumps(src_elements("sd:CDN"), sort_keys=True)
        place("sd:CDN+label")
        place("sd:CDN")
        self.assertEqual(before, json.dumps(src_elements("sd:CDN"), sort_keys=True))

    def test_logo_brand_color(self):
        d, _ = place("logo:apachekafka")
        import base64
        svg = base64.b64decode(next(iter(d.files.values()))["dataURL"].split(",", 1)[1]).decode()
        self.assertIn('fill="#231F20"', svg)
        d, _ = place("logo:vault")  # pale brand yellow falls back to ink
        svg = base64.b64decode(next(iter(d.files.values()))["dataURL"].split(",", 1)[1]).decode()
        self.assertIn('fill="#1e1e1e"', svg)

    def test_bad_ref_raises_with_hint(self):
        with self.assertRaises(KeyError) as cm:
            place("sd:Load Balancr")
        self.assertIn("Load Balancer", str(cm.exception))

    def test_doc_saves(self):
        d = Doc()
        for i, ref in enumerate(sorted(set(icons.KIND.values()))):
            icons.draw(d, ref, (i % 10) * 80, (i // 10) * 80)
        data = d.to_dict()
        ids = {e["id"] for e in data["elements"]}
        self.assertEqual(len(ids), len(data["elements"]))
        for e in data["elements"]:
            for be in e.get("boundElements") or []:
                self.assertIn(be["id"], ids)
            if e["type"] == "image":
                self.assertIn(e["fileId"], data["files"])
        json.dumps(data)


class TestAssets(unittest.TestCase):
    def test_libraries_are_v2_named_no_images(self):
        for alias, fn in icons.LIBS.items():
            data = json.loads((icons.LIB_DIR / fn).read_text(encoding="utf-8"))
            self.assertEqual(data.get("version"), 2, fn)
            names = [it["name"] for it in data["libraryItems"]]
            self.assertTrue(all(n.strip() for n in names), fn)
            self.assertEqual(len({n.lower() for n in names}), len(names), fn)
            for it in data["libraryItems"]:
                for e in it["elements"]:
                    self.assertNotEqual(e["type"], "image", fn)
                    self.assertFalse(e.get("link"), fn)

    def test_every_library_item_draws(self):
        for alias in icons.LIBS:
            for name in icons.names(alias):
                with self.subTest(ref=f"{alias}:{name}"):
                    _, b = place(f"{alias}:{name}", size=40)
                    self.assertAlmostEqual(max(b.w, b.h), 40, delta=TOL)

    def test_logos_have_metadata(self):
        meta = json.loads((icons.LOGO_DIR / "logos.json").read_text(encoding="utf-8"))
        svgs = {p.stem for p in icons.LOGO_DIR.glob("*.svg")}
        self.assertEqual(svgs, set(meta))
        for slug, m in meta.items():
            self.assertTrue(m.get("title"), slug)
            if m.get("hex") is not None:
                self.assertRegex(m["hex"], r"^#[0-9A-Fa-f]{6}$", slug)
            raw = (icons.LOGO_DIR / f"{slug}.svg").read_text(encoding="utf-8").lower()
            self.assertNotIn("<script", raw, slug)
            self.assertNotIn("javascript:", raw, slug)


class TestCLI(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run([sys.executable, str(SCRIPTS / "icons.py"), *args],
                              capture_output=True, text=True, check=True).stdout

    def test_query_lines(self):
        out = self.run_cli("kafka", "load balancer").strip().splitlines()
        self.assertEqual(len(out), 2)
        self.assertTrue(out[0].startswith("kafka: data:Kafka | logo:apachekafka"))
        self.assertTrue(out[1].startswith("load balancer: sd:Load Balancer"))

    def test_kinds_compact(self):
        out = self.run_cli("--kinds").strip().splitlines()
        self.assertLess(len(out), 30)
        self.assertTrue(all(len(l) <= 120 for l in out))
        self.assertIn("lb=" + icons.KIND["lb"], " ".join(out))

    def test_sheet(self):
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, "k.excalidraw")
            self.run_cli("--sheet", "kinds", p)
            data = json.loads(Path(p).read_text(encoding="utf-8"))
            self.assertGreater(len(data["elements"]), len(icons.KIND))


if __name__ == "__main__":
    unittest.main(verbosity=1)
