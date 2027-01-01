"""
Lệnh bảo trì chạy tay, tại thư mục gốc dự án:

    python -m backend.maintenance khach-trung          # chỉ liệt kê hồ sơ khách trùng số điện thoại
    python -m backend.maintenance khach-trung --gop    # gộp các hồ sơ trùng, rồi tạo ràng buộc duy nhất
    python -m backend.maintenance don-do-dang          # trả kho cho đơn website bỏ dở
"""
import sys

from backend.bootstrap import ensure_hq_unique_constraints
from backend.consistency import merge_duplicate_customers, recover_web_sagas
from backend.db import connect_hq_admin


def main(argv) -> int:
    command = argv[0] if argv else ""
    if command == "khach-trung":
        apply = "--gop" in argv
        groups = merge_duplicate_customers(apply=apply)
        for g in groups:
            print(f"Giữ {g['keep']}, {'đã gộp' if apply else 'trùng với'}: {', '.join(g['merge'])}")
        print(f"{len(groups)} số điện thoại có nhiều hồ sơ.")
        if apply:
            with connect_hq_admin() as hq:
                ok = ensure_hq_unique_constraints(hq)["customerPhone"]
            print("Ràng buộc duy nhất cho số điện thoại:", "đã có" if ok else "chưa tạo được")
        return 0
    if command == "don-do-dang":
        print(recover_web_sagas())
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
