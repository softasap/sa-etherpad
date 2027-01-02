sa-etherpad
===========

[![Build Status](https://travis-ci.org/softasap/sa-etherpad.svg?branch=master)](https://travis-ci.org/softasap/sa-etherpad)

Ansible role that installs [Etherpad](https://etherpad.org) — the realtime
collaborative editor — from the upstream release archive under a dedicated
deploy user, provisions its node runtime (nvm per-user, the legacy default)
and wires a boot-persistent service unit (systemd, OpenRC for alpine).

Current etherpad line: **3.x** (upstream repo renamed
`ether/etherpad-lite` → `ether/etherpad`; the legacy role pinned the
2018-era 1.6.1 — 1.x/2.x are end of life, see "What changed in the port").
Etherpad 3.x requires node >= 24; the role default installs the current
LTS pin via nvm.

Example of usage (all parameters are optional)

Simple


```YAML
  roles:
    - {
        role: "sa-etherpad"
      }
```

Advanced:

```YAML

  roles:
    - {
        role: "sa-etherpad",

        deploy_user: "etherpad",

        options_create_etherpad_user: true,
        option_nodejs_install_with_nvm: true,

        etherpad_install_dir: /opt/etherpad,

        nvm_version: 0.42.0,
        nodejs_version: "26.15.1",
        option_nodejs_link_globally: false,
        option_integrate_w_bash: false,
        option_integrate_w_zsh: false,

        # production db wiring (default off, see below)
        option_create_etherpad_db: true,
        etherpad_db_type: postgres,
        etherpad_db_host: localhost,
        etherpad_db_port: 5432,
        etherpad_db_user: etherpad,
        etherpad_db: etherpad,

        # CHANGE before production use
        etherpad_admin_pwd: "change-me-strong-password"
      }

```


What changed in the port (legacy 1.6.1 → 3.5.0)
-----------------------------------------------

- **Versions bumped** (current upstream stable, verified live 2026-12-30):
  etherpad 1.6.1 → **3.5.0**, nvm 0.31.1 → **0.42.0**, node 6.9.2 →
  **26.15.1** (etherpad 3.x engines require node >= 24). Set
  `etherpad_version: ""`… well, don't: the version pin is deliberate so
  converge is deterministic; bump it explicitly when upstream releases.
- **Install layout**: release archives now unpack as
  `{{ etherpad_install_dir }}/etherpad-<version>` (upstream repo renamed to
  `ether/etherpad`). Dependencies install through upstream's own
  `bin/installDeps.sh` under `ETHERPAD_PRODUCTION=1`
  (`pnpm --recursive i --production`; pnpm is bootstrapped via npm when
  missing). The service starts the 3.x entrypoint
  (`pnpm run prod`, NODE_ENV=production, typescript via tsx — no separate
  build step for the server).
- **settings.json is now owned by the role** (`templates/etherpad/settings.json.j2`,
  modern 3.x key names). The legacy role never deployed one — etherpad
  silently fell back to the upstream template, and the postgres / admin
  password defaults below were dead. The port makes them real:
  - `option_create_etherpad_db` defaulted `true` in the legacy role but no
    task ever used it. It now renders the configured `etherpad_db_*` block
    into settings.json (drivers: postgres | mysql | mariadb | sqlite).
    Default is **false** so the out-of-the-box install boots on etherpad's
    bundled dirty db — the behavior the legacy role actually had. As in the
    legacy role, the role does NOT install a database server: provision one
    first (softasap `sa-mysql` / `sa-postgres` / `sa-mariadb` roles).
  - `etherpad_admin_pwd` default is now an explicit
    `change-me-strong-password` placeholder (the legacy default was a
    hardcoded "secret"). Tasks that render it run with `no_log`.
- **HTTP API auth**: settings pin `"authenticationMethod": "apikey"` — the
  1.x-style headless API path. The 3.x default (`sso`) requires OAuth
  client-credential JWTs and would break API/scripts usage. The
  auto-generated `APIKEY.txt` (in the release root) authenticates
  `/api/1.3.1/*` calls. Pads themselves stay open (1.x default), the admin
  account unlocks `/admin`.
- **Admin UI build is skipped** in this install profile: the production
  dependency install deliberately skips the dev toolchain (vite/playwright)
  that builds the `/admin` SPA. Pads, the HTTP API and socket.io work;
  `/admin` returns the unbuilt placeholder. Install dev deps and run
  `pnpm run build:etherpad` (or use upstream's docker image) if you need the
  admin UI.
- **Init detection upgraded**: the legacy /sbin/init probe (upstart era) is
  now a fallback; the `ansible_service_mgr` fact wins. Systemd everywhere
  except alpine, which gets an OpenRC unit under `/etc/init.d/etherpad`
  (supervise-daemon, logs to the legacy `etherpad_log_dir` layout). The
  dead upstart unit (`templates/etherpad/upstart.j2`) is dropped — no
  supported platform runs upstart any more.
- **Node via nvm, upgraded**: nvm 0.42, per-user install with home resolved
  via passwd (the legacy `~` probes broke under become), idempotence guard
  matches stdout+stderr (nvm 0.42 moved "is already installed." to stderr),
  Alpine gets the libstdc++/libatomic uplift the official node musl
  prebuilts need (GCC >= 13 prebuilts vs Alpine <= 3.18's libstdc++ 12).
  With `option_nodejs_install_with_nvm: false` the role uses whatever node
  the system provides — point it at the softasap `sa-node` role or make
  sure the distro ships node >= 24.
- Defaults `option_nodejs_link_globally`, `option_integrate_w_bash`,
  `option_integrate_w_zsh` remain accepted for interface compatibility with
  the legacy README example (they belong to the sa-node-nvm role, which
  honors them — this role forwards nothing).

Verification / test matrix
--------------------------

Molecule (libvirt): ubuntu2404, debian13, rocky9, alpine319 + a docker
scenario (ubuntu2404, ubuntu2604). The verifier does a real end-to-end HTTP
round-trip: creates a pad through etherpad's HTTP API with a unique
payload, reads it back through `getText`, asserts the content against the
control-side value, then restarts the service and proves the payload
survives (dirty-db persistence + node app boot).

```bash
poetry install
poetry run molecule test -s default   # full VM matrix (KVM/libvirt)
poetry run molecule test -s docker    # CI scenario
```


box-example
-----------

Standalone consumer demo (galaxy roles + plain ansible-playbook, no
prudentia): `init_galaxy.sh` pulls `sa-nginx` + `sa-etherpad` from galaxy,
`provision_box.sh` is env-driven (set `REMOTE_HOST`), `box.yml` installs
nginx + etherpad and wires an nginx reverse-proxy vhost (template in
`templates/nginx/`, also usable as a reference for your own vhost).
`bootstrap.sh` is the Python 3 host bootstrap.

Reverse proxy snippet (http, from `templates/nginx/nginx_http.conf.j2`):

```nginx
server {
    listen 80;
    server_name pad.example.com;

    location / {
        proxy_pass http://127.0.0.1:9001;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
    }
}
```

An ssl variant ships as `templates/nginx/nginx_ssl.conf.j2`.


Copyright and license
---------------------

Code licensed under the [BSD 3 clause] (https://opensource.org/licenses/BSD-3-Clause) or the [MIT License] (http://opensource.org/licenses/MIT).

Subscribe for roles updates at [FB] (https://www.facebook.com/SoftAsap/)
