# ADR 1: Ein Pod pro Kompilierlauf auf Kubernetes

Status: vorgeschlagen (12.12.2026). Der Code beginnt, sobald die [offenen Fragen](#offene-fragen)
geklärt sind.

Auf Kubernetes kann der Kompilierdienst jeden TeX-Lauf in einem eigenen, kurzlebigen Pod ausführen,
und dieser Pod ist die Sandbox. Das kommt als dritter Sandbox-Modus, `COMPILER_SANDBOX=k8s`, neben
`bwrap` und `none`. Er braucht keine Änderung an den Knoten, und die Build-Pods erfüllen den
Pod-Security-Standard `restricted`. Voraussetzung ist ein schlankeres TeX-Image: Jeder Knoten, auf
dem Builds laufen, muss das Image vorhalten.

## Kontext

Der Kompilierdienst ([Kompilierdienst](../compile)) isoliert jeden Lauf mit bubblewrap. bwrap
braucht unprivilegierte User-Namespaces, daher läuft der Compiler-Pod mit `Unconfined`-seccomp und
auf Ubuntu-≥-23.10-Knoten (`kernel.apparmor_restrict_unprivileged_userns=1`) mit dem
AppArmor-Profil `infra/apparmor/sqa-compiler`, das root auf jedem Knoten laden muss. Kubernetes
kann ein solches Profil referenzieren, aber nie installieren.

Die erste Cluster-Bereitstellung (cluster6, gemessen am 12.12.2026) schließt beides aus:

| Randbedingung | Quelle |
|---|---|
| Keine Änderung an den Knoten: kein AppArmor-Profil, keine gVisor-/Kata-RuntimeClass | der Betreiber, ausdrücklich |
| 5,3–8,6 GB freier Plattenplatz pro Knoten | gemessen mit einem hostPath-Pod pro Knoten |
| Das jetzige Image ist TeX Live full: 2,61 GiB komprimiert, ~9 GB entpackt | Registry-Manifeste |
| Kubernetes 1.36, NGINX Gateway Fabric, eine ReadWriteOnce-StorageClass, keine RuntimeClass, Namespaces unter Default-deny-NetworkPolicies | der Cluster |

Deshalb läuft die Bereitstellung mit `compiler.enabled: false`, und Kompilieren antwortet „auf
diesem Server nicht verfügbar“. `COMPILER_SANDBOX=none` ist kein Ausweg: Jedes Dokument kann dann
die Dateien des Containers und das warme Verzeichnis jedes anderen Projekts lesen, was für eine
Instanz mit Freigabelinks und externen Agent-Tokens nicht hinnehmbar ist.

## Entscheidung

### Wo es ansetzt

`sandbox.py` ist eine schmale Naht. `jobs.py` ruft `Sandbox.run(workdir, cmd, limits, max_output)`
auf und liest dann, was der Lauf im Projektverzeichnis hinterlassen hat (`_collect`). Modus `k8s`
hält diesen Vertrag: `run()` führt den Befehl in einem Build-Pod aus und kehrt zurück, sobald die
Ergebnisse des Laufs wieder in `workdir` liegen, als wäre er lokal gelaufen. `jobs.py`,
`workspace.py`, `outputs.py`, die HTTP-API zum Backend und die warmen Verzeichnisse bleiben, wie sie
sind.

Die warmen Verzeichnisse bleiben im Dienst-Pod, und nur **ein** Projektverzeichnis geht in einen
Build-Pod. Ein Dokument sieht daher seine eigenen Dateien und sonst nichts. Der warme Cache behält
seinen Nutzen (Aux-Dateien, das `TEXMFVAR` pro Projekt), ohne eine zwischen Projekten geteilte
Angriffsfläche zu sein.

### Ein Lauf, Schritt für Schritt

1. `run()` packt das Projektverzeichnis (`work/` samt `sqa-out/`) und das Home des Projekts (das
   `TEXMFVAR` daneben, siehe `project_home`) in ein Eingabe-Tar und erzeugt eine zufällige Build-ID
   und zwei Einmal-Tokens: eines zum Abholen der Eingabe (in der Umgebung des Pods) und eines zum
   Abliefern des Ergebnisses (wird mit der Eingabe übergeben, nie in der Umgebung).
2. Er legt den Build-Pod über die Kubernetes-API an (`urllib` aus der Standardbibliothek, Token und
   CA des ServiceAccounts unter `/var/run/secrets/kubernetes.io/serviceaccount/`). Der Pod startet
   dasselbe Image mit `python3 -m sqa_compiler.runner`.
3. Der Runner holt `GET http://<IP des Dienst-Pods>:8061/internal/builds/<id>/input` mit dem
   Eingabe-Token. Die Antwort enthält das Eingabe-Tar und das Ausgabe-Token. Der Runner entpackt nach
   `/work` und in sein Home und startet den Befehl mit demselben `prlimit`-Präfix und nur den
   Variablen aus `tex_env`, wie heute.
4. Wenn der Befehl endet, liefert der Runner die Dateien, die der Lauf angelegt oder geändert hat
   (`POST …/internal/builds/<id>/output`, Ausgabe-Token; Exit-Code, Dauer und das Ende der Ausgabe
   in der Anfrage).
5. Der Dienst schreibt diese Dateien ins warme Verzeichnis und **versieht sie mit seiner eigenen
   Uhrzeit**. `_collect` entscheidet über die Änderungszeit gegen die Uhr des Dienstes, welche
   Ausgaben frisch sind, und darüber darf nicht die Uhr eines anderen Knotens entscheiden. Dann
   löscht er den Pod und gibt ein `RunResult` zurück.

Der Dienst lässt den Build-Pod **seine eigene Pod-IP** zurückrufen (Downward API `status.podIP`),
nicht den Service: Bei `replicas > 1` könnte der Service einen Build zu einer Replik leiten, die sein
warmes Verzeichnis nicht hat. Mit der Pod-IP braucht ein Build-Pod außerdem kein DNS.

### Der Build-Pod

```yaml
restartPolicy: Never
automountServiceAccountToken: false
enableServiceLinks: false               # keine Adressen anderer Services in der Umgebung
activeDeadlineSeconds: <COMPILER_MAX_TIMEOUT + 30>
securityContext:
  runAsNonRoot: true
  runAsUser: 10002
  runAsGroup: 10002
  fsGroup: 10002
  seccompProfile: {type: RuntimeDefault}
containers:
  - name: tex
    securityContext:
      allowPrivilegeEscalation: false
      readOnlyRootFilesystem: true
      capabilities: {drop: [ALL]}
    resources:
      requests: {cpu: 500m, memory: 512Mi, ephemeral-storage: 1Gi}
      limits:   {memory: <COMPILER_MEM_MB>Mi, ephemeral-storage: <Grenze für work>}
    volumeMounts: [/work, /tmp]          # emptyDir, mit sizeLimit
```

Labels `app.kubernetes.io/component: compiler-build`, der Release-Name und die Build-ID. Die
bestehenden Grenzen bilden sich auf den Pod ab statt auf neue Schalter: `mem_mb` → das
Speicherlimit, `max_timeout` → `activeDeadlineSeconds` (der eigene Zeitablauf des Dienstes bleibt),
`cpu_seconds`, `fsize_mb` und `nproc` → das unveränderte `prlimit`-Präfix, `max_parallel` → die
Semaphore des Dienstes, sodass der Cluster nie mehr Build-Pods pro Replik sieht.

### Isolation und Richtlinien

- **RBAC.** Der Dienst bekommt einen ServiceAccount und eine **Role** im Namespace, nie eine
  ClusterRole: `pods` create, get, list, watch, delete; `pods/log` get (Diagnose, wenn ein Pod nie
  zurückliefert). Keine Secrets, keine ConfigMaps, kein exec.
- **Build-Pods: kein Netz außer dem Rückruf.** Kein Ingress. Egress nur zum internen Port `8061`
  der Dienst-Pods. Kein DNS, kein API-Server, keine App, kein Internet.
- **Dienst-Pod.** Ingress von App- und Worker-Pods auf `8060` (wie heute) und von Build-Pods auf
  `8061`, den kein Service veröffentlicht. Egress nur zum API-Server; dessen Adressen sind
  clusterabhängig, daher nimmt das Chart sie als Wert (`compiler.k8s.apiServerCIDRs`).
- **Tokens.** Ein Dokument kann die Startumgebung des Pods über `io.open` von LuaTeX lesen
  (`/proc/1/environ`), aber das Eingabe-Token darin ist verbraucht, bevor TeX startet. Das
  Ausgabe-Token liegt nur im Speicher des Runners, und der Runner markiert sich vor dem Start von TeX
  als nicht dumpbar (`prctl(PR_SET_DUMPABLE, 0)`): Seine `/proc`-Einträge gehören dann root, sodass
  TeX, obwohl derselbe Benutzer, sie weder lesen noch sich an den Runner hängen kann, unabhängig von
  der Yama-Einstellung des Knotens. Beide Tokens gelten für ihren einen Build und eine Verwendung:
  Selbst ein abgeflossenes Ausgabe-Token könnte nur Unsinn als Ergebnis genau dieses Builds
  abliefern.
- **lualatex** ist im Modus `k8s` erlaubt. Im Modus `none` ist es nur aus, weil LuaTeX dort absolute
  Pfade lesen kann; in einem frischen Pod gibt es nichts zu lesen.
- **Aufräumen.** Der Dienst löscht jeden Pod, wenn er fertig ist. Beim Start löscht er jeden Pod mit
  dem `compiler-build`-Label seines Releases. `activeDeadlineSeconds` beendet einen Pod, dessen
  Dienst gestorben ist.

### Fail closed

`probe("k8s")` prüft beim Start, dass die API antwortet, dass der ServiceAccount Pods anlegen und
löschen darf (`SelfSubjectAccessReview`) und dass Pod-IP und Build-Image bekannt sind. Schlägt eine
Prüfung fehl, ist der Modus `unavailable`, `GET /health` antwortet 503, und jedes Kompilieren wird
mit dem Grund abgelehnt. Es gibt nie einen Rückfall darauf, TeX im Dienst-Pod auszuführen. Ein Pod,
der nicht eingeplant wird, nicht rechtzeitig zurückliefert oder verdrängt wird (etwa weil sein
emptyDir über der Grenze liegt), ergibt ein Ergebnis `timed_out` oder `error`. `GET /health` meldet
`"sandbox": "k8s"`.

### Das Image

TeX Live **medium** (`texlive/texlive:latest-medium`, 0,87 GiB komprimiert statt 2,61 GiB), per
Digest fixiert. Darauf kommen die Pakete, die echte Paper brauchen, als kurze, geprüfte Liste
(`tlmgr install`), dazu, was das Image heute ergänzt: das gepatchte `texcount` mit seiner
Build-Prüfung, das vorbefüllte `TEXMFVAR` und das Entfernen der AGPL-Teile mit seiner Prüfung
([Lizenzen](../licensing)). Die Liste wird vor dem Wechsel geprüft: Jedes Beispiel- und Demo-Projekt
sowie die üblichen Klassen und Pakete (`acmart`, `IEEEtran`, `llncs`, `elsarticle`, `biblatex` mit
`biber`, `pgfplots`, `siunitx`, `cleveref`, `microtype`) müssen kompilieren und denselben PDF-Text
ergeben wie mit dem vollen Image. Ein fehlendes Paket ist ein fehlgeschlagener Build mit klarem Log,
kein stiller Unterschied.

### Das Chart

- `compiler.sandbox: k8s`.
- `compiler.k8s.{buildResources, workSizeLimit, nodeSelector, tolerations, apiServerCIDRs}`.
- ServiceAccount, Role und RoleBinding sowie die zwei NetworkPolicies, nur in diesem Modus gerendert.
- Im Modus `k8s` verliert der Dienst-Pod die Einstellungen, die nur bwrap braucht
  (`Unconfined`-seccomp, AppArmor-Profil, `procMount`, `hostUsers`), und bekommt `RuntimeDefault`.
  Damit erfüllt er mindestens `baseline`.

## Folgen

| | `bwrap` (heute) | `none` | `k8s` |
|---|---|---|---|
| Änderung an den Knoten nötig | AppArmor-Profil auf Ubuntu ≥ 23.10 | nein | **nein** |
| Ein Dokument liest ein anderes Projekt | verhindert | **möglich** | verhindert |
| Ein Dokument liest die Dateien des Containers | verhindert | möglich | dort gibt es nichts zu lesen |
| Pod-Security-Stufe | privileged (`Unconfined`-seccomp) | baseline | **restricted** (Build-Pods), baseline (Dienst) |
| Anlauf pro Lauf | ~0 | ~0 | ein zusätzliches Anlegen und Einplanen eines Pods pro Lauf (geschätzt 1–3 s mit gecachtem Image, noch zu messen) |
| Knoten, die das TeX-Image vorhalten | einer | einer | **jeder Knoten, der baut** (daher das schlanke Image) |
| Neue bewegliche Teile | — | — | API-Zugriff, RBAC, Pod-Lebenszyklus, ein zweiter Port |

- Pods pro Kompilieren: einer für `latexmk`, einer mehr, wenn der erzwungene Neulauf greift. Eine
  Wortzählung und ein Positions-Build brauchen je einen. Automatische Builds beim Tippen (höchstens
  alle 30 s pro Projekt) bestimmen die Rate.
- Die Eingabe wandert bei jedem Lauf: das Projekt (bis `COMPILE_MAX_PROJECT_MB`, 200 MB) plus
  Aux-Dateien und Home, innerhalb des Clusternetzes.
- `bwrap` bleibt der Modus für Docker Compose und für Cluster, deren Knoten das Profil haben.

## Alternativen

- **Das AppArmor-Profil auf jedem Knoten** (zwei Befehle pro Knoten oder ein privilegiertes
  DaemonSet, das Neustarts übersteht). Die kleinste Änderung und das, wofür der Dienst gebaut ist,
  aber eine Änderung an den Knoten, und für den Plattenplatz tut es nichts.
- **gVisor oder Kata über eine RuntimeClass**, mit `sandbox: none` darin. Starke Isolation und keine
  Änderung an der App, aber es gibt keine RuntimeClass, und sie auf jedem Knoten zu installieren ist
  eine größere Knotenänderung als das Profil.
- **Kubernetes-User-Namespaces** (`hostUsers: false`). Der verschachtelte Namespace von bwrap wird
  nur möglich, wenn der Container `CAP_SYS_ADMIN` in seinem eigenen Namespace behält, was das Chart
  entzieht. Das hieße eine Chart-Änderung plus ein ungetestetes Zusammenspiel mit dem Kernel, für
  schwächere Isolation als ein Pod pro Lauf.
- **`COMPILER_SANDBOX=none`.** Braucht nichts und gibt die Isolation zwischen Projekten auf (siehe
  Kontext).
- **Der Build-Pod hängt das Projekt-Volume ein.** Das Daten-Volume ist ReadWriteOnce: Jeder Build-Pod
  müsste auf den Knoten des App-Pods gebunden werden und sähe das ganze Datenverzeichnis.
- **Exec-Streaming** (Tar über die exec-API, wie `kubectl cp`). Gar kein Netzpfad, aber die exec-API
  braucht einen WebSocket- oder SPDY-Client, und der Dienst kommt mit der Standardbibliothek aus.
  Neu bewerten, falls der Dienst je eine Abhängigkeit bekommt.
- **Ein langlebiger Pod pro Projekt.** Schneller, aber untätige Pods für jedes aktive Projekt, und
  ein Dokument könnte dem nächsten Lauf desselben Projekts etwas hinterlassen.
- **Job-Objekte statt nackter Pods.** Der TTL-Controller würde sie einsammeln, aber der Dienst löscht
  seine Pods ohnehin selbst, und ein Job schiebt einen Controller zwischen den Dienst und den Status
  des Pods.

## Offene Fragen

1. **Helm-Standard:** bei `bwrap` bleiben und `k8s` zuschaltbar machen, oder `k8s` zum Standard des
   Charts machen, da es auf jedem Cluster ohne Knotenänderung funktioniert?
2. **Ein Image oder zwei:** das medium-Image für jeden Modus (auch Compose und Entwicklung, eine Sache
   zu testen), oder full für `bwrap` und medium für `k8s` (zwei Images zu bauen und abzugleichen)?
3. **Latenz:** Falls der gemessene Anlauf pro Lauf für automatische Builds zu langsam ist, einen
   kleinen Vorrat vorab angelegter Pods halten, die je auf genau einen Build warten. Das ist dieselbe
   Isolation, nur mit dem Anlauf im Voraus bezahlt. Jetzt bauen oder erst, wenn die Messung es
   verlangt?

## Reihenfolge und Prüfungen

1. **Spike:** Anlegen des Pods → Start des Runners → Ergebnis auf cluster6 mit dem medium-Image
   messen. Das entscheidet Frage 3.
2. **Das schlanke Image**, geprüft wie oben. Es ist allein auslieferbar und ermöglicht
   `compiler.enabled: true` auf jedem Cluster mit genug Platz.
3. **Modus `k8s`:** `sandbox.py`, der interne Port und seine Routen, `sqa_compiler/runner.py`.
   Prüfungen, benannt wie im Repository üblich:
   - der Dienst lehnt das Kompilieren ab, wenn er keine Pods anlegen darf;
   - das Manifest eines Build-Pods trägt jedes Sicherheitsfeld von oben;
   - ein Token wirkt einmal und nur für seinen Build, und das Ausgabe-Token erscheint nie in der
     Pod-Spezifikation;
   - Ausgabedateien tragen die Uhrzeit des Dienstes;
   - ein Pod, der nicht zurückliefert, wird zu `timed_out` und gelöscht;
   - der Rückruf geht an die Pod-IP, nicht an den Service.
4. **Das Chart**, wobei `scripts/check-chart.sh` prüft, dass Role, Richtlinien und die
   restricted-Felder der Build-Pods gerendert werden und die nur für bwrap nötigen Einstellungen in
   diesem Modus fehlen.
5. **Doku** in beiden Sprachen ([Kompilierdienst](../compile), [Bereitstellung](../deployment));
   dieses ADR wird *angenommen*.
6. **Auf cluster6** (Bereitstellungsseite): `compiler.enabled: true`, `sandbox: k8s`, danach den
   Plattenplatz der Knoten erneut prüfen.
