"""CONCEPTUAL system design: image thumbnails on AWS, fully serverless.

Two stories on one board, each with its own step prefix: U = upload + resize
(presigned PUT straight to S3, resize off an S3 event via SQS), R = read
(thumbs served from CloudFront). AWS library icons via icon="aws:<Item>".
at=(col, row) hand-places each box so every hop is one straight line; a zone
is the bounding box of its members, so CloudFront (global, not in the region)
stays in column 0 with the app.

    python3 ../../scripts/viz.py system-aws-serverless.py   # build + lint + PNG (in cwd)
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "scripts"))
from system import System  # noqa: E402

s = System("Image thumbnails on AWS — serverless (conceptual)", level=3)
s.zone("aws", "AWS · us-east-1")

s.node("app", "Web / mobile app", kind="client", icon="it:Device", tech="browser · iOS · Android",
       at=(0, 1))
s.node("cdn", "CloudFront", kind="cdn", icon="aws:CloudFront", tech="d123.cloudfront.net", at=(0, 2),
       note="cache 1 year (immutable keys)")
s.node("api", "API Gateway", kind="gateway", zone="aws", icon="aws:API Gateway", tech="HTTP API", at=(1, 0))
s.node("sign", "upload-url", kind="function", zone="aws", icon="aws:Lambda", tech="Lambda · Node 20", at=(2, 0),
       note="presign 5 min, ≤ 20 MB")
s.node("meta", "images", kind="db", zone="aws", icon="aws:DynamoDB", tech="DynamoDB", at=(3, 0),
       note="PK image_id · status")
s.node("orig", "originals", kind="bucket", zone="aws", icon="aws:S3", tech="S3", at=(1, 1))
s.node("q", "resize-jobs", kind="queue", zone="aws", icon="aws:SQS", tech="SQS + DLQ", at=(2, 1),
       note="3 tries → DLQ")
s.node("resize", "resize", kind="function", zone="aws", icon="aws:Lambda", tech="Lambda · sharp", at=(3, 1),
       note="1536 MB · batch 10")
s.node("thumbs", "thumbs", kind="bucket", zone="aws", icon="aws:S3", tech="S3", note="private · OAC only", at=(3, 2))

# upload: get a URL, PUT straight to S3, resize asynchronously
s.edge("app", "api", "POST /uploads", step="U1")
s.edge("api", "sign", "invoke", step="U2")
s.edge("sign", "meta", "PutItem PENDING", step="U3")
s.edge("app", "orig", "PUT object (presigned)", step="U4")
s.edge("orig", "q", "s3:ObjectCreated", async_=True, step="U5")
s.edge("q", "resize", "poll batch", async_=True, step="U6")
s.edge("resize", "thumbs", "PutObject 160/320/640", step="U7")
s.edge("resize", "meta", "UpdateItem READY", tone="ok", step="U8")
# read: thumbnails come from the edge cache
s.edge("app", "cdn", "GET /t/{id}_320.webp", step="R1")
s.edge("cdn", "thumbs", "MISS → GetObject", step="R2")

print("\n".join(s.check()) or "check: clean")
s.render().save(sys.argv[1] if len(sys.argv) > 1 else "system-aws-serverless.excalidraw")
