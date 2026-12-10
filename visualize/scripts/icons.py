"""icons.py — find and place icons: bundled Excalidraw library items + brand logos.

Search here instead of reading the .excalidrawlib files (they are large):

    python3 icons.py kafka "load balancer" postgres   # best refs per query, one line each
    python3 icons.py --kinds                          # generic kind -> ref table
    python3 icons.py --list aws                       # item names in one library
    python3 icons.py --sheet aws out.excalidraw       # contact sheet (alias | kinds | logo)

A ref is "alias:Item Name" (case-insensitive), "logo:<slug>", or a bare KIND name
("db"). Add "+label" to keep the item's own built-in text ("sw:DNS+label").

    import sys; sys.path.insert(0, "<skill>/scripts")
    from excal import Doc
    from icons import KIND, draw, find, exists
    d = Doc()
    b = draw(d, KIND["lb"], 100, 100, size=48)        # -> excal.Box (tight bounds)
    draw(d, "logo:apachekafka", 200, 100)             # brand-colored SVG logo
    d.text(b.cx, b.bottom + 8, "ALB", size=16, align="center")

Aliases: it, sd (system design), aws, gcp, azure, k8s, sw (software logos), data
(data platform), net (network), c4, people (people & security), pose (stick
figures), logo (references/logos/*.svg).  Stdlib only.
"""
from __future__ import annotations

import base64
import copy
import hashlib
import json
import math
import random
import re
import string
import sys
import time
from difflib import SequenceMatcher
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import excal  # noqa: E402
from excal import Box, Doc  # noqa: E402

REFS = Path(__file__).resolve().parent.parent / "references"
LIB_DIR = REFS / "libraries"
LOGO_DIR = REFS / "logos"

# alias -> library file. Order = tie-break priority in find() (generic outline sets first).
LIBS = {
    "it": "it-icons.excalidrawlib",
    "sd": "system-design.excalidrawlib",
    "sw": "software-logos.excalidrawlib",
    "data": "data-platform.excalidrawlib",
    "people": "people-security.excalidrawlib",
    "net": "network.excalidrawlib",
    "aws": "aws.excalidrawlib",
    "gcp": "gcp.excalidrawlib",
    "azure": "azure.excalidrawlib",
    "k8s": "kubernetes.excalidrawlib",
    "c4": "c4.excalidrawlib",
    "pose": "people-poses.excalidrawlib",
}
_PRIO = {a: i for i, a in enumerate(["it", "sd", "logo", "sw", "data", "people", "net",
                                     "aws", "gcp", "azure", "k8s", "c4", "pose"])}

# Generic system-design kind -> best ref, picked by eye from 48px contact sheets
# (`--sheet kinds`). Agent code relies on these keys; add, don't rename.
KIND: dict[str, str] = {
    # people & clients
    "user": "it:User",
    "users": "people:users",
    "person": "pose:Standing Right",
    "attacker": "people:hacker",
    "client": "it:Host",
    "desktop": "it:Host",
    "laptop": "people:laptop",
    "browser": "people:web-app",
    "webapp": "sd:Web Application",
    "mobile": "it:Device",
    "terminal": "people:terminal",
    "device": "sw:Chip",
    "iot": "sw:Chip",
    # compute
    "service": "it:Settings",
    "server": "net:Server",
    "api": "sw:Code",
    "gateway": "gcp:API Gateway",
    "lb": "sw:Load balancer",
    "worker": "aws:Instances",
    "cron": "it:Timer",
    "scheduler": "it:Timer",
    "function": "aws:Lambda",
    "lambda": "aws:Lambda",
    "container": "sw:Docker",
    "k8s": "logo:kubernetes",
    "pod": "k8s:pod",
    "vm": "aws:EC2",
    # network & edge
    "internet": "it:Internet",
    "cloud": "it:Cloud",
    "cdn": "sd:CDN+label",
    "dns": "sw:DNS+label",
    "network": "it:Network",
    "router": "net:Router",
    "switch": "net:Switch",
    "vpn": "aws:Site-to-Site VPN",
    "vpc": "aws:VPC",
    "firewall": "people:firewall",
    "waf": "aws:WAF",
    # data
    "db": "it:Database",
    "sql": "sd:Relational DB",
    "nosql": "aws:DynamoDB",
    "docdb": "aws:DocumentDB",
    "graphdb": "sd:Graph DB",
    "cache": "sd:Cache (key-value)+label",
    "store": "sd:Object Storage",
    "bucket": "sd:Object Storage",
    "objectstore": "sd:Object Storage",
    "disk": "it:Drive",
    "file": "it:Document",
    "folder": "it:Folder",
    "archive": "sd:Archive",
    "queue": "aws:SQS",
    "topic": "logo:apachekafka",
    "stream": "aws:Kinesis",
    "eventbus": "aws:EventBridge",
    "pubsub": "aws:SNS",
    "search": "data:Elasticsearch",
    "warehouse": "sd:Columnar DB",
    "datalake": "azure:Data Lake",
    "analytics": "it:Pie chart",
    "pipeline": "gcp:Dataflow",
    "etl": "aws:Glue",
    "workflow": "gcp:Workflows",
    # security
    "auth": "sd:Auth & IAM",
    "iam": "aws:IAM",
    "key": "it:Key",
    "secret": "gcp:Secret Manager",
    "vault": "people:vault",
    "certificate": "aws:Certificate Manager",
    # ops
    "monitoring": "gcp:Cloud Monitoring",
    "metrics": "it:Bar chart",
    "logs": "aws:Logs",
    "tracing": "aws:X-Ray",
    "config": "it:Settings",
    "ci": "aws:CodePipeline",
    "code": "sw:Code",
    "repo": "logo:github",
    "registry": "aws:ECR",
    # messaging
    "email": "it:Email",
    "push": "glyph:Bell",
    "notification": "glyph:Bell",
    "sms": "glyph:Chat",
    "text": "glyph:Chat",
    # ml
    "ml": "it:Model",
    "model": "it:Model",
    "llm": "aws:Amazon Bedrock",
    # status marks
    "ok": "it:Yes",
    "fail": "it:No",
}

