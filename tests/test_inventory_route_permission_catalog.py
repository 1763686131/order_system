import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from utils.permission_catalog import ALL_PERMISSION_CODES, PERMISSION_MODULES


class InventoryRoutePermissionCatalogTests(unittest.TestCase):
    def test_stocktake_and_transfer_permissions_are_exposed_in_role_management(self):
        expected = {
            "admin_stocktakes": ("库存盘点", "admin.route.inventory.stocktakes"),
            "admin_warehouse_transfers": ("仓库调拨", "admin.route.inventory.transfers"),
        }

        for module_code, (module_name, permission_code) in expected.items():
            with self.subTest(module=module_code):
                module = next(item for item in PERMISSION_MODULES if item["code"] == module_code)
                self.assertEqual(module["name"], module_name)
                codes = {item["code"] for item in module["permissions"]}
                prefix = "admin.inventory.stocktake" if module_code == "admin_stocktakes" else "admin.inventory.transfer"
                actions = {"create", "delete", "audit", "reverse_audit"}
                if module_code == "admin_stocktakes":
                    actions.add("edit")
                self.assertEqual(codes, {permission_code, *(f"{prefix}.{action}" for action in actions)})
                self.assertIn(permission_code, ALL_PERMISSION_CODES)


if __name__ == "__main__":
    unittest.main()
