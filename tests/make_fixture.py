"""Build a mixed Java/Python/Angular fixture repo with git history for testing impact-analysis."""
import subprocess
import sys
from pathlib import Path

root = Path(sys.argv[1])
F = {
    # ---- Java (Maven, Spring-ish)
    "pom.xml": "<project><dependencies><dependency>spring-boot-starter</dependency></dependencies></project>",
    "src/main/java/com/acme/parts/PartService.java": """package com.acme.parts;
public class PartService { public double calculateCost(Part p){ return p.base * TaxUtil.RATE; } }""",
    "src/main/java/com/acme/parts/Part.java": "package com.acme.parts;\npublic class Part { public double base; }",
    "src/main/java/com/acme/parts/TaxUtil.java": "package com.acme.parts;\npublic class TaxUtil { public static final double RATE = 1.18; }",
    "src/main/java/com/acme/order/OrderService.java": """package com.acme.order;
import com.acme.parts.PartService;
import com.acme.parts.Part;
public class OrderService { private final PartService ps = new PartService();
  public double total(Part p){ return ps.calculateCost(p); } }""",
    "src/main/java/com/acme/api/OrderController.java": """package com.acme.api;
import com.acme.order.OrderService;
public class OrderController { OrderService os = new OrderService(); }""",
    "src/main/java/com/acme/report/Unrelated.java": "package com.acme.report;\npublic class Unrelated {}",
    "src/test/java/com/acme/order/OrderServiceTest.java": """package com.acme.order;
public class OrderServiceTest { OrderService s = new OrderService(); }""",
    # ---- Python
    "pyproject.toml": '[project]\nname="svc"\ndependencies=["fastapi"]\n',
    "src/app/__init__.py": "",
    "src/app/billing/__init__.py": "",
    "src/app/billing/tax.py": "RATE = 0.18\ndef tax(x): return x * RATE\n",
    "src/app/billing/invoice.py": "from .tax import tax\ndef total(x): return x + tax(x)\n",
    "src/app/api/__init__.py": "",
    "src/app/api/routes.py": "from app.billing import invoice\n",
    "src/app/other.py": "import json\n",
    "tests/test_invoice.py": "from app.billing.invoice import total\n",
    # ---- Angular
    "package.json": '{"dependencies":{"@angular/core":"^18.0.0"}}',
    "angular.json": "{}",
    "tsconfig.json": '{ // comment\n "compilerOptions": { "baseUrl": "./", "paths": { "@core/*": ["web/src/app/core/*"] }, } }',
    "web/src/app/core/auth.service.ts": "export class AuthService { token = ''; }",
    "web/src/app/core/index.ts": "export * from './auth.service';",
    "web/src/app/login/login.component.ts": """import { Component } from '@angular/core';
import { AuthService } from '@core/auth.service';
@Component({ selector: 'app-login', templateUrl: './login.component.html' })
export class LoginComponent { constructor(private a: AuthService) {} }""",
    "web/src/app/login/login.component.html": "<form></form>",
    "web/src/app/shell/shell.component.ts": """import { Component } from '@angular/core';
@Component({ selector: 'app-shell', template: `<header></header><app-login></app-login>` })
export class ShellComponent {}""",
    "web/src/app/home/home.component.ts": """import { Component } from '@angular/core';
@Component({ selector: 'app-home', templateUrl: './home.component.html' })
export class HomeComponent {}""",
    "web/src/app/home/home.component.html": "<app-shell></app-shell>",
    "web/src/app/core/auth.service.spec.ts": "import { AuthService } from './auth.service';",
}
for rel, txt in F.items():
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(txt)

g = lambda *a: subprocess.run(["git", "-C", str(root), *a], check=True, capture_output=True)  # noqa: E731
g("init", "-q"); g("config", "user.email", "t@t"); g("config", "user.name", "t")
g("add", "-A"); g("commit", "-qm", "init")
# history: PartService usually changes with OrderService and a SQL file
for i in range(3):
    (root / "db/parts.sql").parent.mkdir(exist_ok=True)
    (root / "db/parts.sql").write_text(f"-- v{i}\nSELECT cost FROM parts;")
    for rel in ["src/main/java/com/acme/parts/PartService.java", "src/main/java/com/acme/order/OrderService.java"]:
        (root / rel).write_text((root / rel).read_text() + f"\n// change {i}")
    g("add", "-A"); g("commit", "-qm", f"change {i}")
print("fixture ready")