# Extra search words for items whose names don't say what they are.
_SYN = """
it:User: person human customer
it:Host: computer desktop pc client workstation
it:Device: mobile phone smartphone tablet app
it:Internet: web globe www public internet
it:Network: topology lan
it:Model: ml ai neural network machine learning
it:Drive: disk storage floppy save
it:Email: mail smtp inbox
it:Message: notification push sms event
it:Timer: cron schedule scheduler clock timer delay ttl
it:Settings: config gear worker job processor
it:Key: secret credential password api key
it:Firewall: security shield protection
it:Bar chart: metrics monitoring dashboard stats
it:Pie chart: analytics report bi
it:Yes: check ok success valid tick
it:No: cross fail error invalid reject
it:Database: db storage data
it:Server: backend host machine
sd:Load Balancer: lb load balancing
sd:Message Queue: queue mq broker messaging
sd:Cache (key-value): cache redis memcached key value kv
sd:Auth & IAM: auth authentication authorization login identity iam sso
sd:Object Storage: bucket blob s3 gcs files
sd:Relational DB: sql postgres postgresql mysql rdbms relational database
sd:Document DB: nosql mongodb document json database
sd:Columnar DB: warehouse olap analytics columnar
sd:Graph DB: graph neo4j
sd:Cold Storage: archive glacier backup
sd:Pipeline: etl stream data pipeline
sd:Web Application: web app browser frontend website spa
sd:Mobile: phone app ios android
sd:Application server: service backend app server microservice api
sd:Multi-instance server: replicas cluster instances scale
sd:Stack Storage: stack rack
sd:CDN: edge cdn
sd:DNS: dns domain
sw:Postgres: postgresql sql
sw:Load balancer: lb
sw:Reverse proxy: proxy gateway ingress
sw:Browser window: browser web frontend
sw:Server rack: servers datacenter rack
sw:Code: source api code endpoint
sw:Chip: cpu hardware iot device microcontroller embedded
sw:RabbitMQ: queue amqp broker
sw:Redis: cache
sw:Kubernetes: k8s
sw:Docker: container
sw:DNS: dns domain
sw:JSON: json payload document
data:Kafka: stream topic event log broker
data:Elasticsearch: search index
data:S3 Bucket: object storage bucket
data:Airflow: scheduler workflow dag orchestration
data:Spark: batch processing
data:Trino: sql query engine presto
data:dbt: transform sql
data:Delta Lake: lakehouse datalake
data:Iceberg: table format lakehouse
data:Hadoop: hdfs
data:Cassandra: nosql wide column
data:Jupyter: notebook
data:PowerBI: bi dashboard
data:Metabase: bi dashboard
data:Superset: bi dashboard
data:MinIO: object storage s3
people:hacker: attacker malicious threat adversary
people:angry-user: attacker upset
people:user: person human
people:users: team group people customers
people:terminal: cli shell console
people:web-app: browser website
people:linux-server: server linux
people:windows-server: server windows
people:clock: time cron timer
people:checkmark: yes ok success
people:x: no fail error
people:vault: safe secrets
people:secret-key: secret password credential
people:remote-access: remote ssh rdp
net:Client: computer desktop pc terminal
net:VPN: vpn tunnel
net:Router: router gateway
net:Server: server
aws:ELB: elastic load balancer lb
aws:ALB: application load balancer lb
aws:NLB: network load balancer lb
aws:Route 53: dns domain
aws:CloudFront: cdn edge
aws:S3: object storage bucket blob
aws:SQS: queue
aws:SNS: pubsub notification topic push fanout
aws:Lambda: function serverless faas
aws:EC2: vm server instance compute
aws:RDS: sql relational database postgres mysql
aws:DynamoDB: nosql key value database
aws:ElastiCache: cache redis memcached
aws:Cognito: auth identity login user pool
aws:IAM: auth identity access permissions roles
aws:KMS: key encryption
aws:Secrets Manager: secret vault
aws:CloudWatch: monitoring metrics alarms
aws:Logs: logging logs
aws:X-Ray: tracing
aws:Kinesis: stream streaming
aws:Kinesis Data Streams: stream streaming
aws:EventBridge: event bus events
aws:Step Functions: workflow orchestration state machine
aws:WAF: firewall web application firewall
aws:Shield: ddos protection
aws:ECS: containers docker
aws:EKS: kubernetes k8s
aws:Fargate: containers serverless
aws:ECR: container registry images
aws:Glacier: archive cold storage
aws:EBS: block storage disk volume
aws:EFS: file storage nfs
aws:Redshift: data warehouse analytics
aws:Athena: sql query analytics
aws:Glue: etl data catalog
aws:OpenSearch Service: search elasticsearch
aws:SES: email smtp
aws:SageMaker: ml machine learning model
aws:Amazon Bedrock: llm genai ai model
aws:Amazon MQ: message broker rabbitmq activemq queue
aws:Internet gateway: internet igw
aws:VPC: network private cloud
aws:CloudFormation: iac infrastructure as code
aws:CodePipeline: ci cd pipeline deploy
aws:CloudTrail: audit log
aws:Certificate Manager: tls ssl certificate acm
aws:AppSync: graphql
aws:Neptune: graph database
aws:DocumentDB: document database mongodb
aws:MemoryDB for Redis: redis cache
aws:Aurora: sql relational database
gcp:Cloud Storage: gcs object storage bucket
gcp:Pub Sub: pubsub queue topic messaging
gcp:Cloud Run: containers serverless
gcp:Cloud Function: function serverless lambda faas
gcp:GKE: kubernetes k8s
gcp:Compute Engine: vm server gce
gcp:Cloud SQL: sql postgres mysql relational
gcp:Bigquery: data warehouse analytics sql
gcp:Cloud Memorystore: cache redis
gcp:Cloud Load Balancing: load balancer lb
gcp:Cloud CDN: cdn
gcp:Cloud DNS: dns
gcp:Cloud Armor: waf firewall ddos
gcp:Cloud IAM: auth identity access
gcp:Cloud KMS: key encryption
gcp:Secret Manager: secret vault
gcp:Cloud Logging: logs logging
gcp:Cloud Monitoring: monitoring metrics
gcp:Vertex AI: ml ai model
gcp:Cloud Firestore: nosql document database
gcp:Cloud Bigtable: nosql wide column
gcp:Cloud Spanner: sql distributed database
gcp:Dataflow: stream batch beam etl
gcp:Dataproc: spark hadoop
gcp:Cloud Tasks: queue tasks
gcp:Cloud Scheduler: cron scheduler
gcp:Workflows: workflow orchestration
gcp:Identity Platform: auth login identity
gcp:Virtual Private Cloud: vpc network
azure:Key Vault: secrets keys vault
azure:Blob Storage: object storage bucket
azure:Service Bus Namespace: queue messaging topic service bus
azure:Active Directory: auth identity entra aad
azure:App Service: web app hosting
azure:Virtual Machine: vm server
azure:SQL Database: sql relational database
azure:Application Insights: monitoring apm telemetry
azure:Virtual Network: vnet vpc network
azure:Network Security Group: firewall nsg
azure:Azure logo: azure microsoft cloud
k8s:service: svc
k8s:ingress: ing
k8s:deployment: deploy
k8s:hpa: autoscaler horizontal pod autoscaler
k8s:configmap: cm config
k8s:namespace: ns
k8s:cronjob: cron scheduled job
k8s:pv: persistent volume
k8s:pvc: persistent volume claim
k8s:serviceaccount: sa service account
k8s:rolebinding: rb rbac
k8s:clusterrolebinding: crb rbac
k8s:replicaset: rs replicas
c4:Person: user actor
c4:Database: db
logo:socketdotio: websocket web socket realtime
logo:webrtc: realtime video p2p
logo:mqtt: iot pubsub broker
logo:natsdotio: nats messaging pubsub
logo:apachekafka: stream topic event log broker
logo:apachepulsar: stream messaging pubsub
logo:apacheflink: stream processing
logo:apachespark: batch processing
logo:rabbitmq: queue amqp broker
logo:redis: cache key value
logo:postgresql: postgres sql
logo:mysql: sql relational
logo:mariadb: sql relational
logo:sqlite: sql embedded
logo:mongodb: nosql document
logo:nginx: proxy reverse proxy web server load balancer
logo:envoyproxy: proxy sidecar
logo:traefikproxy: proxy ingress
logo:kong: api gateway
logo:keycloak: auth sso oidc identity
logo:auth0: auth identity login
logo:okta: auth sso identity
logo:openid: oidc auth
logo:jsonwebtokens: jwt token
logo:letsencrypt: tls ssl certificate
logo:vault: secrets
logo:consul: service discovery
logo:prometheus: metrics monitoring
logo:grafana: dashboard monitoring
logo:datadog: monitoring apm
logo:newrelic: monitoring apm
logo:sentry: errors monitoring
logo:opentelemetry: tracing otel
logo:jaeger: tracing
logo:kibana: logs dashboard
logo:githubactions: ci cd
logo:jenkins: ci cd
logo:argo: cd gitops
logo:terraform: iac infrastructure as code
logo:stripe: payments
logo:paypal: payments
logo:gmail: email
logo:googlechrome: browser
logo:firefox: browser
logo:safari: browser
logo:android: mobile
logo:apple: ios mobile
logo:cloudflare: cdn dns waf
logo:fastly: cdn
logo:akamai: cdn
logo:minio: object storage s3
logo:clickhouse: olap analytics
logo:snowflake: warehouse
logo:googlebigquery: warehouse
logo:anthropic: llm ai claude
logo:supabase: postgres backend
logo:firebase: backend
logo:docker: container
logo:kubernetes: k8s
logo:helm: k8s charts
logo:istio: service mesh
logo:linux: server os
"""

