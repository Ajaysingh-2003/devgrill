# Production images

| Image                      | Dockerfile                          | Runs                                                                                  |
| -------------------------- | ----------------------------------- | ------------------------------------------------------------------------------------- |
| `devgrill/platform:local`  | `platform.Dockerfile`               | the API, the worker, the gateway and the migrate/seed job (one image, a command each) |
| `devgrill/web:local`       | `web.Dockerfile` (target `runtime`) | the Next.js standalone server                                                         |
| `devgrill/web-tools:local` | `web.Dockerfile` (target `tools`)   | Better Auth's schema migration                                                        |

They are built from the repo root by `just prod-up`. CI builds and scans them (the `images` job in `.github/workflows/ci.yml`).

None of them contains a secret: `.env` is excluded from the build context (`.dockerignore`) and is read by compose at run time.

## Behind a TLS-intercepting proxy

On a network that re-signs TLS (here, Cisco Umbrella), `pnpm install` inside the web build fails with `UNABLE_TO_GET_ISSUER_CERT_LOCALLY`. Give the build the proxy's root CA as a build secret: it is used for the install and never kept in a layer.

1. Export the root from Windows to `infra/docker/extra-ca.pem` (git-ignored):
   ```powershell
   $c = Get-ChildItem Cert:\LocalMachine\Root | Where-Object Subject -like "*Cisco Umbrella Root CA*"
   Export-Certificate -Cert $c -FilePath infra\docker\extra-ca.der -Type CERT
   openssl x509 -inform der -in infra/docker/extra-ca.der -out infra/docker/extra-ca.pem   # Git Bash
   ```
2. `just prod-up` passes it as `--secret id=extra_ca`.
   - Without the file, an empty one is used and the build runs as on CI.
   - PyPI and the container registries aren't intercepted here, so the Python image needs nothing extra.
