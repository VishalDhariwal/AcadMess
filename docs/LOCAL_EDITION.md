# Running Acadmess locally

Acadmess Local runs the same FastAPI, PostgreSQL/pgvector data model, retrieval services, MCP tools, ingestion worker, and LibreOffice renderer as the hosted deployment. It is a separate deployment mode. It does not create a hosted workspace or send your local library to Acadmess cloud.

## Requirements

- macOS: Docker Desktop.
- Windows 11: Docker Desktop with WSL 2 enabled.
- Linux: Docker Engine and Docker Compose v2.
- Recommended: 4 CPU cores, 8 GB RAM minimum (16 GB recommended), and 10 GB free disk space. Large documents or heavy reranking may need more memory and disk.
- The first start downloads Docker images and BAAI/bge-base-en-v1.5 (and the configured local reranker) into persistent local storage. After download, embeddings and document processing run locally. Verify ARM64 support for the specific release before relying on it; x86-64 is the primary target.

Python, PostgreSQL, Node.js, `uv`, and document-processing libraries are installed in containers. The host needs Docker Compose and a browser.

## Start and open the local workspace

1. Download/extract the Acadmess repository archive or clone the repository.
2. On macOS/Linux run `./start.sh start`. On Windows run `./start.cmd start` from PowerShell or Command Prompt.
3. Wait for PostgreSQL, the web server, worker, and BGE model warm-up to complete. The launcher opens `http://localhost:8000`.
4. Choose **Get started** to open the Personal workspace. Acadmess creates the local workspace automatically. There is no registration, sign-in, or Acadmess account.

The dashboard port is bound to localhost. PostgreSQL has no host port. Keep `.env.local` private; it contains the database and session secrets. The default `start` command does not start a tunnel.

The launcher validates that both generated secrets are present exactly once in `.env.local`. Before starting the app, it brings up PostgreSQL and aligns the local database login password with that file using the database's local administrative connection. This also handles a password change against an existing data volume without deleting or recreating the volume. Run local Compose commands through the launcher; if invoking Compose manually, pass `--env-file .env.local` so interpolated database settings and container environment use the same values.

## Commands

| macOS/Linux | Windows PowerShell | Action |
|---|---|---|
| `./start.sh start` | `./start.cmd start` | Start services, warm the embedding model, and open the dashboard. |
| `./start.sh stop` | `./start.cmd stop` | Stop services and preserve data. |
| `./start.sh status` | `./start.cmd status` | Show Compose and web health. |
| `./start.sh update` | `./start.cmd update` | Pull the latest Local Edition images and restart services; app startup applies migrations. Back up first. |
| `./start.sh rebuild` | `./start.cmd rebuild` | Build the app and worker images from this checkout, then restart them. The existing database and uploaded files are preserved. |
| `./start.sh backup` | `./start.cmd backup` | Export PostgreSQL and uploaded source files under `backups/`. |
| `./start.sh reset` | `./start.cmd reset` | Permanently delete the DB volume, files, cache, and local secrets after typed confirmation. |

Backups contain the database and original uploaded files. Preserve `.env.local` separately to retain session and database secrets. The model cache can be downloaded again. Restore instructions should use a fresh start, restore SQL into PostgreSQL, and extract the storage archive into `local-data/storage` while Acadmess is stopped.

## Claude Desktop (local STDIO)

Open `http://localhost:8000` and choose **Get started** to initialize the Personal workspace. Then run `./start.sh claude-config local-owner@acadmess.invalid` or `./start.cmd claude-config local-owner@acadmess.invalid` and copy the generated `mcpServers` entry into Claude Desktop configuration. Restart Claude Desktop after saving. The STDIO server is scoped to the one local Personal workspace. Anyone with access to the local OS account and Docker daemon should be treated as trusted with the local database.

## ChatGPT and remote access

ChatGPT can use a remote MCP endpoint only when the user's ChatGPT account/workspace supports custom MCP connections. ChatGPT Cloud cannot connect to `localhost`. Local Edition starts without public exposure; the MCP gateway stays available inside the local Compose network.

### Permanent MCP URL with ngrok

Each user needs their own ngrok account and authtoken. The free plan assigns a persistent development domain to the account, so no domain setting is required.

1. Create a free account at [ngrok.com](https://ngrok.com) and retrieve its authtoken from the [ngrok dashboard](https://dashboard.ngrok.com/get-started/your-authtoken).
2. Open `http://localhost:8000/ui/connect`, paste the authtoken, and click **Connect**. Acadmess saves it under `local-data/` and starts the tunnel in the app process.
3. Copy the displayed `https://<assigned-domain>/mcp/` endpoint into ChatGPT once. The domain remains the same across restarts while you use the same ngrok account.

The ngrok agent must be running and your computer must be online whenever ChatGPT needs Acadmess. The tunnel targets only the MCP gateway, whose allowlist permits MCP and required OAuth routes; it does not expose the local UI, PostgreSQL, LibreOffice, admin APIs, or file-management routes. ngrok's free plan has usage limits and may show an interstitial warning for some browser requests.

`start` does not expose the app publicly by default. To connect a remote assistant, add an ngrok token at `http://localhost:8000/ui/connect`; Acadmess saves it and reconnects on future starts. Cloudflare Quick Tunnel remains available as an opt-in with `./start.sh tunnel-start` or `./start.cmd tunnel-start` when no ngrok token is configured.

### Cloudflare Quick Tunnel

If OpenAI Secure MCP Tunnel is available in your ChatGPT account and asks for a local target, target `http://localhost:8001`. This loopback-only port reaches the MCP/OAuth allowlist proxy; do not target port 8000. The gateway runs with Local Edition and should remain available.

- macOS/Linux: `./start.sh tunnel-start`, then `./start.sh tunnel-stop` when finished.
- Windows: `./start.cmd tunnel-start`, then `./start.cmd tunnel-stop` when finished.

The launcher prints the MCP endpoint ending in `/mcp/`. Open the local dashboard's **Integrations** page to copy the current pairing code, then enter it on the OAuth page opened by ChatGPT. The code expires after ten minutes and works once. The code authorizes only the local Personal workspace; no Acadmess account or password is used. ChatGPT still requires the user's own access and applicable workspace permissions. Tunnel traffic goes through `docker/local/mcp-gateway.conf`, which permits MCP and the required OAuth routes only; dashboard, uploads, admin APIs, and PostgreSQL are not routed. Stop the tunnel when it is not needed.

Retrieved passages are sent to the external LLM provider when it answers a query. Keep this in mind when choosing material and an external assistant, even though Acadmess files and embeddings stay local.

## Backups, reset, and privacy

Files and model weights are in the local `local-data/` directory. Database contents are in the isolated `acadmess-local` Compose volume. `backups/` contains exports created by the backup command. Reset permanently removes the local data volume, uploaded files, model cache, backup exports, and generated `.env.local`; it requires typing the full confirmation phrase. Do not delete Docker volumes manually unless you intend to remove the database.

Acadmess does not call Gemini or a paid embedding API in Local Edition. Docker image and model downloads contact their respective registries/model host. Optional remote LLM use transmits only the retrieved context and user query needed for that request.