# ----------------------------------------------------------------- loading ----
_LIB_CACHE: dict[str, dict[str, tuple[str, list[dict]]]] = {}
_LOGOS: dict[str, dict] | None = None
_INDEX: list[dict] | None = None


def _lib(alias: str) -> dict[str, tuple[str, list[dict]]]:
    """{lowercased name: (name, elements)} for one library, parsed once."""
    alias = alias.lower()
    if alias not in _LIB_CACHE:
        if alias not in LIBS:
            raise KeyError(f"unknown library alias {alias!r}; have {', '.join(LIBS)}, logo")
        data = json.loads((LIB_DIR / LIBS[alias]).read_text(encoding="utf-8"))
        items: dict[str, tuple[str, list[dict]]] = {}
        if "libraryItems" in data:
            for i, it in enumerate(data["libraryItems"]):
                name = (it.get("name") or f"item-{i}").strip()
                items[name.lower()] = (name, [e for e in it["elements"] if not e.get("isDeleted")])
        else:  # v1 fallback: unnamed
            for i, els in enumerate(data.get("library", [])):
                items[f"item-{i}"] = (f"item-{i}", [e for e in els if not e.get("isDeleted")])
        _LIB_CACHE[alias] = items
    return _LIB_CACHE[alias]


def _logos() -> dict[str, dict]:
    """{slug: {"title", "hex", "aka"?}} for every references/logos/*.svg."""
    global _LOGOS
    if _LOGOS is None:
        meta = {}
        p = LOGO_DIR / "logos.json"
        if p.exists():
            meta = json.loads(p.read_text(encoding="utf-8"))
        _LOGOS = {}
        for svg in sorted(LOGO_DIR.glob("*.svg")):
            _LOGOS[svg.stem.lower()] = dict(meta.get(svg.stem, {"title": svg.stem, "hex": None}))
    return _LOGOS


