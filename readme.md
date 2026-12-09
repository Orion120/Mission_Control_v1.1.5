# Cradlepoint Mission Control

Mission Control (v1.1.4) is a lightweight, cloud-connected local diagnostic dashboard built for rapid 30-minute Cradlepoint R1900 field deployments. Engineered specifically for stationary deployments where physical location drift is minimal (under 30 feet), the application provides a centralized interface for real-time cellular health verification, directional tower alignment, and system action execution.

---

## What's New Since v1.1.3 (v1.1.3 → v1.1.4)

- **Smart Single-Band Unmasking & Live RF Lock Preservation (`/api/band-mask`)**:
  - **Cross-Technology Mask Awareness**: Removing a band now checks both `four_g_bands` and `five_g_bands_nsa` lists before altering `band_mask_enable`, preventing the removal of one band from accidentally dropping locks on other active 4G or 5G channels.
  - **Automatic Live RF Band Lock on Final Removal**: When removing the last remaining masked band, the backend queries the modem's current live RF band (`RFBAND` / `NR5G_BAND`) and automatically locks the profile to that active frequency—keeping `band_mask_enable` active so the modem stays anchored to its live connection instead of jumping to an unverified carrier band.
  - **Strict NCOS List & Prefix Parsing**: Safely parses both Python list and comma-separated string outputs from `cp.get()` while enforcing uppercase `B` prefixes for 4G LTE (`B2`, `B14`, `B66`) and lowercase `n` prefixes for 5G NR (`n77`, `n41`, `n5`).
- **Serving & Nearby Cell Sites Tracker (`tower_finder.py` / `/api/live-neighbors`)**: Replaced AT-command polling (restricted inside the NCOS SDK sandbox) with a native NCOS API lookup (`find_serving_and_nearby_towers()`). Matches the active Serving Cell by `CELL_ID` against the local cell site CSV (`towers_regional.csv`) using router coordinates, displaying the active `SERVING` sector at the top followed by the top 3 `NEARBY` physical tower sites with distance in miles and dynamically rotating compass bearing arrows.
- **Offline Modem Resilience (`collector.py`)**: Sanitized `cp.get_wan_primary_device()` lookups to handle `'None'` responses gracefully during cellular radio resets, preventing syslog spam while band masks take effect.

---

## Core Features

### 1. Real-Time RF Telemetry & Dual Connectivity
Continuously queries internal NCOS trees every 1.5 seconds via a background supervisor thread (`collector.py`) using native SDK helpers (`cp.get_signal_strength()`, `cp.get_wan_modem_diagnostics()`) without blocking the router's web server:
- **Serving Identity**: Tracks active Carrier (`CARRID`), Service Type (e.g., `5G-NSA`), primary LTE anchor band (`RFBAND`), active 5G NR band, and Serving Cell ID.
- **Signal Metrics**: Reports signal strength percentage, primary RSSI (`DBM`), RSRP (LTE & 5G NR), and SINR (LTE & 5G NR).
- **Dynamic Color Thresholds**: Instant visual verification of RF health using color badges applied dynamically to RSRP (Green $\ge -90\text{ dBm}$, Amber $-91\text{ to }-105\text{ dBm}$, Red $\le -106\text{ dBm}$) and SINR (Green $\ge 12\text{ dB}$, Amber $5\text{ to }11\text{ dB}$, Red $< 5\text{ dB}$).

### 2. Serving & Nearby Cell Sites Alignment
- **Serving Cell Matching**: Matches the live `CELL_ID` from the modem status tree against the regional tower database (`towers_regional.csv`).
- **Directional Antenna Aiming**: Calculates Haversine distance (in miles) and exact compass bearing ($0^\circ\text{–}359^\circ$) for the active serving sector and top 3 nearest physical tower sites, rendered with live rotating directional arrows.

### 3. Fleet Identity & Network Services
- **Dynamic Device Identity**: Extracts and displays the router's MAC address (`cp.get_mac()`) alongside its NetCloud Manager **Custom 2** metadata (`status/ecm`) directly in the header, falling back to system description or hostname if offline.
- **NCM Synchronization**: Visually tracks and color-codes the router's live sync state (e.g., Green for `Synced`) with NetCloud Manager.
- **Local Routing & Clients**: Actively monitors connected DHCP lease hostnames (`cp.get_dhcp_leases()`) and OSPF neighbor adjacency counts with optional chaining (`?.`) safeguards.

### 4. Band Control & Live Masking
- **Targeted Profile Locking**: Dynamically applies or removes channel locks on sub-6GHz 5G NR (`n77`, `n41`, `n78`, `n71`, `n5`, `n2`, `n48`, `n25`, `n66`) and LTE (`B66`, `B2`, `B4`, `B5`, `B12`, `B13`, `B14`, `B48`, `B71`) bands via the active modem's `config/wan/rules2/{profile_uid}/modem` tree.
- **Safe Unmasking & Live Lock Fallback**: Removing a single band preserves locks on all other masked bands; removing the final band automatically locks the modem to its current live RF band to prevent unwanted carrier band hopping.
- **Live Mask Monitor**: Displays active masked bands in real time above the control panel alongside a read-only **Masking Status** indicator.

### 5. Active Field Diagnostics
- **Embedded Speed Testing**: Triggers on-demand download, upload, and latency tests utilizing the router's embedded Netperf utility.
- **Ping & Jitter**: Computes average latency, packet loss, and jitter (`jitter_ms`) natively.
- **Safety Controls**: Asynchronous request handling with a manual **Stop Test** interrupt control (`AbortController`) to cancel hung diagnostic runs.

---

## REST API Endpoints

The multi-threaded HTTP server (`server.py`) binds to `0.0.0.0:8000` and exposes the following endpoints:

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/` or `/index.html` | Serves the main Mission Control dashboard UI. |
| `GET` | `/api/status` | Returns the latest normalized telemetry JSON bundle from `collector.py`. |
| `GET` | `/api/live-neighbors` | Matches the active Serving Cell ID and returns the top 3 nearest cell sites with distance and compass bearing. |
| `GET` | `/api/info` | Returns hardware and runtime metadata (model, serial number, MAC address, NCOS firmware version, and app version). |
| `GET` | `/api/help` | Returns the contents of `readme.md` for the dashboard Help Modal. |
| `POST` | `/api/band-mask` | Adds or removes LTE/5G band masks under `config/wan/rules2/{uid}/modem` while preserving active locks. |
| `POST` | `/api/speedtest` | Triggers an asynchronous throughput and latency test via embedded Netperf. |
| `POST` | `/api/ping` | Executes a ping latency, jitter, and packet loss diagnostic test. |
| `POST` | `/api/reboot` | Safely triggers a router reboot via `control/system/reboot`. |

---

## Access & Deployment

**Architecture Note:** Mission Control uses an online-only CDN frontend architecture (loading Font Awesome and jQuery via public CDNs) to minimize the `.tar.gz` footprint on the router's embedded flash storage. An active internet connection is required for external icons and scripts to render.

- **Local LAN**: Connect to any LAN port on the R1900 and navigate to `http://<router_ip>:8000` (e.g., `http://192.168.0.1:8000`).
- **Remote Access**: Access remotely via NetCloud Manager Remote Connect using a custom HTTP link mapped to port `8000`.
- **Build & Deploy**: Ensure Developer Mode is enabled on the target device in NetCloud Manager under **Tools > Developer Mode Devices**, then compile and push the package:
  ```bash
  python3 make.py deploy Mission_Control