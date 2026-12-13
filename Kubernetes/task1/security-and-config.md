# Topic 2: Container Hardening (Multi-stage + SecurityContext) & ConfigMap / Secret

## Concepts (memorise these)

### 1. Container & Pod SecurityContext
| Setting | Where | What it prevents |
|---|---|---|
| `runAsNonRoot: true` | Pod/Container | Refuses to start container if image runs as UID 0 (`root`) |
| `runAsUser: 10001` | Pod/Container | Runs process as explicit numeric UID (matches `USER 10001` in Dockerfile) |
| `allowPrivilegeEscalation: false` | Container | Blocks `setuid`/`sudo` binaries from gaining extra privileges |
| `readOnlyRootFilesystem: true` | Container | Blocks attackers from dropping malware or tampering with binaries on `/` |
| `capabilities.drop: ["ALL"]` | Container | Strips all Linux kernel capabilities (add back only what's strictly needed) |

> **Why numeric UID `10001` instead of `USER appuser`?**
> Kubelet validates `runAsNonRoot: true` before starting the container. If the Dockerfile says `USER appuser` (a name, not a number) and `runAsUser` isn't set, kubelet cannot verify whether `appuser` is UID 0 and rejects the Pod with `CreateContainerConfigError`.

### 2. ConfigMap vs Secret & Env Vars vs Volume Mounts
| Injection method | Auto-updates when ConfigMap/Secret changes? | Security note |
|---|---|---|
| `env` / `envFrom` | **No** — Pod must be restarted (`kubectl rollout restart`) | Secrets in env vars can leak via crash dumps, `/proc/1/environ`, or debug logs |
| Volume mount (`volumeMounts`) | **Yes** — kubelet syncs files automatically (~60s, unless `subPath` is used) | Better for secrets & live rotation; app just re-reads the file |

> **Important:** Kubernetes Secrets are only **base64-encoded**, NOT encrypted by default. Real protection requires **Encryption at Rest** in etcd + RBAC + external secret managers (HashiCorp Vault, AWS Secrets Manager + ESO).

---

## Lab (run from `Kubernetes/task1/`)

### 0. Build `v3` and compare image size with `v2`
```bash
# Build on primary node, then distribute to all nodes (works on multi-node minikube)
minikube image build -t task1-app:v3 .
minikube image save task1-app:v3 task1-v3.tar
minikube image load task1-v3.tar
rm task1-v3.tar

# Compare v2 (full python:3.15) vs v3 (multi-stage python:3.13-slim)
minikube ssh -- crictl images | grep task1
```
Apply all manifests (ConfigMap, Secret, Deployment, Service):
```bash
kubectl apply -f k8/
kubectl rollout status deploy/myapp
kubectl get po -o wide
```

### 1. Verify non-root + read-only root filesystem
```bash
POD=$(kubectl get pods -l app=myapp -o jsonpath='{.items[0].metadata.name}')

# 1a. Check UID/GID — should be uid=10001(appuser), NOT uid=0(root)
kubectl exec $POD -- id

# 1b. Try writing to /app — MUST fail with "Read-only file system"
kubectl exec $POD -- touch /app/hacked.txt

# 1c. Try writing to /tmp — succeeds because we mounted an emptyDir volume
kubectl exec $POD -- touch /tmp/ok.txt && echo "tmp is writable"
```

### 2. Verify ConfigMap + Secret injection
```bash
# Check /config endpoint (returns env vars from ConfigMap + confirms Secret file loaded)
kubectl exec $POD -- python -c "import urllib.request as u; print(u.urlopen('http://localhost:8000/config').read().decode())"

# Inspect mounted secret permissions (-L follows symlinks; shows -r--r----- 0440 because fsGroup adds group-read)
kubectl exec $POD -- ls -laL /etc/secrets/
```

### 3. Live update experiment (Env Var vs Mounted Volume)
Update BOTH the ConfigMap and Secret:
```bash
kubectl patch configmap myapp-config --type merge -p '{"data":{"APP_ENV":"production"}}'
kubectl patch secret myapp-secret --type merge -p '{"stringData":{"api-key":"demo-secret-key-v2-longer"}}'
```
Now wait ~60–90 seconds and hit `/config` again (WITHOUT restarting pods):
```bash
kubectl exec $POD -- python -c "import urllib.request as u; print(u.urlopen('http://localhost:8000/config').read().decode())"
```
**Observe:**
- `app_env` is **still `"staging"`** (env vars are frozen at container start).
- `api_key_length` **changed from `18` to `25`** (mounted Secret file updated automatically!).

Now trigger a rollout restart to pick up the ConfigMap env var:
```bash
kubectl rollout restart deploy/myapp
kubectl rollout status deploy/myapp
```

---

## Interview questions — answer in your own words below
1. Why is a multi-stage Dockerfile better for production than a single `FROM python:3.15` image?
2. Why should you use a numeric UID (`USER 10001`) instead of a username (`USER appuser`) when `runAsNonRoot: true` is set?
3. What breaks when you enable `readOnlyRootFilesystem: true`, and how do you fix it cleanly?
4. Why is mounting a Secret as a volume generally preferred over injecting it as an environment variable?
5. Are Kubernetes Secrets encrypted by default? How would you handle secrets in production? (Tie this to your Vault experience!)

### My answers
1. With multi-stage the image size will be smaller and helps with faster pulls and autoscaling/startup, less registry storage. It will have smaller attack surface.
2. The username will be present in /etc/passwd inside the image, but kubelet will not parse that file before starting the container. It only ready the image USER metadata — if it's a string (appuser), kubelet can't verify it isn't UID 0 (root) and rejects the Pod with CreateContainerConfigError.
3. Any process writing to the root filesystem will break. Log to stdout/stderr instead of files and mount to targeted writable emptyDir volumes like /tmp.
4. Injecting as an env might leak the secret through logs etc. Env vars can leak via crash dumps. Mounted secrets are auto-updated. Env vars are frozen at container start. Mounted secrets live in RAM, not in disk.
5. K8 secrets are base 64 encoded by default but not encrypted. I need to store the secrets in Vault and access when needed in deployment. Enable etcd encryption at Rest, restrict accessw via RBAC, and never commit plain secrets to Git. Use vault agent injector.
