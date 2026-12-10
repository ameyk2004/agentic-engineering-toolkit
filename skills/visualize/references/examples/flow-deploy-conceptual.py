"""CONCEPTUAL example (not traced from a repo): a CDK/CloudFormation deploy.
Shows the pipeline generalises past auth: account boundaries, generated outputs,
conditional failure, rollback. Evidence fields say 'conceptual' on purpose."""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "scripts"))
from flow import Flow
f = Flow("cdk deploy — what a stack update actually does (conceptual)", level=3)
f.lane("dev", "developer laptop"); f.lane("cfn", "CloudFormation  (target account)"); f.lane("res", "resources")
f.start("run", "cdk deploy MyStack", lane="dev", evidence="conceptual")
f.action("synth", "synth → template.json + assets", lane="dev", detail="hash of each Lambda zip / Docker image")
f.data("assets", "write", "cdk-bootstrap S3 bucket", lane="res", fields=["key = asset hash", "body = zip / image"], evidence="conceptual")
f.action("cs", "create a change set\nagainst the deployed template", lane="cfn", detail="CreateChangeSet")
f.decision("empty", "change set has changes?", lane="cfn")
f.end("noop", "No changes — stack untouched", lane="dev", tone="ok")
f.action("exec", "execute the change set", lane="cfn", detail="ExecuteChangeSet")
f.data("stack", "update", "stack resources", lane="res", fields=["create / update / replace per resource", "replacement ⇒ new physical id"])
f.decision("ok", "every resource reached CREATE/UPDATE_COMPLETE?", lane="cfn")
f.action("rollback", "automatic rollback to the previous template", lane="cfn", detail="UPDATE_ROLLBACK_IN_PROGRESS")
f.end("failed", "UPDATE_ROLLBACK_COMPLETE — old stack restored,\nnew assets stay in the bucket", lane="dev", tone="err")
f.artifact("outputs", "stack Outputs", lane="dev", state="issued", contents="ApiUrl · TableName · …\nread by the next stack / your scripts")
f.end("done", "UPDATE_COMPLETE", lane="dev", tone="ok")
f.edge("run", "synth"); f.edge("synth", "assets", "upload"); f.edge("assets", "cs")
f.edge("cs", "empty"); f.edge("empty", "noop", "no", tone="ok"); f.edge("empty", "exec", "yes")
f.edge("exec", "stack"); f.edge("stack", "ok")
f.edge("ok", "rollback", "a resource failed", tone="err"); f.edge("rollback", "failed")
f.edge("ok", "outputs", "all complete"); f.edge("outputs", "done")
assert f.check() == [], f.check()
if __name__ == "__main__":
    f.render().save(os.path.join(os.path.dirname(__file__), "flow-deploy-conceptual.excalidraw"))
