"""Build a Container Apps REST payload in memory. Never log the result."""


def application(environment_id, domain, identity_id, image, database_url, key):
    def container(name, port, cpu, memory):
        probe = {"tcpSocket": {"port": port}} if name == "web" else {
            "httpGet": {"port": port, "path": "/ready"}
        }
        return dict(name=name, image=image, resources=dict(cpu=cpu, memory=memory),
                    probes=[dict(type="Startup", periodSeconds=5, failureThreshold=36, **probe),
                            dict(type="Readiness", periodSeconds=10, **probe)])

    api = container("web", 3000, 1.0, "2Gi")
    api["command"] = ["/bin/bash", "-ec", """
alembic upgrade head
uvicorn main:app --host 127.0.0.1 --no-access-log &
api=$!
trap 'kill "$api" "${web:-$api}" 2>/dev/null || true' EXIT TERM INT
for i in {1..60}; do
    kill -0 "$api"
    if python -c 'import urllib.request; urllib.request.urlopen("http://127.0.0.1:8000/ready", timeout=2)' 2>/dev/null; then break; fi
    sleep 1
done
cd /web
node node_modules/next/dist/bin/next start -H 0.0.0.0 &
web=$!
wait -n
exit 1
"""]
    api["env"] = [
        dict(name="GUEST_PREVIEW", value="0"),
        dict(name="CATALOG_FEED", value="1"),
        dict(name="DATABASE_URL", secretRef="database-url"),
        dict(name="PAPERFLOW_KEY", secretRef="paperflow-key"),
        dict(name="ORIGIN", value="https://arxfeed.vercel.app"),
    ]
    return dict(
        location="eastasia",
        identity=dict(type="UserAssigned", userAssignedIdentities={identity_id: {}}),
        properties=dict(
            environmentId=environment_id, workloadProfileName='Consumption',
            configuration=dict(
                activeRevisionsMode="Single",
                ingress=dict(external=True, targetPort=3000, allowInsecure=False,
                             traffic=[dict(latestRevision=True, weight=100)]),
                registries=[dict(server=image.split("/")[0], identity=identity_id)],
                secrets=[dict(name="database-url", value=database_url),
                         dict(name="paperflow-key", value=key)],
            ),
            template=dict(containers=[api], scale=dict(
                minReplicas=0, maxReplicas=1,
                rules=[dict(name="http", http=dict(metadata={"concurrentRequests": "10"}))],
            )),
        ),
    )
