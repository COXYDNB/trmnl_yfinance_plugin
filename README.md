# TRMNL Market Sector Plugin (yfinance + Webhook)

![TRMNL Market Sector Plugin](preview.PNG)

A small HTTP service that serves **global** sector performance data from yfinance and pushes it to TRMNL via **Webhook** every 10 minutes. It uses iShares Global sector ETFs (and REET for Real Estate), with MSCI World (URTH) as the benchmark. You can run it on your LAN—TRMNL never needs to reach your server; your app pushes data out to TRMNL.

## Install

```bash
pip install -r requirements.txt
```

## Run

```bash
python app.py
```

The app starts the Flask server and a background thread that fetches sector data and POSTs it to your TRMNL Private Plugin webhook every 10 minutes. No public URL or tunnel is required.

By default the server listens on `0.0.0.0:5000`. Override the port with the `PORT` environment variable:

```bash
PORT=8000 python app.py
```

## Docker (Gunicorn)

The app runs as a Docker container with Gunicorn. Build and run on Ubuntu (or any host with Docker):

```bash
docker build -t trmnl-sectors .
docker run -d --restart unless-stopped -p 5000:5000 \
  -e TRMNL_PLUGIN_UUID=your-plugin-uuid \
  --name trmnl-sectors trmnl-sectors
```

To expose on a different host port (e.g. 8000), use `-p 8000:5000`.

**Required:** `TRMNL_PLUGIN_UUID` (your plugin's Webhook UUID from TRMNL). Optional: `WEBHOOK_INTERVAL_MINUTES`, `CACHE_TTL_MINUTES`, `PORT` (default 5000). Logs go to stdout/stderr.

## TRMNL plugin setup (Webhook)

1. In TRMNL: **Plugins** → **Private Plugin** → create or edit a plugin.
2. Set **Strategy** to **Webhook** (not Polling).
3. Save the plugin so TRMNL generates a Webhook URL. The URL includes your Plugin Setting UUID.
4. Set the `TRMNL_PLUGIN_UUID` environment variable to that UUID (see [Environment variables](#environment-variables-optional) below). **Required** — the app skips webhook pushes if it is not set.
5. **Edit Markup**: Use Liquid over the webhook payload. The app sends `merge_variables` with `updated` and `sectors` at the root, so you can use:

   ```liquid
   <div>Sectors as of {{ updated }}</div>
   {% for s in sectors %}
   <div>{{ s.name }} ({{ s.symbol }}): {{ s.price }} daily {{ s.daily_change }}% / month {{ s.monthly_change }}%</div>
   {% endfor %}
   ```

6. Add the plugin to a playlist. Once the app is running, it will push fresh data every 10 minutes.

## Endpoints

| Path      | Description |
|-----------|--------------|
| `GET /`   | Same as `/sectors`. |
| `GET /sectors` | Returns sector performance JSON (cached). Useful for local checks or if you later switch to Polling. |
| `GET /health`  | Returns `{"ok": true}` for deployment health checks. |

## Environment variables

| Variable             | Required | Default | Description |
|----------------------|----------|---------|-------------|
| `TRMNL_PLUGIN_UUID`  | **Yes**  | —       | Your Private Plugin's Webhook UUID from TRMNL. |
| `PORT`               | No       | `5000`  | Port the server listens on. |
| `WEBHOOK_INTERVAL_MINUTES` | No | `10` | How often (minutes) to push sector data to TRMNL. TRMNL allows up to 12 webhook calls per hour; 10 minutes = 6/hour. |
| `CACHE_TTL_MINUTES`  | No       | `10`    | How long (minutes) to cache sector data before refetching from yfinance when pushing. |

## Data source

Sector performance is derived from yfinance using **global sector ETFs**: IXN (Technology), IXJ (Health Care), IXG (Financials), RXI (Consumer Discretionary), KXI (Consumer Staples), EXI (Industrials), MXI (Materials), IXC (Energy), IXP (Communication Services), JXI (Utilities), and REET (Real Estate). The benchmark is URTH (iShares MSCI World). Only the **top 10 sectors by daily_change** are returned to keep the webhook under TRMNL’s 2 kb limit. Each sector object includes `name`, `symbol`, `price`, `daily_change` (daily % change), `monthly_change` (last month % change), and `recent_values_normalized` (last week of daily % changes, min-max scaled to [0, 1], oldest to newest). Failed symbols are skipped; the response still includes `updated` and `sectors`.

## License

MIT. See [LICENSE](LICENSE). Add your name to `LICENSE` if you publish this repo.
