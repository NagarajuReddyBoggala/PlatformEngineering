# Topic 3: ClusterIP Service + Ingress (L7 Routing)

## Why we moved away from `NodePort`
- **`NodePort`** opens a high port (`30000-32767`) on **every node** in the cluster. It is L4 (TCP/UDP) only — no hostname routing, no path routing, no TLS termination, and hard to manage at scale.
- **`ClusterIP`** (default) exposes the Service **only inside the cluster** on a virtual IP. External traffic cannot hit it directly.
- **`Ingress`** sits at the edge (L7 HTTP/HTTPS) and routes external requests to internal `ClusterIP` Services based on **hostname** (`Host` header) and **URL path**, and handles **TLS termination**.
- **Two parts are required:**
  1. **Ingress resource** (`k8/ingress.yml`) — just a YAML rule stored in etcd. By itself, it does nothing.
  2. **Ingress Controller** (e.g., `ingress-nginx`, Traefik, Envoy, AWS ALB Controller) — a running reverse proxy pod that watches `Ingress` + `EndpointSlice` objects and dynamically updates its routing config.
- **Important production note:** `ingress-nginx` routes traffic **directly to Pod IPs** (from `EndpointSlices`), bypassing `kube-proxy` / ClusterIP iptables/IPVS rules. That avoids an extra network hop and preserves client-side L7 load balancing (keep-alive, retries, sticky sessions).
- **Modern evolution:** Kubernetes **Gateway API** (`GatewayClass`, `Gateway`, `HTTPRoute`) is the successor to Ingress — it avoids vendor-specific annotations and separates infra ownership (Gateway) from app-team routing (HTTPRoute).

---

## Hands-on Lab (15–20 mins on macOS Minikube)

### Step 1: Enable the NGINX Ingress Controller addon
```bash
minikube addons enable ingress
kubectl get pods -n ingress-nginx -w
```
Wait until `ingress-nginx-controller-...` is `1/1 Running` (press `Ctrl+C` once Ready).

### Step 2: Switch `mysvc` to `ClusterIP` and create the Ingress
> If `kubectl apply` complains about removing `nodePort` on an existing `NodePort` Service, delete and recreate the service (`kubectl delete svc mysvc && kubectl apply -f k8/svc.yml`).

```bash
kubectl apply -f k8/svc.yml
kubectl apply -f k8/ingress.yml
kubectl get svc,ingress,ingressclass
```
Verify:
- `mysvc` now has `TYPE: ClusterIP` and `EXTERNAL-IP: <none>`.
- `myapp-ingress` has `CLASS: nginx` and `HOSTS: myapp.local`.

### Step 3: Test L7 Host-based Routing
On macOS with the minikube Docker driver, test directly against the node's port 80 via `minikube ssh`:

```bash
# 1. Matching Host header -> routed to mysvc pods (200 OK)
minikube ssh -- curl -i -H "Host: myapp.local" http://localhost/

# 2. Check /config through Ingress
minikube ssh -- curl -s -H "Host: myapp.local" http://localhost/config

# 3. Missing/wrong Host header -> 404 Not Found from nginx (proves L7 host matching!)
minikube ssh -- curl -i http://localhost/
```

*(Optional — from your Mac terminal directly using `minikube tunnel`: run `minikube tunnel` in a separate terminal, then `curl -i -H "Host: myapp.local" http://127.0.0.1/`.)*

### Step 4: Inspect how Ingress Controller actually routes traffic
Check the upstream pods and generated config inside the NGINX controller:
```bash
kubectl describe ingress myapp-ingress
kubectl logs -n ingress-nginx deploy/ingress-nginx-controller --tail=20
```
Notice the log lines show your requests being forwarded directly to **Pod IPs (`10.244.x.x:8000`)**, not the `ClusterIP`!

---

## Interview Questions (Answer tomorrow — no rush tonight!)

1. **ClusterIP vs NodePort vs LoadBalancer vs Ingress:** Explain the difference and why production apps usually use `ClusterIP` + `Ingress` instead of giving every microservice its own `LoadBalancer` Service.
2. **Ingress Resource vs Ingress Controller:** You apply a valid `Ingress` YAML, `kubectl get ingress` shows it exists, `mysvc` has healthy pods, yet external requests fail or never reach your app. What are the top 3 things you check?
3. **Why does `ingress-nginx` send traffic to Pod IPs instead of the Service's `ClusterIP`?** What happens to a request when a Pod fails its `readinessProbe`?
4. **TLS Termination at Ingress:** How do you serve HTTPS for `myapp.local` in Kubernetes? Where is the TLS certificate stored, and how is it kept renewed in production?
5. **Ingress vs Gateway API:** Why did the Kubernetes community introduce Gateway API when Ingress already existed?


1. ClusterIp is internal only. Nodeport is 30000-32767 on every node and ingess is l7.
ClusterIP is used for internal K8 accessibility but it cannot be accessed outside the K8 cluster. While NodePort opens a high port in 30000 - 32767 which will be opened on every node. Nodeport internally uses ClusterIP again. LB cannot be used as a multi-service router. It is one publice IP service for 1 LB, not for multiple deployments with path routing. 

ClusterIP + ingress in prod because of Cose and consolidation - 1 external LB + 1 public IP for the ingress controller serving dozens of microservices , with centralized TLS.



2. Ingress resource is a manifest of kind: Ingress stored in etcd. Ingress controller is the running reverse-proxy pod that watches those rules.
Controller & IngressClass. Routing and backend match, Front door & Controller logs.

3. ingress-nginx will handle the L7 traffic routing. ingress-nginx bypasses kube-proxy/ClusterIP because ClusterIP is L4 (per-TCP-connection) — bypassing it allows L7 per-request load balancing (critical for HTTP/2 & gRPC keep-alive), HTTP retries, sticky sessions, and skips an extra iptables/conntrack hop. It uses EndpointSlice for the pod IPs. This will be having the pod status whether it is ready or not internally. So ingress-nginx will keep track of the ready pods and sends traffic to only healthy and ready pods even when one pod fails with readinessprobe.

4. TLS can be terminated at ingress. To server https for myapp.local we need to generate the certs using DNS defined to this maybe using certmanager. Certs are stored in k8 secret of type kubernetes.io/tls in the same namespace as the ingress. cert-manager watches a Certificate (or Ingress annotation), requests/renews certs from Let's Encrypt (ACME HTTP-01/DNS-01) or Vault PKI before expiry, updates that kubernetes.io/tls Secret, and ingress-nginx hot-reloads it with zero downtime.

5. Kills annotation hell: Ingress only standardized basic host/path/TLS; everything else (canary splits, header routing, timeouts, rewrites) needed vendor-specific annotations (nginx.ingress.kubernetes.io/...). Gateway API makes these first-class typed fields.
Role separation (Platform vs App teams): Splits into GatewayClass (infra), Gateway (Platform/SRE owns listeners, ports, TLS), and HTTPRoute (App devs own paths/weights).
Beyond HTTP: Natively supports gRPC, TCP, UDP, TLS passthrough, weighted traffic splitting, and cross-namespace routing.