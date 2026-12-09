# splunk-onboarding-toolkit

[![CI](https://github.com/Kiranmai-Splunk/splunk-onboarding-toolkit/actions/workflows/ci.yml/badge.svg)](https://github.com/Kiranmai-Splunk/splunk-onboarding-toolkit/actions/workflows/ci.yml)

Define a new Splunk data source once in YAML, then **lint** it against onboarding best practices, **render** `inputs.conf` / `props.conf` / `transforms.conf`, and **dry-run** line breaking, timestamp recognition and field extractions against a sample log — before anything reaches an indexer.

> Representative portfolio project. Written independently with synthetic data; it contains no employer or client code, configuration or data.

## Business problem

Most "missing data" and "wrong time" tickets in Splunk trace back to onboarding: events merged or split incorrectly, timestamps guessed instead of declared, extractions that never match, or noisy events that burn license. Catching these on a laptop is faster and cheaper than fixing them after data is indexed (indexed data cannot be re-parsed without re-ingesting it).

## What it does

| Command | Purpose |
|---|---|
| `onboard lint spec.yaml` | Flags missing or risky parsing settings (`SHOULD_LINEMERGE=true`, no `TIME_FORMAT`/`TIME_PREFIX`/`MAX_TIMESTAMP_LOOKAHEAD`, `LINE_BREAKER` without a capture group, invalid regex, extractions without named groups, malformed `SEDCMD`, invalid index names). Exit code 1 on errors, so it can gate a CI pipeline. |
| `onboard render spec.yaml --out build/` | Writes a deployable app skeleton: `build/<app>/local/{inputs,props,transforms}.conf`, including nullQueue routing and `SEDCMD` masking. |
| `onboard dryrun spec.yaml <sourcetype> sample.log` | Approximates the parsing pipeline on a sample: event count, events dropped to nullQueue, truncation, timestamp parse rate and per-extraction hit rate. Fails below `--min-ts-rate` (default 99%). |

```
spec.yaml ──► lint ──► render ──► <app>/local/*.conf ──► deployment server / deployer
     │
     └──► dryrun (sample.log) ──► parse report
```

## Quick start

```bash
git clone https://github.com/Kiranmai-Splunk/splunk-onboarding-toolkit.git
cd splunk-onboarding-toolkit
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

onboard lint specs/example_app.yaml
onboard dryrun specs/example_app.yaml acme:firewall samples/acme_fw.log
onboard render specs/example_app.yaml --out build
pytest -q
```

Sample output:

```
sourcetype: acme:app:json
  events:            3
  dropped (null):    1
  truncated:         0
  timestamp parsed:  3/3 (100%)
```

## Spec format

```yaml
app: TA-acme-onboarding
sourcetypes:
  - name: acme:firewall
    index: netfw
    monitor: /var/log/remote/fw/*.log
    line_breaker: '([\r\n]+)'
    time_prefix: '^'
    time_format: '%b %d %H:%M:%S'
    max_timestamp_lookahead: 16
    truncate: 4096
    tz: UTC
    extractions:
      - name: fw_action
        regex: 'action=(?<action>\w+)'
    drop_regex: 'action=heartbeat'      # optional → nullQueue
    masks:                              # optional → SEDCMD
      - name: mask_ssn
        sed: 's/\d{3}-\d{2}-\d{4}/XXX-XX-XXXX/g'
```

See [`specs/example_app.yaml`](specs/example_app.yaml) for a JSON application log and a syslog firewall feed.

## Tech stack

Python 3.9+, PyYAML, pytest, GitHub Actions. No Splunk instance needed.

## Security considerations

- Sample data is synthetic: RFC 5737 documentation IPs, test card number 4111…, fictional hostnames.
- The spec supports `SEDCMD` masking so sensitive values are removed at index time, not at search time.
- No credentials are read or stored; the tool only reads YAML and log files you point it at.

## Limitations

- `dryrun` approximates Splunk parsing with Python regex and `strptime`. Splunk-specific `TIME_FORMAT` tokens such as `%3N` are mapped to `%f`; time zone handling, `DATETIME_CONFIG`, `INDEXED_EXTRACTIONS` and `EVAL-` are not modelled. Always confirm with `btool` and a test index.
- PCRE-only regex features that Python's `re` lacks will be reported as invalid.

## Roadmap

- `transforms.conf` `REPORT-` extractions and lookups
- `btool`-style diff against an existing app
- Generate a CIM field-alias stanza from a field map

## License

MIT — see [LICENSE](LICENSE).
