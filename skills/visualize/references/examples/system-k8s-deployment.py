"""CONCEPTUAL: Kubernetes — how a request reaches a pod.

Numbered = the request path (Ingress → Service → a READY pod's IP). Dashed,
unnumbered = the control plane that keeps those pods there (HPA → Deployment →
ReplicaSet → Pods) and what the pod template pulls in (ConfigMap, Secret, PVC).
The failing-readiness pod is the one thing colored: it gets no traffic.

Grid cells (at=(col, row)): the pods are one column, traffic enters it from
the left (Service), ownership from the right (ReplicaSet ← Deployment ← HPA),
so the two stories never cross. The client sits alone in column 0 — a zone is
its members' bounding box. Grid mode draws only explicit icons (icon=...).

    python3 ../../scripts/viz.py system-k8s-deployment.py   # build + lint + PNG (in cwd)
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "scripts"))
from system import System  # noqa: E402

s = System("Kubernetes — how a request reaches a pod (conceptual)", level=3, spacing=0.8,
           numbered=True)   # grid mode numbers only explicit steps unless told
s.zone("ns", "namespace: shop")

s.node("client", "Client", kind="users", icon="people:users", tech="HTTPS", at=(0, 0))
s.node("ing", "Ingress", kind="gateway", zone="ns", icon="k8s:ingress", tech="ingress-nginx",
       note="host shop.example.com", at=(1, 0))
s.node("svc", "Service api", kind="lb", zone="ns", icon="k8s:service", tech="ClusterIP 10.96.14.3",
       note="Endpoints = READY pods only", at=(1, 1))
s.node("pa", "api-…-x2k4p", kind="pod", zone="ns", icon="k8s:pod", tech="10.244.1.12 · node-a", at=(2, 0))
s.node("pb", "api-…-m8q1z", kind="pod", zone="ns", icon="k8s:pod", tech="10.244.2.7 · node-b", at=(2, 1))
s.node("pc", "api-…-t5n0c", kind="pod", zone="ns", icon="k8s:pod", tech="10.244.3.4 · node-c", tone="err",
       note="readiness ✗ → out of Endpoints", at=(2, 2))
s.node("cm", "api-config", kind="config", zone="ns", icon="k8s:configmap", tech="ConfigMap", at=(5, 0))
s.node("hpa", "HPA", kind="service", zone="ns", icon="k8s:hpa", tech="min 3 · max 10", at=(4, 0))
s.node("deploy", "Deployment api", kind="service", zone="ns", icon="k8s:deployment", tech="pod template",
       at=(4, 1))
s.node("rs", "ReplicaSet", kind="service", zone="ns", icon="k8s:replicaset", tech="api-7d9f6c · rev 4",
       at=(3, 1))
s.node("sec", "api-tls", kind="secret", zone="ns", icon="k8s:secret", tech="Secret", at=(5, 1))
s.node("pvc", "uploads", kind="storage", zone="ns", icon="k8s:pvc", tech="PVC · RWX 20Gi", at=(4, 2))

# the request path
s.edge("client", "ing", "GET /api/cart")
s.edge("ing", "svc", "path /api → api:80")
s.edge("svc", "pa", "10.244.1.12:8080", step=3)
s.edge("svc", "pb", "10.244.2.7:8080", step=3)
# control plane: keeps the pods there (dashed = reconciled, not per request)
ctl = dict(async_=True, step=False, tone="muted")
s.edge("hpa", "deploy", "scale @ CPU 70%", **ctl)
s.edge("deploy", "rs", "rollout", **ctl)
for p in ("pa", "pb", "pc"):
    s.edge("rs", p, "creates", **ctl)
s.edge("deploy", "cm", "envFrom", **ctl)
s.edge("deploy", "sec", "mount /etc/tls", **ctl)
s.edge("deploy", "pvc", "mount /data", **ctl)

print("\n".join(s.check()) or "check: clean")
s.render().save(sys.argv[1] if len(sys.argv) > 1 else "system-k8s-deployment.excalidraw")
