"""
Các quy tắc nhất quán trên toàn chuỗi mà một nút PostgreSQL đơn lẻ không tự bảo đảm được:

1. Số điện thoại khách và mã nhân viên chỉ thuộc về một bản ghi trên cả chuỗi.
2. Hồ sơ khách tạo ở chi nhánh lúc mất mạng được gộp vào hồ sơ đã có khi nối lại trụ sở.
3. Đơn website lấy hàng ở nhiều chi nhánh luôn kết thúc: hoặc đủ hàng, hoặc trả lại đúng số đã trừ.
"""
import json
import re
from typing import Any, Dict, List, Optional, Tuple

import psycopg2

from backend.bootstrap import PHONE_NORM_SQL, PHONE_NORM_VALID_SQL
from backend.config import BRANCH_NODES
from backend.db import connect_branch, connect_hq, execute, fetch_all, fetch_one

# =============================================================================
# 1. Khách hàng: tra theo số điện thoại bằng chỉ mục, mỗi số một hồ sơ
# =============================================================================


def norm_phone(value: Any) -> str:
    return re.sub(r"\D+", "", str(value or ""))


def find_customers_by_phone(conn, phone: str, columns: str = "*") -> List[Dict[str, Any]]:
    """Tìm khách theo số điện thoại đã bỏ ký tự phân cách, dùng chỉ mục khi số có từ 9 chữ số."""
    norm = norm_phone(phone)
    if not norm:
        return []
    valid = f"AND {PHONE_NORM_VALID_SQL}" if len(norm) >= 9 else ""
    return fetch_all(
        conn,
        f"SELECT {columns} FROM customers WHERE {PHONE_NORM_SQL} = %s {valid} ORDER BY created_at, customer_id",
        (norm,),
    )


def find_customer_by_phone(conn, phone: str, columns: str = "*") -> Optional[Dict[str, Any]]:
    rows = find_customers_by_phone(conn, phone, columns)
    return rows[0] if rows else None


def ensure_hq_customer(
    hq, customer_id: str, name: str, phone: str, email: str = ""
) -> Tuple[str, int]:
    """
    Đưa một khách tạo ở chi nhánh về trụ sở. Trả về (mã khách chính thức, phiên bản hồ sơ).
    Nếu số điện thoại đã có hồ sơ khác thì trả về hồ sơ đó, không tạo thêm.
    """
    cols = "customer_id, current_revision"
    row = fetch_one(hq, f"SELECT {cols} FROM customers WHERE customer_id = %s", (customer_id,))
    if not row and len(norm_phone(phone)) >= 9:
        row = find_customer_by_phone(hq, phone, cols)
    if not row:
        execute(
            hq,
            """
            INSERT INTO customers (customer_id, name, phone, email, address, tier)
            VALUES (%s, %s, %s, %s, '', 'Thành viên')
            ON CONFLICT DO NOTHING
            """,
            (customer_id, name or "Khách lẻ", phone or "-", email or "-"),
        )
        row = fetch_one(hq, f"SELECT {cols} FROM customers WHERE customer_id = %s", (customer_id,))
        if not row:  # Chi nhánh khác vừa tạo cùng số điện thoại
            row = find_customer_by_phone(hq, phone, cols)
    if not row:
        raise RuntimeError(f"Không đưa được khách {customer_id} về trụ sở.")
    return row["customer_id"], max(1, int(row.get("current_revision") or 1))


def relink_customer_on_shard(cn, branch_id: int, old_id: str, new_id: str, new_revision: int) -> int:
    """Chuyển đơn hàng và phiếu bảo hành của một chi nhánh từ mã khách cũ sang mã chính thức."""
    if not old_id or old_id == new_id:
        return 0
    with cn.cursor() as cur:
        cur.execute(
            "UPDATE orders SET customer_id = %s, customer_revision = %s WHERE branch_id = %s AND customer_id = %s",
            (new_id, new_revision, branch_id, old_id),
        )
        moved = cur.rowcount
        cur.execute(
            "UPDATE warranties SET customer_id = %s WHERE branch_id = %s AND customer_id = %s",
            (new_id, branch_id, old_id),
        )
        moved += cur.rowcount
    if moved:
        execute(
            cn,
            """
            INSERT INTO shard_audit_logs (branch_id, target_table, entity_id, action, detail)
            VALUES (%s, 'customers', %s, 'CUSTOMER_MERGED', %s::jsonb)
            """,
            (branch_id, new_id, json.dumps({"from": old_id, "rows": moved})),
        )
    return moved