def names(alias: str) -> list[str]:
    """Item names of one library (or logo slugs for alias 'logo')."""
    if alias.lower() == "logo":
        return list(_logos())
    return [n for n, _ in _lib(alias).values()]


# --------------------------------------------------------------- resolving ----
def _parse(ref: str):
    """-> ("lib", alias, name, elements, keep_label) | ("logo", slug)."""
    r = str(ref).strip()
    if ":" not in r and r.lower() in KIND:
        r = KIND[r.lower()]
    keep_label = False
    if r.lower().endswith("+label"):
        r, keep_label = r[: -len("+label")], True
    if ":" not in r:
        raise KeyError(f"bad icon ref {ref!r}: use 'alias:Item Name', 'logo:slug' or a KIND name")
    alias, name = (s.strip() for s in r.split(":", 1))
    alias = alias.lower()
    if alias == "glyph":   # drawn on the fly, then placed exactly like a library item
        g = _GLYPH_NAMES.get(name.lower())
        if g is None:
            raise KeyError(f"no glyph {name!r}; have {', '.join(GLYPHS)}")
        return ("lib", "glyph", g, _glyph_elements(g), keep_label)
    if alias == "logo":
        slug = name.lower()
        if slug not in _logos():
            raise KeyError(f"no logo {slug!r}; try: {', '.join(find(name, 4)) or 'python3 icons.py --list logo'}")
        return ("logo", slug)
    items = _lib(alias)
    hit = items.get(name.lower())
    if hit is None:
        raise KeyError(f"{name!r} not in {alias}; try: {', '.join(find(name, 4)) or f'python3 icons.py --list {alias}'}")
    return ("lib", alias, hit[0], hit[1], keep_label)


def exists(ref: str) -> bool:
    try:
        _parse(ref)
        return True
    except KeyError:
        return False


# ------------------------------------------------------------------ search ----
def _norm(s: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9]+", " ", s.lower()).split())


def _syn() -> dict[str, str]:
    out = {}
    for line in _SYN.strip().splitlines():
        ref, _, words = line.rpartition(": ")
        out[ref.strip().lower()] = words.strip()
    return out


