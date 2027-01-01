"""No report data, credentials or API response bodies in Actions logs."""
import datetime as dt
import json
import os
import sys
import time
import urllib.error
import urllib.request as http

WORKSPACE = "59bb26c5-186d-4506-9d77-db7fcfb89fa1"
PROJECT = "3c271fa6-9b93-4951-a497-9f742e51b82c"
ENV = "f72e98bd-5028-4cec-9a0a-6b1b5f2a158b"
SERVICE = "37ae2db7-f6f8-4f85-aca1-3282fd2a393e"
RELEASE = "8ab098ad-bd48-4918-bbfc-fca6d9db7d48"
SITE = "https://geodrishti-majuli-production.up.railway.app"
END = dt.date(2027, 2, 5)


class NoRedirect(http.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def request(url, headers=None, data=None):
    req = http.Request(url, data=data, headers=headers or {})
    req.add_header("User-Agent", "GeoDrishti-Majuli/1.0 (GitHub Actions service monitor)")
    try:
        with http.build_opener(NoRedirect).open(req, timeout=30) as response:
            return json.load(response)
    except urllib.error.HTTPError as err:
        body = err.read(2048).lower()
        for marker in (b"cloudflare", b"invalid api key", b"permission denied",
                       b"not authorized", b"unauthorized", b"authentication", b"forbidden",
                       b"insufficient", b"jwt", b"invalid token", b"not allowed"):
            if marker in body:
                print("API diagnostic:", marker.decode())
        raise


def api(query, **variables):
    data = request("https://backboard.railway.com/graphql/v2", {
        "Authorization": "Bearer " + os.environ["RAILWAY_WORKSPACE_TOKEN"],
        "Content-Type": "application/json",
    }, json.dumps(dict(query=query, variables=variables)).encode())
    if data.get("errors"):
        print("Railway rejected operation", query.split()[1].split("(")[0])
        raise ValueError("GraphQL error")
    return data["data"]


def status():
    result = api("""query Pilot($p:String!, $s:String!, $e:String!) {
        project(id:$p){id subscriptionType workspace{id plan customer{
          id isTrialing trialDaysRemaining hasExhaustedFreePlan
        }}}
        serviceInstance(serviceId:$s, environmentId:$e){
          latestDeployment{id status serviceId environmentId}
        }
    }""", p=PROJECT, s=SERVICE, e=ENV)
    project = result["project"]
    workspace = project["workspace"]
    deploy = result["serviceInstance"]["latestDeployment"]
    if (project["id"], workspace["id"]) != (PROJECT, WORKSPACE):
        raise ValueError("Wrong deployment scope")
    if deploy is None:
        # A stopped service can lose its latest-deployment pointer.
        deploy = api("""query Original($id:String!){
            deployment(id:$id){id status serviceId environmentId}
        }""", id=RELEASE)["deployment"]
    if (deploy["serviceId"], deploy["environmentId"]) != (SERVICE, ENV):
        raise ValueError("Wrong service scope")
    print("Plan:", workspace["plan"], "subscription:", project["subscriptionType"],
          "trial days:", workspace["customer"]["trialDaysRemaining"], "deployment:", deploy["status"])
    return workspace, project["subscriptionType"], deploy


def health():
    if request(SITE + "/health/") != {"status": "ok"}:
        raise ValueError("Unexpected health response")
    print("GeoDrishti health endpoint passed.")


def reviewer_route():
    try:
        request(SITE + "/admin/api/floodreport/handover/")
    except urllib.error.HTTPError as exc:
        if exc.code == 302 and exc.headers.get("Location", "").startswith(
                "/admin/login/?next=/admin/api/floodreport/handover/"):
            print("Reviewer queue requires authentication as expected.")
            return
        raise
    raise ValueError("Missing reviewer login redirect")


def retire_token():
    tokens = api("""query TemporaryKey($id:String!) {
        workspaceApiTokens(workspaceId:$id,first:100){
            edges{node{id name workspaceId displayToken}}
        }
    }""", id=WORKSPACE)["workspaceApiTokens"]["edges"]
    matching = [edge["node"] for edge in tokens
                if edge["node"]["workspaceId"] == WORKSPACE
                and edge["node"]["name"] == "GeoDrishti Free transition - remove after trial"
                and edge["node"]["displayToken"].endswith(os.environ["RAILWAY_WORKSPACE_TOKEN"][-4:])]
    if len(matching) != 1:
        raise ValueError("Check temporary token scope")
    result = api("""mutation RemoveTemporaryKey($id:String!, $workspace:String!) {
        workspaceApiTokenDelete(id:$id, workspaceId:$workspace)
    }""", id=matching[0]["id"], workspace=WORKSPACE)
    if result["workspaceApiTokenDelete"] is not True:
        raise ValueError("Token cleanup failed")
    print("Temporary transition token revoked.")


def action(workspace, subscription, deployment):
    customer = workspace["customer"]
    if subscription == "trial" and workspace["plan"] in ("HOBBY", "FREE"):
        if customer["isTrialing"] is True:
            return "monitor"
        if customer["isTrialing"] is False and customer["trialDaysRemaining"] == 0:
            return "free"
        raise ValueError("Ambiguous expiry")
    if workspace["plan"] != "FREE" or subscription != "free":
        raise ValueError("Unexpected plan")
    if customer["isTrialing"] is True:
        return "monitor"
    if customer["isTrialing"] is not False:
        raise ValueError("Unknown trial state")
    if customer["hasExhaustedFreePlan"]:
        raise ValueError("Free allowance exhausted")
    if deployment["status"] == "REMOVED" and deployment["id"] == RELEASE:
        return "recover"
    return "monitor"


def railway(today):
    if today > END:
        health()
        return reviewer_route()
    final_check = today == END and dt.datetime.now(dt.timezone.utc).hour >= 17
    if not os.environ.get("RAILWAY_WORKSPACE_TOKEN"):
        raise ValueError("Transition token unavailable")
    workspace, sub, deployment = status()
    if final_check:
        try:
            if (workspace["plan"] != "FREE" or sub != "free"
                    or workspace["customer"]["isTrialing"] is not False):
                raise ValueError("Free transition unconfirmed")
            action(workspace, sub, deployment)
            health()
            return reviewer_route()
        finally:
            retire_token()
    task = action(workspace, sub, deployment)
    if task == "free":
        result = api("""mutation FreeOnly($id:String!) {
            customerCreateFreePlanSubscription(id:$id)
        }""", id=workspace["customer"]["id"])
        if result["customerCreateFreePlanSubscription"] is not True:
            raise ValueError("Free plan not confirmed")
        time.sleep(8)
        workspace, sub, deployment = status()
        task = action(workspace, sub, deployment)
        if sub != "free" or task == "free":
            raise ValueError("Check plan transition")
    if task == "recover":
        api("""mutation RestorePilot($id:String!) {
            deploymentRedeploy(id:$id,usePreviousImageTag:true){id}
        }""", id=RELEASE)
        print("Requested redeployment of the original pilot image on Free.")
        for _ in range(8):
            time.sleep(12)
            try:
                health()
                return reviewer_route()
            except (urllib.error.URLError, TimeoutError):
                continue
        raise ValueError("Deployment did not become ready")
    if deployment["status"] not in ("SUCCESS", "SLEEPING"):
        raise ValueError("Check service in Railway")
    if deployment["status"] == "SUCCESS" or sub == "free":
        health()
        reviewer_route()
    else:
        print("Normal sleep. No restart requested.")


if __name__ == "__main__":
    try:
        railway(dt.datetime.now(dt.timezone.utc).date())
    except Exception as exc:
        if type(exc) is ValueError and str(exc) in {
            "Free plan not confirmed", "Check plan transition", "Unexpected plan",
            "Free allowance exhausted", "Free transition unconfirmed",
            "Unexpected health response", "Missing reviewer login redirect",
            "Deployment did not become ready", "Check service in Railway",
            "Transition token unavailable", "Token cleanup failed", "Ambiguous expiry",
        }:
            print("::error::", str(exc))
        print("::error::Check failed:", sys.argv[1], type(exc).__name__, getattr(exc, "code", ""))
        sys.exit(1)