def merge_duplicate_customers(apply: bool = False) -> List[Dict[str, Any]]:
    """
    Liệt kê các nhóm hồ sơ khách trùng số điện thoại. Với apply=True thì gộp: giữ hồ sơ có mật khẩu,
    nếu không có thì giữ hồ sơ cũ nhất. Cần mọi chi nhánh đang hoạt động. Chạy lại nhiều lần vẫn an toàn.
    """
    with connect_hq() as hq:
        rows = fetch_all(
            hq,
            f"""
            SELECT customer_id, name, phone, current_revision, {PHONE_NORM_SQL} AS norm,
                   COALESCE(BTRIM(password_hash), '') <> '' AS has_account, created_at
            FROM customers
            WHERE {PHONE_NORM_VALID_SQL}
              AND {PHONE_NORM_SQL} IN (
                  SELECT {PHONE_NORM_SQL} FROM customers WHERE {PHONE_NORM_VALID_SQL}
                  GROUP BY 1 HAVING COUNT(*) > 1
              )
            ORDER BY norm, has_account DESC, created_at, customer_id
            """,
        )
    groups: Dict[str, List[Dict[str, Any]]] = {}
    for r in rows:
        groups.setdefault(r["norm"], []).append(r)

    report = []
    for members in groups.values():
        keep, extras = members[0], members[1:]
        report.append({"keep": keep["customer_id"], "merge": [m["customer_id"] for m in extras]})
        if not apply:
            continue
        rev = max(1, int(keep.get("current_revision") or 1))
        for extra in extras:
            for bn in BRANCH_NODES:
                with connect_branch(bn.branch_id) as cn:
                    relink_customer_on_shard(cn, bn.branch_id, extra["customer_id"], keep["customer_id"], rev)
            with connect_hq() as hq:
                execute(
                    hq,
                    "UPDATE hq_warranties SET customer_id = %s WHERE customer_id = %s",
                    (keep["customer_id"], extra["customer_id"]),
                )
                execute(hq, "DELETE FROM customers WHERE customer_id = %s", (extra["customer_id"],))
                execute(
                    hq,
                    """
                    INSERT INTO hq_audit_logs (target_table, entity_id, action, detail)
                    VALUES ('customers', %s, 'CUSTOMER_MERGED', %s::jsonb)
                    """,
                    (keep["customer_id"], json.dumps({"from": extra["customer_id"]})),
                )
    return report


# =============================================================================
# 2. Sổ đăng ký nhân viên ở trụ sở
# =============================================================================


def claim_staff(hq, staff_id: str, branch_id: int, allow_move: bool = False) -> Optional[int]:
    """Giữ mã nhân viên cho một chi nhánh. Trả về mã chi nhánh khác nếu mã đã thuộc nơi đó."""
    row = fetch_one(
        hq,
        """
        INSERT INTO staff_registry (staff_id, branch_id) VALUES (%s, %s)
        ON CONFLICT (staff_id) DO UPDATE SET branch_id = EXCLUDED.branch_id, updated_at = NOW()
        WHERE staff_registry.branch_id = EXCLUDED.branch_id OR %s
        RETURNING branch_id
        """,
        (staff_id, branch_id, allow_move),
    )
    if row:
        return None
    other = fetch_one(hq, "SELECT branch_id FROM staff_registry WHERE staff_id = %s", (staff_id,))
    return int(other["branch_id"]) if other else None


# =============================================================================
# 3. Đơn website lấy hàng ở nhiều chi nhánh
# =============================================================================


def open_web_saga(cn, branch_id: int, order_id: str) -> None:
    execute(
        cn,
        "INSERT INTO web_order_sagas (branch_id, order_id, state) VALUES (%s, %s, 'OPEN')",
        (branch_id, order_id),
    )