def _index() -> list[dict]:
    global _INDEX
    if _INDEX is None:
        syn = _syn()
        idx = []
        for alias in LIBS:
            for name, _ in _lib(alias).values():
                ref = f"{alias}:{name}"
                idx.append({"ref": ref, "alias": alias, "name": _norm(name),
                            "syn": _norm(syn.get(ref.lower(), ""))})
        for slug, m in _logos().items():
            extra = " ".join([slug] + list(m.get("aka", [])) + [syn.get(f"logo:{slug}", "")])
            idx.append({"ref": f"logo:{slug}", "alias": "logo", "name": _norm(m.get("title") or slug),
                        "syn": _norm(extra), "slug": slug})
        for g, (_, aka) in GLYPHS.items():
            idx.append({"ref": f"glyph:{g}", "alias": "glyph", "name": _norm(g), "syn": _norm(aka)})
        for e in idx:
            e["ntok"] = e["name"].split()
            e["stok"] = e["syn"].split()
            e["joined"] = e["name"].replace(" ", "")
        _INDEX = idx
    return _INDEX


def _tok_sim(q: str, w: str) -> float:
    if q == w:
        return 1.0
    if len(q) >= 3 and len(w) >= 3 and (w.startswith(q) or q.startswith(w)):
        return 0.85
    cp = 0
    for a, b in zip(q, w):
        if a != b:
            break
        cp += 1
    if cp >= 5:
        return 0.75
    if len(q) >= 4 and q in w:
        return 0.7
    if min(len(q), len(w)) < 4:
        return 0.0
    r = SequenceMatcher(None, q, w).ratio()
    return r * 0.8 if r >= 0.8 else 0.0


def _score(qn: str, qtok: list[str], e: dict) -> float:
    if qn == e["name"] or qn.replace(" ", "") == e["joined"] or qn == e.get("slug"):
        return 100.0
    best = 0.0
    if qtok and e["ntok"]:
        sims = [max(_tok_sim(q, w) for w in e["ntok"]) for q in qtok]
        if min(sims) > 0:
            best = 80 * sum(sims) / len(sims) - 2 * max(0, len(e["ntok"]) - len(qtok))
        else:
            best = 30 * sum(sims) / len(sims)
    if e["syn"]:
        if f" {qn} " in f" {e['syn']} ":
            best = max(best, 66.0)
        elif qtok and e["stok"]:
            sims = [max(_tok_sim(q, w) for w in e["stok"] + e["ntok"]) for q in qtok]
            if min(sims) > 0:
                best = max(best, 64 * sum(sims) / len(sims))
    return best


def find(query: str, limit: int = 8) -> list[str]:
    """Best refs for a free-text query, best first (fuzzy over item names, logo
    titles/slugs, synonyms and KIND names). "aws:cloudfront" searches only that
    alias (exact item first, case-insensitive)."""
    if ":" in query:
        a, n = (t.strip() for t in query.split(":", 1))
        if a.lower() in LIBS or a.lower() in ("logo", "glyph"):
            a = a.lower()
            exact = []
            try:
                r = _parse(f"{a}:{n}")
                exact = [f"logo:{r[1]}" if r[0] == "logo" else f"glyph:{r[1]}" if r[0] == "glyph"
                         else f"{r[1]}:{r[2]}"]
            except KeyError:
                pass
            rest = [r for r in find(n, limit * 4) if r.split(":", 1)[0] == a and r not in exact]
            return (exact + rest)[:limit]
    qn = _norm(query)
    if not qn:
        return []
    qtok = qn.split()
    scores: dict[str, float] = {}
    for e in _index():
        s = _score(qn, qtok, e)
        if s >= 40:
            scores[e["ref"]] = max(scores.get(e["ref"], 0), s)
    k = qn.replace(" ", "")
    if k not in KIND and k.endswith("s") and k[:-1] in KIND:
        k = k[:-1]
    if k in KIND:  # the curated pick for a generic kind goes first
        scores[KIND[k]] = 101.0
    alias_of = lambda r: r.split(":", 1)[0]
    ranked = sorted(scores, key=lambda r: (-scores[r], _PRIO.get(alias_of(r), 99), len(r)))
    return ranked[:limit]


# ------------------------------------------------------------------ geometry ----
def _el_bbox(e: dict) -> tuple[float, float, float, float]:
    """Absolute bounds of one element. Linear elements use their points (x + min px ..
    x + max px), everything else x..x+width; rotation is applied about the center."""
    x, y = e.get("x", 0), e.get("y", 0)
    pts = e.get("points")
    if pts:
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        x1, y1, x2, y2 = x + min(xs), y + min(ys), x + max(xs), y + max(ys)
    else:
        x1, y1 = x, y
        x2, y2 = x + (e.get("width") or 0), y + (e.get("height") or 0)
    a = e.get("angle") or 0
    if a:
        cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
        ca, sa = math.cos(a), math.sin(a)
        cs = [(cx + (px - cx) * ca - (py - cy) * sa, cy + (px - cx) * sa + (py - cy) * ca)
              for px, py in ((x1, y1), (x2, y1), (x2, y2), (x1, y2))]
        x1, x2 = min(c[0] for c in cs), max(c[0] for c in cs)
        y1, y2 = min(c[1] for c in cs), max(c[1] for c in cs)
    return x1, y1, x2, y2


