"""Fixture for architecture-fit: layered Java (order, billing, parts) with one upward layer dependency
and an order <-> billing cycle; Python app with api/services/repositories and one violation; Angular
features with a cross-feature import."""
import subprocess
import sys
from pathlib import Path

root = Path(sys.argv[1])
J = "src/main/java/com/acme"
F = {
    "pom.xml": "<project><artifactId>shop</artifactId><dependencies>spring-boot</dependencies></project>",
    "Dockerfile": "FROM eclipse-temurin:21",
    "src/main/resources/application.yml": "spring:\n  datasource:\n    url: jdbc:postgresql://db/shop\n  kafka:\n    bootstrap-servers: k:9092\n",
    f"{J}/order/web/OrderController.java": "package com.acme.order.web;\nimport com.acme.order.service.OrderService;\npublic class OrderController { OrderService s; }",
    f"{J}/order/service/OrderService.java": "package com.acme.order.service;\nimport com.acme.order.repository.OrderRepository;\nimport com.acme.billing.service.InvoiceService;\npublic class OrderService { OrderRepository r; InvoiceService i; }",
    # violation: repository depends upward on web
    f"{J}/order/repository/OrderRepository.java": "package com.acme.order.repository;\nimport com.acme.order.web.OrderController;\nimport com.acme.order.domain.Order;\npublic class OrderRepository { OrderController bad; Order o; }",
    f"{J}/order/domain/Order.java": "package com.acme.order.domain;\npublic class Order {}",
    f"{J}/billing/service/InvoiceService.java": "package com.acme.billing.service;\nimport com.acme.order.domain.Order;\npublic class InvoiceService { Order o; }",
    f"{J}/billing/web/InvoiceController.java": "package com.acme.billing.web;\nimport com.acme.billing.service.InvoiceService;\npublic class InvoiceController { InvoiceService s; }",
    f"{J}/parts/service/PartService.java": "package com.acme.parts.service;\nimport com.acme.order.service.OrderService;\npublic class PartService { OrderService o; org.springframework.web.client.RestClient c; }",
    f"{J}/parts/repository/PartRepository.java": "package com.acme.parts.repository;\npublic class PartRepository {}",
    "docs/adr/0001-use-postgres.md": "# ADR-0001: Use PostgreSQL\n",
    # python
    "py/pyproject.toml": "[project]\nname='svc'\n",
    "py/app/__init__.py": "", "py/app/api/__init__.py": "", "py/app/services/__init__.py": "",
    "py/app/repositories/__init__.py": "", "py/app/models/__init__.py": "",
    "py/app/api/orders.py": "from app.services import orders\n",
    "py/app/services/orders.py": "from app.repositories import orders\nfrom app.models import order\n",
    "py/app/repositories/orders.py": "from app.models import order\nfrom app.api import orders as bad\n",
    "py/app/models/order.py": "X = 1\n",
    # angular
    "web/angular.json": "{}",
    "web/src/app/features/orders/orders.component.ts": "import { InvoiceList } from '../billing/invoice-list';\nexport class OrdersComponent {}",
    "web/src/app/features/billing/invoice-list.ts": "import { Money } from '../../shared/money';\nexport class InvoiceList {}",
    "web/src/app/shared/money.ts": "export class Money {}",
    "web/src/app/core/auth.ts": "export class Auth {}",
}
for rel, txt in F.items():
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(txt)
g = lambda *a: subprocess.run(["git", "-C", str(root), *a], check=True, capture_output=True)  # noqa: E731
g("init", "-q", "-b", "main"); g("config", "user.email", "t@t"); g("config", "user.name", "t")
g("add", "-A"); g("commit", "-qm", "base")
print("arch fixture ready")