def record_web_hold(cn, branch_id: int, order_id: str, sku: str, qty: int) -> None:
    """Ghi số hàng đã trừ, trong cùng giao dịch với lệnh trừ kho."""
    execute(
        cn,
        "INSERT INTO web_order_holds (branch_id, order_id, sku, qty) VALUES (%s, %s, %s, %s)",
        (branch_id, order_id, sku, qty),
    )


def commit_web_saga(cn, branch_id: int, order_id: str) -> bool:
    """Chốt đơn, trong cùng giao dịch với lệnh ghi đơn. Trả về False nếu đơn đã bị hủy vì quá hạn."""
    row = fetch_one(
        cn,
        """
        UPDATE web_order_sagas SET state = 'COMMITTED', settled = TRUE, updated_at = NOW()
        WHERE branch_id = %s AND order_id = %s AND state = 'OPEN' RETURNING order_id
        """,
        (branch_id, order_id),
    )
    return row is not None


def abort_web_saga(cn, branch_id: int, order_id: str) -> None:
    """Đánh dấu đơn bỏ dở; kho được trả ở bước sau."""
    execute(
        cn,
        """
        UPDATE web_order_sagas SET state = 'ABORTED', updated_at = NOW()
        WHERE branch_id = %s AND order_id = %s AND state = 'OPEN'
        """,
        (branch_id, order_id),
    )


def cancel_web_saga(cn, branch_id: int, order_id: str) -> None:
    """
    Gọi trong cùng giao dịch với sp_hoan_kho_huy_don. Thủ tục đó đã trả kho ở chi nhánh chính nên các
    dòng giữ hàng tại đây chỉ được đánh dấu; phần của chi nhánh khác được trả ở bước sau.
    """
    execute(
        cn,
        """
        INSERT INTO web_order_sagas (branch_id, order_id, state, settled) VALUES (%s, %s, 'CANCELLED', FALSE)
        ON CONFLICT (branch_id, order_id) DO UPDATE SET state = 'CANCELLED', settled = FALSE, updated_at = NOW()
        """,
        (branch_id, order_id),
    )
    execute(
        cn,
        "UPDATE web_order_holds SET released = TRUE, updated_at = NOW() WHERE branch_id = %s AND order_id = %s",
        (branch_id, order_id),
    )


def _remote_allocations(primary_branch_id: int, order_id: str) -> Dict[int, Dict[str, int]]:
    """Số hàng chi nhánh khác đã xuất cho đơn, đọc từ dòng đơn (dùng cho cả đơn tạo trước khi có nhật ký)."""
    out: Dict[int, Dict[str, int]] = {}
    with connect_branch(primary_branch_id) as cn:
        for r in fetch_all(
            cn,
            """
            SELECT oi.sku, (a->>'branch_id')::INT AS branch_id, SUM((a->>'qty')::INT) AS qty
            FROM order_items oi
            CROSS JOIN LATERAL jsonb_array_elements(
                CASE WHEN jsonb_typeof(oi.item_snapshot->'allocations') = 'array'
                     THEN oi.item_snapshot->'allocations' ELSE '[]'::jsonb END
            ) AS a
            WHERE oi.branch_id = %s AND oi.order_id = %s AND (a->>'branch_id')::INT <> %s
            GROUP BY oi.sku, a->>'branch_id'
            """,
            (primary_branch_id, order_id, primary_branch_id),
        ):
            if int(r["qty"] or 0) > 0:
                out.setdefault(int(r["branch_id"]), {})[r["sku"]] = int(r["qty"])
    return out


