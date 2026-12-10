"""TRACED container view: Online Boutique (GoogleCloudPlatform/microservices-demo).

Every name, port, language and gRPC method below was read from the repo:
  protos/demo.proto                         services + rpc names (CartService.GetCart, …)
  kubernetes-manifests/*.yaml               ports, *_SERVICE_ADDR env, redis-cart:6379, frontend-external LB
  src/frontend/main.go:150-163, rpc.go:30-125   HTTP routes; frontend → service gRPC calls
  src/checkoutservice/main.go:230-390       PlaceOrder: the C3…C10 calls below, in order
  src/recommendationservice/recommendation_server.py:73   ListProducts
  src/cartservice/src/cartstore/RedisCartStore.cs:40-75   GET / SET userId → Cart bytes
Only the checkout path has steps (C1…C10); a pair called twice (C3 + C9) merges into one arrow.
tier= pins columns: shopper | frontend | callers (checkout, reco, ad) | leaf services | Redis.

    python3 ../../scripts/viz.py architecture-online-boutique.py   # build + lint + PNG (in cwd)
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "scripts"))
from system import System  # noqa: E402

s = System("Online Boutique — who calls whom (traced)", level=3, numbered=False)
s.zone("k8s", "Kubernetes · namespace default")

s.node("shopper", "Shopper", kind="users", tech="browser", tier=0)
s.node("fe", "frontend", kind="webapp", zone="k8s", tech="Go · HTTP :8080 · LB :80", tier=1)
s.node("checkout", "checkoutservice", kind="service", zone="k8s", tech="Go · gRPC :5050", tier=2)
s.node("reco", "recommendationservice", kind="service", zone="k8s", tech="Python · :8080", tier=2)
s.node("ad", "adservice", kind="service", zone="k8s", tech="Java · :9555", tier=2)
s.node("cart", "cartservice", kind="service", zone="k8s", tech="C# · :7070", tier=3)
s.node("catalog", "productcatalogservice", kind="service", zone="k8s", tech="Go · :3550", tier=3,
       note="products.json, in memory")
s.node("currency", "currencyservice", kind="service", zone="k8s", tech="Node.js · :7000", tier=3)
s.node("shipping", "shippingservice", kind="service", zone="k8s", tech="Go · :50051", tier=3)
s.node("payment", "paymentservice", kind="service", zone="k8s", tech="Node.js · :50051", tier=3,
       note="validates card, fake txn id")
s.node("email", "emailservice", kind="service", zone="k8s", tech="Python · :5000→8080", tier=3,
       note="logs instead of sending")
s.node("redis", "redis-cart", kind="cache", zone="k8s", tech="Redis · :6379", tier=4)

# checkout path — explicit steps (checkoutservice/main.go PlaceOrder)
s.edge("shopper", "fe", "POST /cart/checkout", step="C1")
s.edge("fe", "checkout", "PlaceOrder", step="C2")
s.edge("checkout", "cart", "GetCart", step="C3")
s.edge("checkout", "catalog", "GetProduct", step="C4")
s.edge("checkout", "currency", "Convert", step="C5")
s.edge("checkout", "shipping", "GetQuote", step="C6")
s.edge("checkout", "payment", "Charge", step="C7")
s.edge("checkout", "shipping", "ShipOrder", step="C8")
s.edge("checkout", "cart", "EmptyCart", step="C9")
s.edge("checkout", "email", "SendOrderConfirmation", step="C10")
# browse calls — no step (frontend/rpc.go)
s.edge("fe", "catalog", "ListProducts\nGetProduct")
s.edge("fe", "currency", "GetSupportedCurrencies\nConvert")
s.edge("fe", "cart", "AddItem · GetCart")
s.edge("fe", "reco", "ListRecommendations")
s.edge("fe", "ad", "GetAds")
s.edge("fe", "shipping", "GetQuote")
s.edge("reco", "catalog", "ListProducts")
s.edge("cart", "redis", "GET / SET {userId}")

print("\n".join(s.check()) or "check: clean")
s.render().save(sys.argv[1] if len(sys.argv) > 1 else "architecture-online-boutique.excalidraw")