def bbox(elements: list[dict]) -> tuple[float, float, float, float]:
    """(x1, y1, x2, y2) of a list of elements."""
    bs = [_el_bbox(e) for e in elements]
    return min(b[0] for b in bs), min(b[1] for b in bs), max(b[2] for b in bs), max(b[3] for b in bs)


# ------------------------------------------------------------------- drawing ----
def _clear(color) -> bool:
    c = str(color or "transparent").strip().lower()
    if c in ("transparent", "none", ""):
        return True
    h = c.lstrip("#")
    return c.startswith("#") and ((len(h) == 4 and h[3] == "0") or (len(h) == 8 and h[6:] == "00"))


def _visible(e: dict) -> bool:
    """False for elements that draw nothing (opacity 0, or no stroke and no fill)."""
    if (e.get("opacity") if e.get("opacity") is not None else 100) <= 0:
        return False
    if e.get("type") == "text":
        return bool((e.get("text") or "").strip()) and not _clear(e.get("strokeColor"))
    return not (_clear(e.get("strokeColor")) and _clear(e.get("backgroundColor")))


def _rid(n: int = 20) -> str:
    return "".join(random.choice(string.ascii_letters + string.digits) for _ in range(n))


def _ink_if_faint(hexcolor: str) -> str:
    """Brand colors too pale to read on white at 48px (yellows, pastels) -> INK."""
    h = hexcolor.lstrip("#")
    if len(h) != 6:
        return hexcolor
    lin = [(c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4)
           for c in (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))]
    lum = 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]
    return excal.INK if 1.05 / (lum + 0.05) < 1.6 else hexcolor


def logo_color(slug: str) -> str | None:
    """The fill draw() uses for a logo (brand hex, or INK if too pale; None = multicolor svg)."""
    m = _logos().get(slug.lower(), {})
    return _ink_if_faint(m["hex"]) if m.get("hex") else None


def _draw_logo(doc: Doc, slug: str, x, y, size, color=None) -> Box:
    path = LOGO_DIR / f"{slug}.svg"
    text = path.read_text(encoding="utf-8")
    fill = color or logo_color(slug)
    if fill:
        fill = excal.TONES.get(fill, fill)
        head, sep, rest = text.partition(">")
        if "fill=" not in head:
            text = head.replace("<svg", f'<svg fill="{fill}"', 1) + sep + rest
    data = text.encode("utf-8")
    file_id = hashlib.sha1(data).hexdigest()[:40]
    now = int(time.time() * 1000)
    if file_id not in doc.files:
        doc.files[file_id] = {"mimeType": "image/svg+xml", "id": file_id, "created": now,
                              "dataURL": "data:image/svg+xml;base64," + base64.b64encode(data).decode()}
    el = {"id": _rid(), "type": "image", "x": x, "y": y, "width": size, "height": size,
          "angle": 0, "strokeColor": "transparent", "backgroundColor": "transparent",
          "fillStyle": "solid", "strokeWidth": 2, "strokeStyle": "solid", "roughness": 0,
          "opacity": 100, "groupIds": [], "frameId": None, "roundness": None,
          "seed": random.randint(1, 2**31 - 1), "version": 1,
          "versionNonce": random.randint(1, 2**31 - 1), "isDeleted": False,
          "boundElements": None, "updated": now, "link": None, "locked": False,
          "fileId": file_id, "status": "saved", "scale": [1, 1], "crop": None,
          "customData": {"icon": f"logo:{slug}"}}
    doc.elements.append(el)
    return Box(x, y, size, size, el)


