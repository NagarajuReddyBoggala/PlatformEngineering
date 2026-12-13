# Topic: Readiness & Liveness Probes

## Concept (memorise this table)

| | Readiness probe | Liveness probe |
|---|---|---|
| Question it asks | "Can you take traffic **right now**?" | "Are you **stuck/dead**?" |
| On failure | Marked `ready: false` in EndpointSlice (no traffic routed) | Container **restarted** by kubelet |
| Pod restarted? | No | Yes |
| Should check dependencies (DB/Redis)? | Yes (carefully) | **Never** - a DB outage would restart every pod => cascading failure |

> Third probe: `startupProbe` - for slow-starting apps. Liveness/readiness are disabled until it succeeds.

---

## Lab (run from `Kubernetes/task1/`)

### 0. Start & build
```bash
minikube start
minikube image build -t task1-app:v2 .      # single-node: builds image inside minikube
# Multi-node cluster? Build on every node (or save/load):
# minikube image build -t task1-app:v2 -n <node-name> .
# OR: minikube image save task1-app:v2 task1.tar && minikube image load task1.tar
kubectl apply -f k8/
kubectl get pods -w                         # watch READY go 0/1 -> 1/1, then Ctrl+C
```
**Q:** Why does READY show `0/1` for a few seconds even when STATUS is `Running`?

### 1. Readiness failure -> traffic removed, NO restart
Terminal A:
```bash
# Legacy Endpoints view — easiest to watch live because it only lists ready IPs:
kubectl get endpoints mysvc -w

# Modern EndpointSlice view — plain `get endpointslices` shows ALL IPs (ready and unready).
# Run this to inspect each endpoint's actual ready flag:
kubectl get endpointslices -l kubernetes.io/service-name=mysvc \
  -o jsonpath='{range .items[*].endpoints[*]}{.addresses[0]}{"  ready="}{.conditions.ready}{"\n"}{end}'
```
Terminal B - pick one pod and make it "unready":
```bash
POD=$(kubectl get pods -l app=myapp -o jsonpath='{.items[0].metadata.name}')
kubectl exec $POD -- python -c "import urllib.request as u; print(u.urlopen(u.Request('http://localhost:8000/toggle-ready', method='POST')).read())"
kubectl get pods            # that pod -> READY 0/1, RESTARTS still 0
kubectl describe pod $POD | grep -A3 "Readiness"
```
Watch Terminal A: that pod IP flips to `ready=false` (and vanishes from `get endpoints`). Toggle again -> back to `ready=true`.

> EndpointSlices keep unready pods with `conditions.ready: false`; kube-proxy only routes to ready ones. The old Endpoints API moves them to `notReadyAddresses`.

### 2. Liveness failure -> restart
Break liveness by pointing it at a path that doesn't exist:
```bash
kubectl patch deploy myapp --type=json -p='[{"op":"replace","path":"/spec/template/spec/containers/0/livenessProbe/httpGet/path","value":"/does-not-exist"}]'
kubectl get pods -w         # RESTARTS climbs every ~30s, eventually CrashLoopBackOff
kubectl describe pod <one-pod> | tail -15     # read the Events: "Liveness probe failed: HTTP probe failed with statuscode: 404"
```
Fix it:
```bash
kubectl apply -f k8/deployment.yml
```
**Q:** With `periodSeconds: 10` and `failureThreshold: 3`, how long until a restart?

### 3. Cleanup
```bash
kubectl delete -f k8/
```

---

## Interview questions - answer these in your own words below
1. Difference between readiness and liveness? What happens on each failure?
2. Why must liveness never check the database?
3. When do you need a startupProbe instead of a big `initialDelaySeconds`?
4. A pod is `Running` but gets no traffic. What do you check? (hint: READY column, endpoints, selector)
5. Why did we set a memory limit but no CPU limit?

### My answers
1. Readiness probe will check whether the pod ready to accept traffic. It checks DB/Redis etc dependency as part of it. On failure of readiness probe that particular pod endpoint will be unready in traffic endpoints.
 Liveness probe will check whether the process is alive or not. On failure of liveness probe the pod will be restarted.
2. We need database check to accept the traffic which should be part of readiness probe. Liveness check whether the pod is healthy or not. If database check happens in liveness probe and if database is down then pods will restarted continuosly causing a cascade failure.
3. We need startupProbe when the app takes long time to start. initialDelaySeconds will always wait for that particualar amount of time , even when app has started. With startupProbe it will check and when app is ready it will continue with liveness and readiness probe.
4. We should check the READY column. Then endpointslice and check the ready is true or not. Then the pod vs service labels mismatch. THen targetport and container listening port. Then the network interface of app. Then the NetworkPolicy. 
5. The memory limit will trigger OOM kills and protects the node and sibling pods from running out of RAM. Memory is incompressible.
 CPU is compressible. requests guarantee the fair share under contention while limits enforce hard CFS quotas that throttle your app even when the node has spare CPU causing p99 latency spikes.
