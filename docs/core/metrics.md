---
layout: default
title: Metrics and alerting
nav_order: 16
parent: Core
---

# Metrics and alerting

The core provides a module named `metrics` that collects metrics from the nodes
and sends alerts to the Nethesis portal. The module is installed by the
`create-cluster` action.

The module includes the following services:

- [Prometheus](https://prometheus.io/)
- [Alertmanager](https://prometheus.io/docs/alerting/alertmanager/)
- [Grafana](https://grafana.com/)
- [alert-proxy](alert-proxy/README.md)

Key points:

- Single instance running on the leader node
- Monitors all cluster nodes automatically
- Removed if the leader node becomes a worker
- Prometheus: port 9091, requires HTTP basic authentication
- Alertmanager: port 9093, requires HTTP basic authentication
- The cluster `list-alerts` and `list-nodes` actions read the password from
  the module state, see [Local credentials](https://github.com/NethServer/ns8-metrics#local-credentials)
- alert-proxy: port 9095
- Grafana: port 3000 (disabled by default, enabled with Traefik route)

Configuration:

- Prometheus and Alertmanager configurations are recreated on Prometheus restart
- Module restarts on node addition/removal
- alert-proxy restarts on subscription change to send alerts to Nethesis portals

If a subscription is enabled, alerts are sent to Nethesis portals by default.

Please refer to the module [README](https://github.com/NethServer/ns8-metrics) for details on alert configuration and customization.

## User domain probes

Every node probes the providers of the user domains with an LDAP bind, as
the apps of that node do. The result is published through node_exporter,
so Prometheus scrapes it with the other node metrics.

- Command: `refresh-userdomain-metrics [internal|external]`, run by the node
  agent. Without argument it probes both locations.
- Schedule: every 2 minutes, by `refresh-userdomain-metrics.timer`.
  `node_exporter.service` wants the timer.
- Deadline: a run writes its files within 40 seconds. A provider that does
  not answer in time is reported as 0.
- Alerts: a single failed probe never raises an alert. One successful probe
  resets the count. After 2 or 3 failed probes, so 4 to 7 minutes after the
  failure, a provider down raises a warning, and a domain with no provider
  left raises a critical alert.
- Output: `userdomain-internal.prom` and `userdomain-external.prom` in the
  node_exporter textfile directory. The files are rewritten at every run, so
  removed domains disappear.

Series:

- `ns8_user_domain_provider_up{domain, location, provider, host, port}`: 1 if
  the bind works, 0 if not. `provider` is the module id for internal
  domains and the host for external ones.
- `ns8_user_domain_probe_timestamp_seconds{location}`: time of the last run.

Failures are logged by `journalctl -t refresh-userdomain-metrics`. The bind password is never logged.

Run a probe at once:

```text
runagent -m node refresh-userdomain-metrics
```

A wrong bind password cannot be saved: the bind is checked when an external
domain or provider is added or changed. If the password later changes or
expires on the remote server, the probe reports the provider as down. Update
the bind password of the domain to fix it.