def release_web_holds(
    branch_id: int, order_id: str, reason: str, expected: Optional[Dict[str, int]] = None
) -> int:
    """
    Trả kho phần hàng một chi nhánh đã trừ cho đơn. Mỗi dòng chỉ trả đúng một lần vì việc cộng kho và
    việc đánh dấu released nằm chung một giao dịch.
    """
    with connect_branch(branch_id) as cn:
        for sku, qty in sorted((expected or {}).items()):
            execute(
                cn,
                """
                INSERT INTO web_order_holds (branch_id, order_id, sku, qty) VALUES (%s, %s, %s, %s)
                ON CONFLICT (branch_id, order_id, sku) DO NOTHING
                """,
                (branch_id, order_id, sku, qty),
            )
        rows = fetch_all(
            cn,
            """
            UPDATE web_order_holds SET released = TRUE, updated_at = NOW()
            WHERE branch_id = %s AND order_id = %s AND NOT released
            RETURNING sku, qty
            """,
            (branch_id, order_id),
        )
        for r in sorted(rows, key=lambda x: x["sku"]):
            execute(
                cn,
                """
                INSERT INTO branch_inventory (branch_id, sku, qty, updated_at)
                VALUES (%s, %s, %s, NOW())
                ON CONFLICT (branch_id, sku) DO UPDATE SET
                    qty = branch_inventory.qty + EXCLUDED.qty, updated_at = NOW()
                """,
                (branch_id, r["sku"], int(r["qty"])),
            )
            execute(
                cn,
                """
                INSERT INTO shard_audit_logs (branch_id, target_table, entity_id, action, detail)
                VALUES (%s, 'branch_inventory', %s, 'SP_COMPENSATE_STOCK', %s::jsonb)
                """,
                (branch_id, r["sku"], json.dumps({"qty": int(r["qty"]), "order_id": order_id, "reason": reason[:200]})),
            )
        if rows:
            execute(
                cn,
                """
                UPDATE serials SET status = 'TrongKho', order_id = NULL
                WHERE branch_id = %s AND order_id = %s AND status = 'DaBan'
                """,
                (branch_id, order_id),
            )
        return len(rows)


def settle_web_saga(primary_branch_id: int, order_id: str, reason: str) -> bool:
    """Trả kho ở mọi chi nhánh cho một đơn đã bỏ dở hoặc bị hủy. Trả về True khi đã trả xong hết."""
    with connect_branch(primary_branch_id) as cn:
        saga = fetch_one(
            cn,
            "SELECT state FROM web_order_sagas WHERE branch_id = %s AND order_id = %s",
            (primary_branch_id, order_id),
        )
    if not saga or saga["state"] not in ("ABORTED", "CANCELLED"):
        return True  # Đơn đã chốt (kể cả khi kết nối đứt đúng lúc xác nhận): không được trả kho
    done = True
    expected = _remote_allocations(primary_branch_id, order_id)
    for bn in BRANCH_NODES:
        try:
            release_web_holds(bn.branch_id, order_id, reason, expected.get(bn.branch_id))
        except psycopg2.OperationalError:
            done = False  # Chi nhánh đang mất liên lạc, luồng nền sẽ làm tiếp
    if done:
        with connect_branch(primary_branch_id) as cn:
            execute(
                cn,
                """
                UPDATE web_order_sagas SET settled = TRUE, updated_at = NOW()
                WHERE branch_id = %s AND order_id = %s AND state IN ('ABORTED', 'CANCELLED')
                """,
                (primary_branch_id, order_id),
            )
    return done


def recover_web_sagas(open_timeout_seconds: float = 120.0, limit: int = 50) -> Dict[str, int]:
    """
    Làm tiếp các đơn dang dở sau khi API tắt giữa chừng hoặc một chi nhánh mất liên lạc.
    Đơn còn OPEN quá hạn được chuyển sang ABORTED trước khi trả kho, nên yêu cầu cũ không thể chốt đơn nữa.
    """
    result = {"aborted": 0, "settled": 0, "waiting": 0}
    for bn in BRANCH_NODES:
        try:
            with connect_branch(bn.branch_id) as cn:
                result["aborted"] += len(
                    fetch_all(
                        cn,
                        """
                        UPDATE web_order_sagas SET state = 'ABORTED', updated_at = NOW()
                        WHERE branch_id = %s AND state = 'OPEN'
                          AND created_at < NOW() - make_interval(secs => %s)
                        RETURNING order_id
                        """,
                        (bn.branch_id, float(open_timeout_seconds)),
                    )
                )
                pending = fetch_all(
                    cn,
                    """
                    SELECT order_id, state FROM web_order_sagas
                    WHERE branch_id = %s AND NOT settled AND state IN ('ABORTED', 'CANCELLED')
                    ORDER BY updated_at LIMIT %s
                    """,
                    (bn.branch_id, limit),
                )
        except psycopg2.OperationalError:
            continue
        for p in pending:
            key = "settled" if settle_web_saga(bn.branch_id, p["order_id"], f"recover:{p['state']}") else "waiting"
            result[key] += 1
    return result