def draw(doc: Doc, ref: str, x: float, y: float, size: float = 48, color: str | None = None) -> Box:
    """Place an icon scaled to fit a size x size square at (x, y), centered, aspect kept.

    Library items lose their own text labels unless the ref ends with "+label"; they
    get fresh ids and one shared groupId, with bindings/containers detached and their
    own colors and roughness kept. Logos are embedded SVG images in brand color
    (color= overrides: a hex or an excal tone such as "ink").

    Every placed element carries customData {"icon": "<ref>"}. Library icons also get
    an invisible rectangle over their bounds (customData hitbox) in the same group;
    the returned Box.el is that hitbox (or the logo image), so arrows can bind to it.
    Returns the tight bounds of what was drawn (inside the square; the long side == size).
    """
    r = _parse(ref)
    if r[0] == "logo":
        return _draw_logo(doc, r[1], x, y, size, color)
    _, alias, name, src, keep_label = r
    src = [e for e in src if _visible(e)]  # invisible padding frames would shrink the icon
    els = src if keep_label else [e for e in src if e.get("type") != "text"]
    if not els:  # an item made only of text: keep it rather than draw nothing
        els = src
    if not els:
        raise ValueError(f"{alias}:{name} has no elements")
    x1, y1, x2, y2 = bbox(els)
    w0, h0 = max(x2 - x1, 1e-6), max(y2 - y1, 1e-6)
    s = size / max(w0, h0)
    ox, oy = x + (size - w0 * s) / 2, y + (size - h0 * s) / 2
    gid = _rid()
    now = int(time.time() * 1000)
    tag = f"{alias}:{name}" + ("+label" if keep_label else "")
    has_shapes = any(e.get("type") != "text" for e in els)
    out = []
    for e in els:
        if has_shapes and e.get("type") == "text" and (e.get("fontSize") or 20) * s < 5:
            continue  # "+label": drop built-in text too small to read at this size
        c = copy.deepcopy(e)
        c["id"] = _rid()
        c["seed"] = random.randint(1, 2**31 - 1)
        c["versionNonce"] = random.randint(1, 2**31 - 1)
        c["version"] = 1
        c["updated"] = now
        c["x"] = ox + (e.get("x", 0) - x1) * s
        c["y"] = oy + (e.get("y", 0) - y1) * s
        c["width"] = (e.get("width") or 0) * s
        c["height"] = (e.get("height") or 0) * s
        if e.get("points"):
            c["points"] = [[p[0] * s, p[1] * s] for p in e["points"]]
            c["lastCommittedPoint"] = None
        if c.get("fontSize"):
            c["fontSize"] = c["fontSize"] * s
        if c.get("strokeWidth"):  # keep strokes proportionate, never hairline
            c["strokeWidth"] = round(max(0.5, min(c["strokeWidth"], c["strokeWidth"] * s * 1.5)), 2)
        if c.get("type") == "text":
            c["containerId"] = None
        c["groupIds"] = [gid]
        c["boundElements"] = None
        c["frameId"] = None
        c["link"] = None
        c["locked"] = False
        for k in ("startBinding", "endBinding"):
            if k in c:
                c[k] = None
        c.pop("index", None)
        c["customData"] = {"icon": tag}  # lets lint/tools recognise icon parts
        out.append(c)
    bx1, by1, bx2, by2 = bbox(out)
    # an icon is many pieces: give arrows one invisible, bindable rectangle over its bounds
    hit = {"id": _rid(), "type": "rectangle", "x": bx1, "y": by1, "width": bx2 - bx1,
           "height": by2 - by1, "angle": 0, "strokeColor": "transparent",
           "backgroundColor": "transparent", "fillStyle": "solid", "strokeWidth": 1,
           "strokeStyle": "solid", "roughness": 0, "opacity": 100, "groupIds": [gid],
           "frameId": None, "roundness": None, "seed": random.randint(1, 2**31 - 1),
           "version": 1, "versionNonce": random.randint(1, 2**31 - 1), "isDeleted": False,
           "boundElements": None, "updated": now, "link": None, "locked": False,
           "customData": {"hitbox": True, "icon": tag}}
    doc.elements.extend([hit] + out)
    return Box(bx1, by1, bx2 - bx1, by2 - by1, hit)


# ------------------------------------------------------------------- glyphs ----
# Small line drawings for things no library ships (no brand, no AWS service):
# drawn from excal primitives in ink, scaled to the icon square.
def _g_car(d, x, y, s, c):
    d.rect(x + .04 * s, y + .44 * s, .92 * s, .28 * s, color=c, width=2)
    d.line((x + .2 * s, y + .44 * s), (x + .32 * s, y + .22 * s), (x + .68 * s, y + .22 * s),
           (x + .8 * s, y + .44 * s), color=c, width=2)
    d.line((x + .5 * s, y + .22 * s), (x + .5 * s, y + .44 * s), color=c, width=2)
    for cx in (.27, .73):
        d.ellipse(x + (cx - .1) * s, y + .62 * s, .2 * s, .2 * s, color=c, width=2, backgroundColor="#ffffff")


def _g_pin(d, x, y, s, c):
    d.line((x + .26 * s, y + .5 * s), (x + .5 * s, y + .95 * s), (x + .74 * s, y + .5 * s), color=c, width=2)
    d.ellipse(x + .2 * s, y + .04 * s, .6 * s, .6 * s, color=c, width=2, backgroundColor="#ffffff")
    d.ellipse(x + .4 * s, y + .24 * s, .2 * s, .2 * s, color=c, width=2)


def _g_card(d, x, y, s, c):
    d.rect(x + .04 * s, y + .2 * s, .92 * s, .6 * s, color=c, width=2)
    d.rect(x + .04 * s, y + .32 * s, .92 * s, .1 * s, color=c, width=1, fill=c, rounded=False)
    d.rect(x + .14 * s, y + .54 * s, .16 * s, .12 * s, color=c, width=1, rounded=False)
    d.line((x + .44 * s, y + .64 * s), (x + .82 * s, y + .64 * s), color=c, width=1)


def _g_chat(d, x, y, s, c):
    # speech bubble with a tail and three dots: SMS / chat, distinct from email's envelope
    d.line((x + .14 * s, y + .2 * s), (x + .86 * s, y + .2 * s), (x + .86 * s, y + .66 * s),
           (x + .42 * s, y + .66 * s), (x + .24 * s, y + .84 * s), (x + .26 * s, y + .66 * s),
           (x + .14 * s, y + .66 * s), (x + .14 * s, y + .2 * s), color=c, width=2)
    for cx in (.34, .5, .66):
        d.ellipse(x + (cx - .045) * s, y + .385 * s, .09 * s, .09 * s, color=c, width=1, backgroundColor=c)


