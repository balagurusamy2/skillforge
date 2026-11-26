#!/bin/bash
# Scenario tests for changes.py: signature / body / removed / new / field-only changes.
S="$(cd "$(dirname "$0")/.." && pwd)/src/skillforge/templates/skills/impact-analysis/scripts"
R="${TMPDIR:-/tmp}/skillforge-gc"; rm -rf $R; mkdir -p $R; cd $R; git init -q; git config user.email t@t; git config user.name t
J=src/main/java/com/acme
mkdir -p $J/order $J/api $J/report $J/audit src/test/java/com/acme/order web/src/app/core web/src/app/login src/app

cat > $J/order/OrderService.java <<'EOF'
package com.acme.order;
public class OrderService {
  public static final int MAX = 10;

  public double total(double base) {
    return base * 1.18;
  }

  public String status() {
    return "OPEN";
  }
}
EOF
cat > $J/api/OrderController.java <<'EOF'
package com.acme.api;
import com.acme.order.OrderService;
public class OrderController {
  OrderService os = new OrderService();
  double get() { return os.total(100); }
}
EOF
cat > $J/api/OrderFacade.java <<'EOF'
package com.acme.api;
public class OrderFacade { OrderController c = new OrderController(); }
EOF
cat > $J/report/ReportService.java <<'EOF'
package com.acme.report;
import com.acme.order.OrderService;
public class ReportService { String s(OrderService o) { return o.status(); } }
EOF
cat > $J/audit/AuditService.java <<'EOF'
package com.acme.audit;
import com.acme.order.OrderService;
public class AuditService { void log(OrderService o) { System.out.println(o); } }
EOF
cat > src/test/java/com/acme/order/OrderServiceTest.java <<'EOF'
package com.acme.order;
public class OrderServiceTest { void t() { new OrderService().total(1); } }
EOF
cat > web/src/app/core/auth.service.ts <<'EOF'
export class AuthService {
  login(user: string): boolean {
    return !!user;
  }

  logout(): void {
  }
}
EOF
cat > web/src/app/login/login.component.ts <<'EOF'
import { AuthService } from '../core/auth.service';
export class LoginComponent { constructor(private a: AuthService) {} go() { this.a.login('x'); } }
EOF
cat > web/src/app/core/menu.ts <<'EOF'
import { AuthService } from './auth.service';
export class Menu { constructor(private a: AuthService) {} out() { this.a.logout(); } }
EOF
touch src/app/__init__.py
printf 'RATE = 0.18\n\ndef tax(x):\n    return x * RATE\n\ndef label():\n    return "GST"\n' > src/app/tax.py
printf 'from app.tax import tax\n\ndef total(x):\n    return x + tax(x)\n' > src/app/invoice.py
printf 'from app import tax\n\ndef hdr():\n    return tax.label()\n' > src/app/header.py
git add -A; git commit -qm base

run() { echo; echo "######## $1"; python3 $S/changes.py --depth 3 | grep -vE "^Scope|^$"; git checkout -q -- . ; git clean -qfd; }

sed -i 's/return base \* 1.18;/return Math.round(base * 1.18);/' $J/order/OrderService.java
run "A) Java BODY change in total()"

sed -i 's/public double total(double base)/public double total(double base, String region)/' $J/order/OrderService.java
run "B) Java SIGNATURE change in total()"

python3 - <<'EOF'
import re,pathlib
p=pathlib.Path("src/main/java/com/acme/order/OrderService.java")
p.write_text(re.sub(r"\n  public String status\(\) \{\n    return \"OPEN\";\n  \}\n", "\n", p.read_text()))
EOF
run "C) Java REMOVED status()"

sed -i 's/^}$/\n  public int count() {\n    return 0;\n  }\n}/' $J/order/OrderService.java
run "D) Java NEW method only"

sed -i 's/MAX = 10/MAX = 20/' $J/order/OrderService.java
run "E) Java FIELD/constant change only (fallback)"

sed -i 's/return x \* RATE/return round(x * RATE, 2)/' src/app/tax.py
run "F) Python BODY change in tax()"

sed -i 's/login(user: string): boolean/login(user: string, otp: string): boolean/' web/src/app/core/auth.service.ts
run "G) TS SIGNATURE change in login()"
