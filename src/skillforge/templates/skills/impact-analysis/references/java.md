# Java / Kotlin / Spring tracing

## Precise dependents
1. **Compiled bytecode (most accurate).** Build once (`mvn -q -DskipTests compile` or `./gradlew classes`), then:
   ```
   python3 <skill>/scripts/depgraph.py java --root . --target <fqn or SimpleName> --depth 4
   ```
   It finds `target/classes` and `build/classes/*/main` in every module and runs `jdeps -verbose:class` (ships with the JDK). Without compiled classes it falls back to source imports + same-package references (less exact; say so in the report).
2. **Raw jdeps** for a module or JAR: `jdeps -verbose:class -e '<package-regex>' target/classes`
3. **Library/module level:** `mvn dependency:tree -Dincludes=<groupId>` or `./gradlew dependencies --configuration runtimeClasspath`; in multi-module builds check which modules declare the changed module as a dependency.
4. **Method-level callers:** depgraph is class-level. For a single method, `rg -n "\.methodName\("` within the depth-1 classes, or ask the developer to paste IntelliJ *Call Hierarchy* output.

## Spring and framework links jdeps can miss
- Interface → implementations: `rg -n "implements .*<Interface>"`; callers usually depend on the interface, so trace the interface too.
- Beans by name / qualifiers: `rg -n "@Qualifier\(\"|getBean\(|@Resource\(name"`
- Config properties: `rg -n "@Value\(\"\\$\{|@ConfigurationProperties"` and the keys in `application*.yml|properties`
- REST endpoints: `rg -n "@(Get|Post|Put|Delete|Patch|Request)Mapping"` — changed signatures affect external clients
- JPA: `@Entity`, `@Table(name=`, `@Query(` — schema changes reach native queries and reports
- Events/messaging: `@KafkaListener|@JmsListener|@RabbitListener|ApplicationEventPublisher`
- AOP / reflection: `@Aspect`, `Class.forName`, `Method.invoke` — list as "not traceable"
- Legacy: `web.xml`, `applicationContext*.xml`, `struts*.xml`, JSPs using the class or bean id
