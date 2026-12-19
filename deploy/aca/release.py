"""Update only the images on the two existing ArxFeed resources, using Azure CLI OIDC."""
import copy
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.request

SUB = os.environ["AZURE_SUBSCRIPTION_ID"]
ROOT = f"https://management.azure.com/subscriptions/{SUB}/resourceGroups/paperflow-rg/providers/Microsoft.App"
REGISTRY = "paperflowe716498df1.azurecr.io"
API = "containerApps/paperflow"
JOB = "jobs/paperflow-daily-jp"
VERSION = "2024-03-01"


def arm(resource, body=None):
    args = ["az", "rest", "--method", "patch" if body else "get", "--url",
            f"{ROOT}/{resource}?api-version={VERSION}", "--only-show-errors", "-o", "json"]
    with tempfile.NamedTemporaryFile(mode="w", suffix=".json") as payload:
        if body:
            json.dump(body, payload)
            payload.flush()
            args += ["--headers", "Content-Type=application/json", "--body", "@" + payload.name]
        result = subprocess.run(args, text=True, capture_output=True, timeout=100)
    if result.returncode:
        codes = re.findall(r'["\x27]code["\x27]:\s*["\x27]([\w.]+)', result.stderr)
        print(resource, "Azure request failed", codes[:2], flush=True)
        raise RuntimeError("Azure CLI request failed: " + str(codes or re.findall(r"[(]([A-Za-z]+)[)]", result.stderr)[:2]))
    return json.loads(result.stdout or "{}").get("properties", {}) if "/executions" not in resource else json.loads(result.stdout)


def container(p):
    c, = p["template"]["containers"]
    if not c["image"].startswith(REGISTRY + "/paperflow:"):
        raise RuntimeError("Unexpected image repository")
    return c


def patch(target, old, image):
    template = copy.deepcopy(old["template"])
    template["containers"][0]["image"] = image
    template.pop("revisionSuffix", None)
    print("Updating", target, image, flush=True)
    arm(target, {"properties": {"template": template}})
    for _ in range(48):
        time.sleep(5)
        p = arm(target)
        if p["provisioningState"] == "Failed":
            raise RuntimeError("Provisioning failed")
        if p["provisioningState"] == "Succeeded" and container(p)["image"] == image:
            if target == JOB:
                for k in ("scheduleTriggerConfig", "replicaTimeout", "replicaRetryLimit"):
                    if p["configuration"][k] != old["configuration"][k]:
                        raise RuntimeError("Worker schedule changed")
            else:
                for k in ("minReplicas", "maxReplicas"):
                    if p["template"]["scale"].get(k) != old["template"]["scale"].get(k):
                        raise RuntimeError("Scaling configuration changed")
            print(target, "provisioned", flush=True)
            return
    raise TimeoutError(target)


def check():
    for _ in range(8):
        try:
            with urllib.request.urlopen("https://arxfeed.vercel.app/api/v1/archive", timeout=40) as r:
                count = json.load(r)["indexed"]
                if count > 0:
                    print("Verified public archive:", count, flush=True)
                    return
        except (OSError, ValueError, KeyError):
            pass
        time.sleep(5)
    raise RuntimeError("Archive unavailable")


def main():
    image = os.environ["RELEASE_IMAGE"]
    if not re.fullmatch(re.escape(REGISTRY) + r"/paperflow:git-[0-9a-f]{40}", image):
        sys.exit("Invalid release image")
    account = json.loads(subprocess.check_output(["az", "account", "show", "-o", "json"]))
    if account["id"] != SUB or account["name"] != "Azure for Students":
        sys.exit("Wrong subscription")
    plan = json.loads(subprocess.check_output(["az","rest","--url",
        f"https://management.azure.com/subscriptions/{SUB}?api-version=2022-12-01","-o","json"]))
    if plan["subscriptionPolicies"]["spendingLimit"] != "On" or plan["state"] != "Enabled":
        sys.exit("Student spending limit is not enabled")
    old = {t:arm(t) for t in (API,JOB)}
    for target,p in old.items():
        if p["provisioningState"] != "Succeeded":
            sys.exit("Resource is not ready: " + target)
        container(p)
    if old[JOB]["configuration"]["triggerType"] != "Schedule":
        sys.exit("Unexpected worker configuration")
    if any(r["properties"]["status"] in ("Running","Processing","Pending")
           for r in arm(JOB+"/executions")["value"]):
        sys.exit("Worker busy. Re-run after it finishes.")
    changed = []
    try:
        for target in (API, JOB):
            if container(old[target])["image"] != image:
                changed.append(target)
                patch(target, old[target], image)
            if target == API:
                check()
        print("Both services verified. No daily run triggered.")
    except Exception:
        for target in reversed(changed):
            try:
                if container(arm(target))["image"] == image:
                    patch(target, old[target], container(old[target])["image"])
            except Exception:
                print("Manual rollback required:",target,flush=True)
        raise


if __name__ == "__main__":
    main()
