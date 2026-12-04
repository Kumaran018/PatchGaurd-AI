import enterpriseBenchmarkCode from "../../backend/tests/fixtures/enterprise_benchmark_1000.py?raw";
import ecommerceBanking2kCode from "../../backend/tests/fixtures/1_ecommerce_banking_2000.py?raw";
import cloudMicroservice3kCode from "../../backend/tests/fixtures/2_cloud_microservice_3000.py?raw";
import devopsPortal4kCode from "../../backend/tests/fixtures/3_devops_admin_portal_4000.py?raw";
import fintechPricing5kCode from "../../backend/tests/fixtures/4_fintech_pricing_engine_5000.py?raw";
import authGateway6kCode from "../../backend/tests/fixtures/5_auth_session_gateway_6000.py?raw";

export const CODE_SAMPLES = [
  {
    id: "sqli-eval-secret",
    label: "SQL Injection + eval() + Hardcoded Secret",
    filename: "auth_service.py",
    code: `# PatchGuard AI Demo — Vulnerable Service Module
API_KEY = "sk-live-9876543210-secret"

def get_user_by_name(cursor, username):
    # Vulnerable: direct string concatenation in SQL query
    cursor.execute("SELECT id, username, role FROM users WHERE username = '" + username + "'")
    return cursor.fetchone()

def evaluate_discount(raw_expr):
    # Vulnerable: arbitrary code execution via eval()
    return eval(raw_expr)
`,
  },
  {
    id: "sqli-fstring-percent",
    label: "SQL Injection (f-string & % formatting)",
    filename: "inventory_repo.py",
    code: `# Inventory Repository — Multiple SQLi Patterns
DB_PASSWORD = "super_secret_db_password"

def remove_item(cursor, item_id):
    # Vulnerable f-string SQL query
    cursor.execute(f"DELETE FROM inventory WHERE id = {item_id}")

def find_item_by_sku(cursor, sku):
    # Vulnerable %-formatted SQL query
    cursor.execute("SELECT * FROM inventory WHERE sku = '%s'" % sku)
    return cursor.fetchall()
`,
  },
  {
    id: "cmd-crypto-sqli",
    label: "Command Injection + Weak Hashing + SQLi",
    filename: "ops_runner.py",
    code: `import hashlib
import os
import subprocess

def ping_host(host):
    # Vulnerable: OS command injection via shell=True
    return subprocess.run(f"ping -c 1 {host}", shell=True, check=False)

def run_cleanup(target_dir):
    # Vulnerable: OS command injection via os.system
    os.system(f"ls {target_dir}")

def hash_password(raw_password):
    # Vulnerable: weak MD5 hash algorithm (CWE-327)
    return hashlib.md5(raw_password.encode()).hexdigest()

def lookup_audit(cursor, actor):
    # Vulnerable: SQL injection via string concatenation (CWE-89)
    cursor.execute("SELECT * FROM audit_log WHERE actor = '" + actor + "'")
    return cursor.fetchall()
`,
  },
  {
    id: "enterprise-benchmark-1000",
    label: "Enterprise Benchmark (~1,000 Lines)",
    filename: "enterprise_benchmark_1000.py",
    code: enterpriseBenchmarkCode,
  },
  {
    id: "benchmark-2000-ecommerce",
    label: "1. E-Commerce & Banking (~2,000 Lines)",
    filename: "1_ecommerce_banking_2000.py",
    code: ecommerceBanking2kCode,
  },
  {
    id: "benchmark-3000-cloud",
    label: "2. Cloud Microservice (~3,000 Lines)",
    filename: "2_cloud_microservice_3000.py",
    code: cloudMicroservice3kCode,
  },
  {
    id: "benchmark-4000-devops",
    label: "3. DevOps Admin Portal (~4,000 Lines)",
    filename: "3_devops_admin_portal_4000.py",
    code: devopsPortal4kCode,
  },
  {
    id: "benchmark-5000-fintech",
    label: "4. FinTech Pricing Engine (~5,000 Lines)",
    filename: "4_fintech_pricing_engine_5000.py",
    code: fintechPricing5kCode,
  },
  {
    id: "benchmark-6000-auth",
    label: "5. Auth Session Gateway (~6,000 Lines)",
    filename: "5_auth_session_gateway_6000.py",
    code: authGateway6kCode,
  },
  {
    id: "clean-module",
    label: "Clean Safe Python Module",
    filename: "safe_math.py",
    code: `import os

SERVICE_NAME = os.environ.get("SERVICE_NAME", "patchguard-demo")

def compute_total(items):
    """Safely compute order total."""
    return sum(item["price"] * item["qty"] for item in items)
`,
  },
];

