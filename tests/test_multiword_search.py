#!/usr/bin/env python3
"""
Read-only integration tests for multi-word search in /api/unified/search
(backing admin Orders and Warranty search boxes) using seeded data.

Standard library only. Base URL is read from TECHCORE_BASE_URL
(default: http://127.0.0.1:8080).

Usage:
  python -m unittest tests/test_multiword_search.py
  TECHCORE_BASE_URL=http://127.0.0.1:8080 python tests/test_multiword_search.py
"""

import json
import os
import re
import sys
import unicodedata
import unittest
import urllib.parse
import urllib.request

REPO_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_DIR not in sys.path:
    sys.path.insert(0, REPO_DIR)

from backend import seed_data  # noqa: E402

BASE_URL = os.environ.get("TECHCORE_BASE_URL", "http://127.0.0.1:8080").rstrip("/")
_ADMIN_TOKEN = ""
_BRIDGE_STATE = {}


def _admin_login() -> str:
    payload = json.dumps(
        {
            "identifier": seed_data.DEMO_ADMIN_ACCOUNT["email"],
            "password": seed_data.DEMO_ADMIN_PASSWORD,
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        f"{BASE_URL}/api/admin/login",
        data=payload,
        headers={"Content-Type": "application/json", "Accept": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        body = json.loads(resp.read().decode("utf-8"))
        assert resp.status == 200 and body.get("token"), f"Admin login failed: {resp.status} {body}"
        return body["token"]


def _admin_logout(token: str) -> None:
    if not token:
        return
    try:
        req = urllib.request.Request(
            f"{BASE_URL}/api/admin/logout",
            headers={"X-Admin-Token": token},
            method="POST",
        )
        urllib.request.urlopen(req, timeout=5).read()
    except Exception:
        pass


def _fetch_bridge_state(token: str) -> dict:
    req = urllib.request.Request(
        f"{BASE_URL}/api/bridge/state",
        headers={"Accept": "application/json", "X-Admin-Token": token},
        method="GET",
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        assert resp.status == 200, f"GET /api/bridge/state failed: {resp.status}"
        return json.loads(resp.read().decode("utf-8"))


def unified_search_get(q: str, entity_type: str = "ALL", branch: str = "ALL") -> dict:
    params = urllib.parse.urlencode(
        {"q": q, "entity_type": entity_type, "branch": branch}
    )
    url = f"{BASE_URL}/api/unified/search?{params}"
    headers = {"Accept": "application/json"}
    if _ADMIN_TOKEN:
        headers["X-Admin-Token"] = _ADMIN_TOKEN
    req = urllib.request.Request(url, headers=headers, method="GET")
    with urllib.request.urlopen(req, timeout=15) as resp:
        assert resp.status == 200, f"Expected HTTP 200, got {resp.status}"
        return json.loads(resp.read().decode("utf-8"))


def result_ids(payload: dict) -> set:
    return {item.get("entityId") for item in (payload.get("results") or [])}


def _fold_text(text) -> str:
    raw = str(text or "").replace("đ", "d").replace("Đ", "D")
    decomposed = unicodedata.normalize("NFD", raw)
    return "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn").lower()


def _is_digit_group(token: str) -> bool:
    return bool(re.fullmatch(r"[\d.\-]+", token)) and any(ch.isdigit() for ch in token)


def _tokenize_query(query: str) -> list:
    raw_tokens = [t for t in (query or "").strip().split() if t]
    terms = []
    i = 0
    while i < len(raw_tokens):
        tok = raw_tokens[i]
        if _is_digit_group(tok):
            digits = [re.sub(r"\D+", "", tok)]
            j = i + 1
            while j < len(raw_tokens) and _is_digit_group(raw_tokens[j]):
                digits.append(re.sub(r"\D+", "", raw_tokens[j]))
                j += 1
            merged = "".join(digits)
            if merged:
                terms.append(("digits", merged, merged))
            i = j
            continue
        clean = tok.lstrip("#")
        folded = _fold_text(clean)
        compact = re.sub(r"[\s\-.]+", "", folded)
        if folded or compact:
            terms.append(("text", folded, compact))
        i += 1
    return terms


def _collect_item_fields(item: dict, state: dict) -> list:
    fields = [item.get("entityId"), item.get("branch"), item.get("title")]

    st = item.get("structured")
    if isinstance(st, dict):
        fields.extend(v for v in st.values() if isinstance(v, (str, int, float)))

    un = item.get("unstructured")
    if isinstance(un, dict):
        fields.extend([un.get("summary"), un.get("notes"), *(un.get("tags") or [])])
        diag = un.get("diagnostics")
        if isinstance(diag, dict):
            fields.extend(diag.values())
        elif isinstance(diag, list):
            fields.extend(diag)
        elif diag is not None:
            fields.append(diag)

    for m in (item.get("media") or []):
        if isinstance(m, dict):
            fields.extend([m.get("sha256"), m.get("filename"), m.get("caption"), *(m.get("tags") or [])])

    orders_by_id = {o["id"]: o for o in (state.get("orders") or []) if o.get("id")}
    warranties_by_id = {w["id"]: w for w in (state.get("warranties") or []) if w.get("id")}
    cust_by_id = {c["id"]: c for c in (state.get("customers") or []) if c.get("id")}
    prods_by_sku = {}
    for p in (state.get("products") or []):
        if p.get("sku"):
            prods_by_sku[p["sku"]] = p
    for p in (state.get("customProducts") or []):
        if p.get("sku") and p["sku"] not in prods_by_sku:
            prods_by_sku[p["sku"]] = p
    for sku, ed in (state.get("productEdits") or {}).items():
        if sku not in prods_by_sku:
            prods_by_sku[sku] = {"sku": sku, **ed}

    serials_by_code = {}
    serials_by_order = {}
    for s in (state.get("serials") or []):
        code = str(s.get("serial") or "").strip().upper()
        if code:
            serials_by_code[code] = s
        if s.get("orderId"):
            serials_by_order.setdefault(s["orderId"], []).append(s)

    etype = item.get("entityType")
    eid = item.get("entityId")

    if etype == "order":
        o = orders_by_id.get(eid)
        if o:
            cust = cust_by_id.get(o.get("customerId")) or {}
            fields.extend([
                o.get("id"),
                o.get("orderType"),
                o.get("status"),
                o.get("channel"),
                o.get("paymentMethod"),
                o.get("branch"),
                o.get("customerId"),
                o.get("customerName"),
                o.get("phone"),
                cust.get("name"),
                cust.get("phone"),
                cust.get("email"),
            ])
            for it in (o.get("items") or []):
                sku = it.get("sku")
                prod = prods_by_sku.get(sku) or {}
                fields.extend([sku, it.get("name"), prod.get("name"), prod.get("brand"), prod.get("category")])
            for s in (serials_by_order.get(eid) or []):
                s_sku = s.get("sku")
                sp = prods_by_sku.get(s_sku) or {}
                fields.extend([s.get("serial"), s_sku, sp.get("name")])
    elif etype == "warranty":
        w = warranties_by_id.get(eid)
        if w:
            cust = cust_by_id.get(w.get("customerId")) or {}
            s = serials_by_code.get(str(w.get("serial") or "").strip().upper()) or {}
            s_sku = s.get("sku")
            prod = prods_by_sku.get(s_sku) or {}
            if not cust and s.get("orderId") and s["orderId"] in orders_by_id:
                cust = cust_by_id.get(orders_by_id[s["orderId"]].get("customerId")) or {}
            fields.extend([
                w.get("id"),
                w.get("serial"),
                w.get("issue"),
                w.get("status"),
                w.get("branch"),
                w.get("customerId"),
                cust.get("name"),
                cust.get("phone"),
                cust.get("email"),
                s_sku,
                s.get("orderId"),
                prod.get("name"),
                prod.get("brand"),
                prod.get("category"),
            ])

    return fields


class TestMultiwordSearch(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        global _ADMIN_TOKEN, _BRIDGE_STATE
        _ADMIN_TOKEN = _admin_login()
        _BRIDGE_STATE = _fetch_bridge_state(_ADMIN_TOKEN)

    @classmethod
    def tearDownClass(cls):
        global _ADMIN_TOKEN, _BRIDGE_STATE
        _admin_logout(_ADMIN_TOKEN)
        _ADMIN_TOKEN = ""
        _BRIDGE_STATE = {}

    def assert_search_matches(self, payload: dict, query: str, expected_ids=(), excluded_ids=()):
        results = payload.get("results") or []
        ids = result_ids(payload)
        for eid in expected_ids:
            self.assertIn(eid, ids, f"Seeded record {eid} missing for query {query!r} (got {ids})")
        for eid in excluded_ids:
            self.assertNotIn(eid, ids, f"Non-matching record {eid} should not appear for query {query!r} (got {ids})")

        terms = _tokenize_query(query)
        for item in results:
            fields = _collect_item_fields(item, _BRIDGE_STATE)
            folded_parts = [_fold_text(f) for f in fields if f is not None and str(f).strip()]
            compact_parts = [re.sub(r"[\s\-.]+", "", p) for p in folded_parts]
            hay_folded = "\n".join(folded_parts)
            hay_compact = "\n".join(compact_parts)
            for kind, folded, compact in terms:
                matched = (
                    (compact in hay_compact)
                    if kind == "digits"
                    else (folded in hay_folded or compact in hay_compact)
                )
                self.assertTrue(
                    matched,
                    f"Result {item.get('entityId')} did not match term {folded!r} for query {query!r}",
                )

    # ------------------------------------------------------------------
    # Orders (entity_type="order")
    # ------------------------------------------------------------------
    def test_order_phone_prefix_and_compact_product(self):
        # KH-001 (0908 412 889) bought GPU-NV4070S (ASUS Dual GeForce RTX 4070 SUPER) in DH-2611-084
        # DH-2611-082 also has RTX 4070 (LAP-ROG16G) but belongs to KH-003 (028 3899 5511)
        payload = unified_search_get("0908 rtx4070", entity_type="order")
        self.assert_search_matches(
            payload,
            "0908 rtx4070",
            expected_ids={"DH-2611-084"},
            excluded_ids={"DH-2611-082"},
        )

    def test_order_phone_formats_with_spaces_dots_and_compact(self):
        for query in (
            "0908412889 rtx4070",
            "0908 412 rtx4070",
            "0908 412 889 rtx4070",
            "0908.412.889 rtx4070",
        ):
            with self.subTest(query=query):
                payload = unified_search_get(query, entity_type="order")
                self.assert_search_matches(
                    payload,
                    query,
                    expected_ids={"DH-2611-084"},
                    excluded_ids={"DH-2611-082"},
                )

    def test_order_cross_source_phone_and_mongo_note(self):
        # KH-002 (0912 773 204) in PostgreSQL + FurMark technical note in MongoDB -> DH-2611-083
        payload = unified_search_get("0912 773 furmark", entity_type="order")
        self.assert_search_matches(
            payload,
            "0912 773 furmark",
            expected_ids={"DH-2611-083"},
            excluded_ids={"DH-2611-085"},
        )

    def test_order_vietnamese_without_diacritics_and_compact_product(self):
        # KH-004 (Hoàng Thảo Vy, 0987 601 334) bought MON-LG27GP850 & SSD-SAM990P1T in DH-2611-081
        payload_name = unified_search_get("hoang thao vy 990pro", entity_type="order")
        self.assert_search_matches(payload_name, "hoang thao vy 990pro", expected_ids={"DH-2611-081"})

        payload_phone = unified_search_get("0987 601 lg27", entity_type="order")
        self.assert_search_matches(payload_phone, "0987 601 lg27", expected_ids={"DH-2611-081"})

    def test_order_and_semantics_excludes_partial_matches(self):
        # 098 matches DH-2611-081 (KH-004); rtx4070 matches DH-2611-084 & DH-2611-082; none matches both
        payload = unified_search_get("098 rtx4070", entity_type="order")
        self.assert_search_matches(
            payload,
            "098 rtx4070",
            excluded_ids={"DH-2611-081", "DH-2611-084", "DH-2611-082"},
        )

    def test_order_single_word_regression(self):
        payload = unified_search_get("FurMark", entity_type="order")
        self.assert_search_matches(payload, "FurMark", expected_ids={"DH-2611-083", "DH-2611-085"})

    # ------------------------------------------------------------------
    # Warranties (entity_type="warranty")
    # ------------------------------------------------------------------
    def test_warranty_phone_formats_and_compact_product(self):
        # RMA-2611-12: KH-006 (Nguyễn Văn Hùng, 0909 112 345), SN-NV4070S-7120 -> RTX 4070 SUPER
        for query in (
            "0909112345 rtx4070",
            "0909 112 rtx4070",
            "0909 112 345 rtx4070",
            "0909.112.345 rtx4070",
        ):
            with self.subTest(query=query):
                payload = unified_search_get(query, entity_type="warranty")
                self.assert_search_matches(
                    payload,
                    query,
                    expected_ids={"RMA-2611-12"},
                    excluded_ids={"RMA-2611-15"},
                )

    def test_warranty_phone_and_vietnamese_symptom(self):
        for query in ("0909 112 rè quạt", "0909 112 re quat"):
            with self.subTest(query=query):
                payload = unified_search_get(query, entity_type="warranty")
                self.assert_search_matches(payload, query, expected_ids={"RMA-2611-12"})

    def test_warranty_phone_and_tag_or_product(self):
        # RMA-2611-13: KH-008 (0934 881 209), coil-whine / Corsair RM850e
        payload_psu = unified_search_get("0934 881 coil-whine", entity_type="warranty")
        self.assert_search_matches(payload_psu, "0934 881 coil-whine", expected_ids={"RMA-2611-13"})

        # RMA-2611-11: KH-007 (0918 445 920), MSI MAG B650 TOMAHAWK
        payload_mb = unified_search_get("0918 445 b650", entity_type="warranty")
        self.assert_search_matches(payload_mb, "0918 445 b650", expected_ids={"RMA-2611-11"})

        # RMA-2611-15: KH-003 (028 3899 5511), ASUS ROG Zephyrus G16 ... RTX 4070
        payload_lap = unified_search_get("028 3899 rtx4070", entity_type="warranty")
        self.assert_search_matches(
            payload_lap,
            "028 3899 rtx4070",
            expected_ids={"RMA-2611-15"},
            excluded_ids={"RMA-2611-12"},
        )

    def test_warranty_and_semantics_excludes_partial_matches(self):
        # 0918 matches RMA-2611-11 (B650); rtx4070 matches RMA-2611-12 & RMA-2611-15; none matches both
        payload = unified_search_get("0918 rtx4070", entity_type="warranty")
        self.assert_search_matches(
            payload,
            "0918 rtx4070",
            excluded_ids={"RMA-2611-11", "RMA-2611-12", "RMA-2611-15"},
        )

    def test_warranty_single_word_regression(self):
        payload_symptom = unified_search_get("rè quạt", entity_type="warranty")
        self.assert_search_matches(payload_symptom, "rè quạt", expected_ids={"RMA-2611-12"})

        payload_serial = unified_search_get("SN-NV4070S-7120", entity_type="warranty")
        self.assert_search_matches(payload_serial, "SN-NV4070S-7120", expected_ids={"RMA-2611-12"})


if __name__ == "__main__":
    unittest.main()