def _g_bell(d, x, y, s, c):
    # notification bell: curved dome, flared rim, clapper and knob
    d.line((x + .2 * s, y + .72 * s), (x + .29 * s, y + .6 * s), (x + .3 * s, y + .38 * s),
           (x + .38 * s, y + .22 * s), (x + .5 * s, y + .18 * s), (x + .62 * s, y + .22 * s),
           (x + .7 * s, y + .38 * s), (x + .71 * s, y + .6 * s), (x + .8 * s, y + .72 * s),
           color=c, width=2, curved=True)
    d.line((x + .2 * s, y + .72 * s), (x + .8 * s, y + .72 * s), color=c, width=2)
    d.ellipse(x + .43 * s, y + .74 * s, .14 * s, .12 * s, color=c, width=2)
    d.ellipse(x + .46 * s, y + .08 * s, .08 * s, .08 * s, color=c, width=2)


GLYPHS = {   # name -> (draw, synonyms)
    "Car": (_g_car, "car vehicle ride taxi driver auto cab"),
    "Map pin": (_g_pin, "map pin location place gps geo marker address"),
    "Credit card": (_g_card, "credit card card payment pay billing checkout charge debit"),
    "Chat": (_g_chat, "chat sms text message speech bubble messaging"),
    "Bell": (_g_bell, "bell push notification notify alert"),
}
_GLYPH_NAMES = {k.lower(): k for k in GLYPHS}
_GLYPH_NAMES.update({"pin": "Map pin", "location": "Map pin", "card": "Credit card", "payment": "Credit card"})
_GLYPH_COLOR = {"Map pin": "#e03131"}


_GLYPH_ELS: dict[str, list[dict]] = {}


def _glyph_elements(name: str) -> list[dict]:
    """The glyph's strokes at 100 px, as plain elements (cached)."""
    if name not in _GLYPH_ELS:
        tmp = Doc()
        GLYPHS[name][0](tmp, 0, 0, 100, _GLYPH_COLOR.get(name, excal.INK))
        _GLYPH_ELS[name] = tmp.elements
    return _GLYPH_ELS[name]


# -------------------------------------------------------------- contact sheet ----
def sheet(alias: str, out_path: str, size: int = 48, cols: int = 8) -> Path:
    """Contact sheet: every item of a library (alias), every KIND ("kinds") or every logo."""
    d = Doc()
    if alias == "kinds":
        cells = [(KIND[k], k, KIND[k]) for k in KIND]
        title = f"KIND table ({len(cells)} kinds) at {size}px"
    elif alias == "logo":
        cells = [(f"logo:{s}", s, None) for s in _logos()]
        title = f"logos ({len(cells)}) at {size}px"
    else:
        cells = [(f"{alias}:{n}", n, None) for n in names(alias)]
        title = f"{alias}: {LIBS[alias]} ({len(cells)} items) at {size}px"
    cw, ch = max(170, size + 40), size + 70
    d.text(0, -60, title, size=20)
    for i, (ref, label, sub) in enumerate(cells):
        cx, cy = (i % cols) * cw, (i // cols) * ch
        try:
            draw(d, ref, cx + (cw - size) / 2, cy, size=size)
        except Exception as ex:  # keep going; show the failure on the sheet
            d.text(cx + cw / 2, cy + size / 2, f"ERR {type(ex).__name__}", size=12, align="center", tone="err")
        short = label if len(label) <= 20 else label[:19] + "…"
        d.text(cx + cw / 2, cy + size + 6, short, size=14, align="center")
        if sub:
            d.text(cx + cw / 2, cy + size + 26, sub[:28], size=11, align="center", tone="muted")
    return d.save(out_path)


# ----------------------------------------------------------------------- CLI ----
def _main(argv: list[str]) -> int:
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__.strip())
        return 0
    if argv[0] == "--kinds":
        parts = [f"{k}={v}" for k, v in KIND.items()]
        line = ""
        for p in parts:
            if len(line) + len(p) + 2 > 118:
                print(line.rstrip())
                line = ""
            line += p + "  "
        print(line.rstrip())
        return 0
    if argv[0] == "--list":
        for a in argv[1:] or list(LIBS) + ["logo"]:
            print(f"{a}: " + ", ".join(names(a)))
        return 0
    if argv[0] == "--sheet":
        if len(argv) < 3:
            print("usage: icons.py --sheet <alias|kinds|logo> out.excalidraw [size]")
            return 2
        sheet(argv[1], argv[2], size=int(argv[3]) if len(argv) > 3 else 48)
        return 0
    n = 6
    if argv[0] == "-n":
        n, argv = int(argv[1]), argv[2:]
    for q in argv:
        print(f"{q}: " + " | ".join(find(q, n)) if find(q, n) else f"{q}: (none)")
    return 0


if __name__ == "__main__":
    raise SystemExit(_main(sys.argv[1:]))
